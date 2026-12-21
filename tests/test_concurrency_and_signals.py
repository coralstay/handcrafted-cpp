# ---
# title: tests/test_concurrency_and_signals.py
# description: scripts/*.sh 동시성·TOCTOU·시그널 WCE 고아 회수·CWE-59 경계 격리·find 오류 전파 테스트
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-12-12'
# updated_date: '2026-12-12'
# ---
# [왜] 8프로세스 동시 reset.sh 경합(CWE-367), 실시간 파일 심링크 교체 TOCTOU, SIGTERM/SIGINT/SIGHUP 고아·TMPDIR 누수
#   및 POSIX WCE 시그널 종료(-15/-2/-1), 외부 탈출 심링크·절대 외부 경로·상위(..) 및 형제 접두사(CWE-22) 탈출(CWE-59),
#   chmod 000 .skeleton/파일·하위 폴더 실패 시 bash/zsh 전수 무누수·find 오류 전파를 회귀 검증한다.
#   또한 기존 7개 위치 인자를 SignalProbeSpec dataclass로 치환해 위치 결합(Connascence of Position)을 제거했다.
#   출처: 『유닛 테스팅 단위 테스트』 Ch.1·4, 『데이터 중심 어플리케이션 설계』 Ch.7–8,
#   『리팩터링 2판』 Ch.6(모듈·클래스 추출·매개변수 객체), 『소프트웨어 아키텍처 The Hard Parts』(Connascence),
#   『Code Complete 2』 Ch.7·8·11, 『읽기 쉬운 코드』 Ch.2–3, 『실용주의 프로그래머』 Ch.4,
#   Papadakis et al. (arXiv:1808.05969), ISTQB CTFL v4.0.1 §4.3,
#   POSIX.1-2024 §12.2 / pipefail / trap / rename(2), MITRE CWE-22/CWE-59/CWE-367,
#   Google Shell Style Guide, ISO/IEC 25010:2023.
# [동작] 준비: 격리 임시 작업공간·외부·형제 접두사 디렉터리·실시간 심링크 스레드·장기 sleep C++ 자식 구성 →
#   실행: 8스레드 동시 reset/run/test, bash 3.2/bash 5.3/zsh WCE 시그널 주입,
#   CWE-22/CWE-59 트랙 루트 외부 탈출 및 bash/zsh chmod 000 오류 검증 →
#   단언: 동시 실패 0건, 외부·형제 피해 파일 불변, 고아·TMPDIR·.reset.* 누수 0건(bash/zsh 공통),
#   탈출·권한 오류 전부 비-0 차단 및 초기화 완료 미출력
# [확인] python3 -B -m unittest, pytest -p no:cacheprovider, arch-fitness.py --strict tests,
#   ruff check --no-cache tests, source-header lint --strict scripts tests 통과.
# [한계] 실시간 TOCTOU는 사용자 공간 파일 심링크 경쟁(1ms)으로 검증하며,
#   reset.sh의 디렉터리 심링크 교체(rm -f 후 mv -f), cd -P 물리 트랙 루트 격리,
#   restore_katas_recursively() 명시적 임시파일 회수를 통한 bash/zsh 공통 0 누수 계약을 검증한다.
"""Concurrency, TOCTOU, WCE signal reaping, CWE-22/59 confinement, and fault tests."""

# ruff: noqa: ERA001

from __future__ import annotations

import os
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:
    from tests.script_test_harness import (
        RunOptions,
        ScriptOutcome,
        SignalProbeSpec,
        available_shell_binaries,
        build_isolated_env,
        execute_script,
        resolve_scripts_dir,
    )
except ModuleNotFoundError:
    from script_test_harness import (  # type: ignore[no-redef]
        RunOptions,
        ScriptOutcome,
        SignalProbeSpec,
        available_shell_binaries,
        build_isolated_env,
        execute_script,
        resolve_scripts_dir,
    )


class TestConcurrencyAndToctou(unittest.TestCase):
    """Verify multi-process concurrency safety and live file-symlink TOCTOU resilience."""

    def test_concurrent_eight_processes_reset_zero_failures(self) -> None:
        """Run eight concurrent reset.sh workers across five rounds with zero failures."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / "race_kata"
            skeleton_dir = kata_dir / ".skeleton"
            skeleton_dir.mkdir(parents=True)

            expected_files: dict[str, tuple[bytes, int]] = {}
            for file_index in range(16):
                file_name = f"module_{file_index:02d}.py"
                content = f"# skeleton {file_index}\nVALUE = {file_index}\n".encode()
                skeleton_file = skeleton_dir / file_name
                skeleton_file.write_bytes(content)
                skeleton_file.chmod(0o444)
                expected_files[file_name] = (content, 0o644)

            helper_script = skeleton_dir / "helper.sh"
            helper_script.write_bytes(b"#!/bin/sh\necho ok\n")
            helper_script.chmod(0o755)
            expected_files["helper.sh"] = (b"#!/bin/sh\necho ok\n", 0o755)

            outcomes: list[ScriptOutcome] = []
            for _round in range(5):
                with ThreadPoolExecutor(max_workers=8) as executor:
                    futures = [
                        executor.submit(
                            execute_script,
                            "reset.sh",
                            [str(kata_dir)],
                            workspace_dir,
                            temp_probe_dir,
                        )
                        for _worker in range(8)
                    ]
                    outcomes.extend(future.result() for future in futures)

            failures = [item for item in outcomes if item.returncode != 0]
            self.assertEqual(
                len(failures),
                0,
                f"concurrent reset failures: {failures[:3]}",
            )
            self._assert_kata_files_exact(kata_dir, expected_files)
            self.assertEqual(list(kata_dir.glob(".reset.*")), [])
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def _assert_kata_files_exact(
        self, kata_dir: Path, expected_files: dict[str, tuple[bytes, int]]
    ) -> None:
        for file_name, (expected_bytes, expected_mode) in expected_files.items():
            restored_path = kata_dir / file_name
            self.assertFalse(restored_path.is_symlink())
            self.assertEqual(restored_path.read_bytes(), expected_bytes)
            self.assertEqual(stat.S_IMODE(restored_path.stat().st_mode), expected_mode)

    def test_toctou_live_symlink_swap_never_corrupts_outside_victim(self) -> None:
        """Ensure live file-symlink swapping never mutates an outside victim file."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            victim_path = workspace_dir / "outside_victim.txt"
            victim_path.write_bytes(b"IMMUTABLE_OUTSIDE_SECRET")
            victim_path.chmod(0o600)

            kata_dir = workspace_dir / "practice" / "toctou_kata"
            skeleton_dir = kata_dir / ".skeleton"
            skeleton_dir.mkdir(parents=True)
            (skeleton_dir / "main.py").write_bytes(b"print('clean')\n")

            stop_event = threading.Event()
            target_file = kata_dir / "main.py"

            def symlink_attacker() -> None:
                while not stop_event.is_set():
                    try:
                        if target_file.exists() or target_file.is_symlink():
                            target_file.unlink()
                        os.symlink(str(victim_path), target_file)
                    except OSError:
                        pass
                    time.sleep(0.001)

            attacker_thread = threading.Thread(target=symlink_attacker, daemon=True)
            attacker_thread.start()
            try:
                for _attempt in range(12):
                    outcome = execute_script(
                        "reset.sh", [str(kata_dir)], workspace_dir, temp_probe_dir
                    )
                    self.assertEqual(outcome.returncode, 0, outcome.stderr)
            finally:
                stop_event.set()
                attacker_thread.join(timeout=3.0)

            final_outcome = execute_script(
                "reset.sh", [str(kata_dir)], workspace_dir, temp_probe_dir
            )
            self.assertEqual(final_outcome.returncode, 0, final_outcome.stderr)
            self.assertEqual(victim_path.read_bytes(), b"IMMUTABLE_OUTSIDE_SECRET")
            self.assertEqual(stat.S_IMODE(victim_path.stat().st_mode), 0o600)
            self.assertFalse(target_file.is_symlink())
            self.assertEqual(target_file.read_bytes(), b"print('clean')\n")
            self.assertEqual(list(kata_dir.glob(".reset.*")), [])

    def test_concurrent_cpp_run_and_test_isolated_temp_dirs(self) -> None:
        """Run concurrent C++ run.sh and test.sh executions with zero TMPDIR leaks."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / "parallel_cpp"
            kata_dir.mkdir(parents=True)
            (kata_dir / "main.cpp").write_text(
                '#include <cstdio>\nint main(){ std::puts("RUN_OK"); return 0; }\n',
                encoding="utf-8",
            )
            (kata_dir / "test.cpp").write_text(
                '#include <cstdio>\nint main(){ std::puts("TEST_OK"); return 0; }\n',
                encoding="utf-8",
            )

            with ThreadPoolExecutor(max_workers=8) as executor:
                run_futures = [
                    executor.submit(
                        execute_script,
                        "run.sh",
                        [str(kata_dir)],
                        workspace_dir,
                        temp_probe_dir,
                    )
                    for _ in range(4)
                ]
                test_futures = [
                    executor.submit(
                        execute_script,
                        "test.sh",
                        [str(kata_dir)],
                        workspace_dir,
                        temp_probe_dir,
                    )
                    for _ in range(4)
                ]
                run_outcomes = [future.result() for future in run_futures]
                test_outcomes = [future.result() for future in test_futures]

            for outcome in run_outcomes:
                self.assertEqual(outcome.returncode, 0, outcome.stderr)
                self.assertEqual(outcome.stdout, "RUN_OK\n")
            for outcome in test_outcomes:
                self.assertEqual(outcome.returncode, 0, outcome.stderr)
                self.assertEqual(outcome.stdout, "TEST_OK\n")
            self.assertEqual(os.listdir(temp_probe_dir), [])


class TestSignalChaosAndOrphanReaping(unittest.TestCase):
    """Verify POSIX WCE signal termination, child reaping, and TMPDIR cleanup."""

    def _assert_signal_reaps_child_and_cleans_tmpdir(
        self, signal_probe: SignalProbeSpec
    ) -> None:
        process = subprocess.Popen(
            [
                signal_probe.shell_binary,
                str(resolve_scripts_dir() / signal_probe.script_name),
                str(signal_probe.kata_dir),
            ],
            cwd=str(signal_probe.workspace_dir),
            env=build_isolated_env(signal_probe.temp_probe_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert process.stdout is not None and process.stderr is not None
        try:
            pid_line = process.stdout.readline().strip()
            if not pid_line.isdigit():
                stderr_preview = process.stderr.read()
                self.fail(
                    f"{signal_probe.shell_binary} {signal_probe.script_name} failed "
                    f"to emit child PID: {stderr_preview}"
                )
            child_pid = int(pid_line)
            entries_while_running = os.listdir(signal_probe.temp_probe_dir)
            self.assertEqual(
                len(entries_while_running),
                1,
                f"TMPDIR not used (vacuous leak check prevented): {entries_while_running}",
            )

            process.send_signal(signal_probe.sent_signal)
            actual_returncode = process.wait(timeout=5.0)
            stderr_output = process.stderr.read()
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=3.0)
            process.stdout.close()
            process.stderr.close()

        self.assertEqual(actual_returncode, signal_probe.expected_exit_code)
        self.assertEqual(stderr_output, "")
        self.assertEqual(os.listdir(signal_probe.temp_probe_dir), [])
        self._assert_process_dead(child_pid)

    def _assert_process_dead(self, child_pid: int) -> None:
        for _ in range(20):
            try:
                os.kill(child_pid, 0)
            except ProcessLookupError:
                return
            time.sleep(0.02)
        self.fail(f"orphan child process remained alive: pid={child_pid}")

    def test_sigterm_sigint_sighup_zero_leaks_and_zero_orphans_across_shells(
        self,
    ) -> None:
        """Assert SIGTERM/SIGINT/SIGHUP terminate via WCE with zero orphans or leaks."""
        cpp_sleeper = (
            "#include <cstdio>\n"
            "#include <unistd.h>\n"
            "int main() {\n"
            '  std::printf("%d\\n", static_cast<int>(getpid()));\n'
            "  std::fflush(stdout);\n"
            "  sleep(30);\n"
            "  return 0;\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / "signal_cpp"
            kata_dir.mkdir(parents=True)
            (kata_dir / "main.cpp").write_text(cpp_sleeper, encoding="utf-8")
            (kata_dir / "test.cpp").write_text(cpp_sleeper, encoding="utf-8")

            shell_script_pairs = [
                (shell_binary, script_name)
                for shell_binary in available_shell_binaries()
                for script_name in ("run.sh", "test.sh")
            ]
            for shell_binary, script_name in shell_script_pairs:
                with self.subTest(shell=shell_binary, script=script_name):
                    self._assert_signal_reaps_child_and_cleans_tmpdir(
                        SignalProbeSpec(
                            shell_binary=shell_binary,
                            script_name=script_name,
                            kata_dir=kata_dir,
                            workspace_dir=workspace_dir,
                            temp_probe_dir=temp_probe_dir,
                            sent_signal=signal.SIGTERM,
                            expected_exit_code=-int(signal.SIGTERM),
                        )
                    )
            for extra_signal in (signal.SIGINT, signal.SIGHUP):
                with self.subTest(signal=extra_signal.name):
                    self._assert_signal_reaps_child_and_cleans_tmpdir(
                        SignalProbeSpec(
                            shell_binary="/bin/bash",
                            script_name="run.sh",
                            kata_dir=kata_dir,
                            workspace_dir=workspace_dir,
                            temp_probe_dir=temp_probe_dir,
                            sent_signal=extra_signal,
                            expected_exit_code=-int(extra_signal),
                        )
                    )


class TestResetConfinementAndFindPipefail(unittest.TestCase):
    """Verify reset.sh track-root confinement, unreadable source zero-leak, and find errors."""

    def _assert_escape_matrix_blocked(
        self,
        workspace_dir: Path,
        temp_probe_dir: Path,
        attack_targets: tuple[tuple[str, str], ...],
    ) -> None:
        shell_attack_pairs = [
            (shell_binary, label, attack_path)
            for shell_binary in available_shell_binaries()
            for label, attack_path in attack_targets
        ]
        for shell_binary, label, attack_path in shell_attack_pairs:
            with self.subTest(shell=shell_binary, attack=label):
                outcome = execute_script(
                    "reset.sh",
                    [attack_path],
                    workspace_dir,
                    temp_probe_dir,
                    RunOptions(shell_binary=shell_binary),
                )
                self.assertNotEqual(outcome.returncode, 0, outcome.stdout)
                self.assertNotIn("초기화 완료", outcome.stdout)
                self.assertNotEqual(outcome.stderr.strip(), "")

    def _seed_escape_kata(self, parent_dir: Path, original_text: str) -> Path:
        escape_kata = parent_dir / "kata"
        (escape_kata / ".skeleton").mkdir(parents=True)
        (escape_kata / ".skeleton" / "victim.txt").write_text(
            "OVERWRITTEN_BY_RESET\n", encoding="utf-8"
        )
        (escape_kata / "victim.txt").write_text(original_text, encoding="utf-8")
        return escape_kata

    def test_reset_blocks_outside_symlink_absolute_and_dotdot_escapes(self) -> None:
        """Ensure reset.sh blocks CWE-22 sibling-prefix, symlink, absolute, and .. escapes."""
        with tempfile.TemporaryDirectory() as temp_root:
            root_dir = Path(temp_root)
            workspace_dir = root_dir / "workspace [1]"
            workspace_dir.mkdir()
            temp_probe_dir = root_dir / "temp_probe"
            temp_probe_dir.mkdir()

            outside_dir = root_dir / "outside"
            outside_kata = self._seed_escape_kata(outside_dir, "ORIGINAL\n")
            sibling_dir = root_dir / f"{workspace_dir.name}_evil"
            sibling_kata = self._seed_escape_kata(sibling_dir, "SIBLING_ORIGINAL\n")

            (workspace_dir / "practice").mkdir(parents=True)
            os.symlink(str(outside_dir), workspace_dir / "practice" / "escape_dir")
            os.symlink(str(outside_kata), workspace_dir / "practice" / "direct_escape")
            os.symlink(str(sibling_dir), workspace_dir / "practice" / "sibling_dir")
            os.symlink(str(sibling_kata), workspace_dir / "practice" / "sibling_direct")

            attack_targets = (
                ("direct_symlink_target", "practice/direct_escape"),
                ("shortcut_direct_symlink", "direct_escape"),
                ("ancestor_symlink", "practice/escape_dir/kata"),
                ("shortcut_ancestor_symlink", "escape_dir/kata"),
                ("absolute_outside", str(outside_kata)),
                ("dotdot_outside", "../outside/kata"),
                ("sibling_prefix_dotdot", f"../{sibling_dir.name}/kata"),
                ("sibling_prefix_absolute", str(sibling_kata)),
                ("sibling_prefix_direct_symlink", "practice/sibling_direct"),
                ("sibling_prefix_ancestor_symlink", "practice/sibling_dir/kata"),
            )
            self._assert_escape_matrix_blocked(
                workspace_dir, temp_probe_dir, attack_targets
            )
            self.assertEqual(
                (outside_kata / "victim.txt").read_text(encoding="utf-8"),
                "ORIGINAL\n",
            )
            self.assertEqual(
                (sibling_kata / "victim.txt").read_text(encoding="utf-8"),
                "SIBLING_ORIGINAL\n",
            )
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def _assert_locked_find_fails_per_shell(
        self,
        workspace_dir: Path,
        recursive_workspace: Path,
        temp_probe_dir: Path,
    ) -> None:
        for shell_binary in available_shell_binaries():
            with self.subTest(shell=shell_binary, mode="single_skeleton"):
                single_result = execute_script(
                    "reset.sh",
                    ["practice/k1"],
                    workspace_dir,
                    temp_probe_dir,
                    RunOptions(shell_binary=shell_binary),
                )
                self.assertNotEqual(single_result.returncode, 0)
                self.assertNotIn("초기화 완료", single_result.stdout)
                self.assertNotEqual(single_result.stderr.strip(), "")
                self.assertEqual(
                    os.listdir(temp_probe_dir),
                    [],
                    f"{shell_binary} leaked temp files on single chmod 000",
                )

            with self.subTest(shell=shell_binary, mode="recursive_subdir"):
                recursive_result = execute_script(
                    "reset.sh",
                    ["practice"],
                    recursive_workspace,
                    temp_probe_dir,
                    RunOptions(shell_binary=shell_binary),
                )
                self.assertNotEqual(recursive_result.returncode, 0)
                self.assertNotEqual(recursive_result.stderr.strip(), "")
                self.assertEqual(
                    os.listdir(temp_probe_dir),
                    [],
                    f"{shell_binary} leaked temp files on recursive chmod 000",
                )

    def _assert_recursive_inner_failure_zero_leaks(self, workspace_dir: Path) -> None:
        inner_workspace = workspace_dir / "inner_fail_workspace"
        inner_temp_probe = workspace_dir / "inner_fail_temp_probe"
        inner_temp_probe.mkdir()
        outside_dir = workspace_dir / "inner_outside"
        outside_dir.mkdir()
        symlinked_kata = inner_workspace / "practice" / "sym_kata"
        symlinked_kata.mkdir(parents=True)
        os.symlink(str(outside_dir), symlinked_kata / ".skeleton")
        for shell_binary in available_shell_binaries():
            with self.subTest(shell=shell_binary, mode="recursive_inner_failure"):
                outcome = execute_script(
                    "reset.sh",
                    ["practice"],
                    inner_workspace,
                    inner_temp_probe,
                    RunOptions(shell_binary=shell_binary),
                )
                self.assertNotEqual(outcome.returncode, 0)
                self.assertEqual(
                    os.listdir(inner_temp_probe),
                    [],
                    f"{shell_binary} leaked temp files on recursive inner failure",
                )

    def test_reset_propagates_find_permission_errors_across_shells(self) -> None:
        """Ensure chmod 000 directories and unreadable skeleton files fail without leaks."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()

            locked_kata = workspace_dir / "practice" / "k1"
            locked_skeleton = locked_kata / ".skeleton"
            locked_skeleton.mkdir(parents=True)
            (locked_skeleton / "main.py").write_text("clean\n", encoding="utf-8")
            (locked_kata / "main.py").write_text("before\n", encoding="utf-8")

            recursive_workspace = workspace_dir / "recursive_workspace"
            locked_subdir = recursive_workspace / "practice" / "locked_subdir"
            locked_subdir.mkdir(parents=True)

            locked_skeleton.chmod(0o000)
            locked_subdir.chmod(0o000)
            try:
                self._assert_locked_find_fails_per_shell(
                    workspace_dir, recursive_workspace, temp_probe_dir
                )
            finally:
                locked_skeleton.chmod(0o755)
                locked_subdir.chmod(0o755)

            self.assertEqual(
                (locked_kata / "main.py").read_text(encoding="utf-8"),
                "before\n",
            )
            self._assert_unreadable_skeleton_file_leaves_no_temp(workspace_dir)
            self._assert_recursive_inner_failure_zero_leaks(workspace_dir)

    def _assert_unreadable_skeleton_file_leaves_no_temp(
        self, workspace_dir: Path
    ) -> None:
        if os.geteuid() == 0:
            return
        unreadable_temp_probe = workspace_dir / "unreadable_temp_probe"
        unreadable_temp_probe.mkdir()
        unreadable_kata = workspace_dir / "practice" / "unreadable_file_kata"
        skeleton_dir = unreadable_kata / ".skeleton"
        skeleton_dir.mkdir(parents=True)
        locked_source = skeleton_dir / "main.py"
        locked_source.write_text("clean\n", encoding="utf-8")
        locked_source.chmod(0o000)
        try:
            outcome = execute_script(
                "reset.sh", [str(unreadable_kata)], workspace_dir, unreadable_temp_probe
            )
            self.assertEqual(outcome.returncode, 1)
            self.assertEqual(list(unreadable_kata.glob(".reset.*")), [])
            self.assertEqual(os.listdir(unreadable_temp_probe), [])
        finally:
            locked_source.chmod(0o644)


class TestResetSymlinkAndFaultInjection(unittest.TestCase):
    """Verify symlink escape defenses, readonly directory handling, FIFO, and missing tools."""

    def test_reset_blocks_all_symlink_escapes_and_readonly_directory(self) -> None:
        """Assert reset.sh rejects symlink sources, replaces dir symlinks, and checks write perm."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            secret_file = workspace_dir / "outside_secret.txt"
            secret_file.write_text("TOP_SECRET", encoding="utf-8")
            outside_dir = workspace_dir / "outside_dir"
            outside_dir.mkdir()
            (outside_dir / "leaked.py").write_text("SECRET_DIR\n", encoding="utf-8")

            self._assert_skeleton_file_symlink_blocked(
                workspace_dir, temp_probe_dir, secret_file
            )
            self._assert_skeleton_dir_symlink_blocked(
                workspace_dir, temp_probe_dir, outside_dir
            )
            self._assert_destination_symlink_to_dir_replaced_safely(
                workspace_dir, temp_probe_dir
            )
            self._assert_readonly_kata_dir_fails_cleanly(workspace_dir, temp_probe_dir)

    def _assert_destination_symlink_to_dir_replaced_safely(
        self, workspace_dir: Path, temp_probe_dir: Path
    ) -> None:
        victim_dir = workspace_dir / "victim_outside_cwe59"
        victim_dir.mkdir()
        chained_link = workspace_dir / "chained_dir_link"
        os.symlink(str(victim_dir), chained_link)

        direct_kata = workspace_dir / "practice" / "dest_sym_dir_direct"
        (direct_kata / ".skeleton").mkdir(parents=True)
        (direct_kata / ".skeleton" / "main.py").write_text("print('ok')\n", encoding="utf-8")
        os.symlink(str(victim_dir), direct_kata / "main.py")

        direct_outcome = execute_script(
            "reset.sh", [str(direct_kata)], workspace_dir, temp_probe_dir
        )
        self.assertEqual(direct_outcome.returncode, 0, direct_outcome.stderr)
        self.assertEqual(direct_outcome.stderr, "")
        self.assertEqual(os.listdir(victim_dir), [])
        self.assertFalse((direct_kata / "main.py").is_symlink())
        self.assertEqual(
            (direct_kata / "main.py").read_text(encoding="utf-8"), "print('ok')\n"
        )
        self.assertEqual(list(direct_kata.glob(".reset.*")), [])

        chained_kata = workspace_dir / "practice" / "dest_sym_dir_chained"
        (chained_kata / ".skeleton").mkdir(parents=True)
        (chained_kata / ".skeleton" / "main.sh").write_text(
            "#!/bin/sh\necho ok\n", encoding="utf-8"
        )
        (chained_kata / ".skeleton" / "main.sh").chmod(0o755)
        os.symlink(str(chained_link), chained_kata / "main.sh")

        chained_outcome = execute_script(
            "reset.sh", [str(chained_kata)], workspace_dir, temp_probe_dir
        )
        self.assertEqual(chained_outcome.returncode, 0, chained_outcome.stderr)
        self.assertEqual(os.listdir(victim_dir), [])
        self.assertFalse((chained_kata / "main.sh").is_symlink())
        self.assertEqual(stat.S_IMODE((chained_kata / "main.sh").stat().st_mode), 0o755)
        self._assert_destination_symlink_to_dir_without_perl(
            workspace_dir, temp_probe_dir, victim_dir
        )

    def _assert_destination_symlink_to_dir_without_perl(
        self, workspace_dir: Path, temp_probe_dir: Path, victim_dir: Path
    ) -> None:
        minimal_bin_dir = workspace_dir / "minimal_bin"
        minimal_bin_dir.mkdir()
        for tool_path in ("/usr/bin/find", "/usr/bin/sort", "/usr/bin/mktemp"):
            os.symlink(tool_path, minimal_bin_dir / Path(tool_path).name)
        fallback_kata = workspace_dir / "practice" / "dest_sym_dir_fallback"
        (fallback_kata / ".skeleton").mkdir(parents=True)
        (fallback_kata / ".skeleton" / "main.py").write_text("fallback\n", encoding="utf-8")
        os.symlink(str(victim_dir), fallback_kata / "main.py")
        outcome = execute_script(
            "reset.sh",
            [str(fallback_kata)],
            workspace_dir,
            temp_probe_dir,
            RunOptions(minimal_path_without=f"{minimal_bin_dir}:/bin"),
        )
        self.assertEqual(outcome.returncode, 0, outcome.stderr)
        self.assertEqual(os.listdir(victim_dir), [])
        self.assertFalse((fallback_kata / "main.py").is_symlink())
        self.assertEqual(
            (fallback_kata / "main.py").read_text(encoding="utf-8"), "fallback\n"
        )

    def _assert_skeleton_file_symlink_blocked(
        self, workspace_dir: Path, temp_probe_dir: Path, secret_file: Path
    ) -> None:
        kata_dir = workspace_dir / "practice" / "file_escape"
        (kata_dir / ".skeleton").mkdir(parents=True)
        os.symlink(str(secret_file), kata_dir / ".skeleton" / "main.py")
        outcome = execute_script(
            "reset.sh", [str(kata_dir)], workspace_dir, temp_probe_dir
        )
        self.assertNotEqual(outcome.returncode, 0)
        self.assertNotEqual(outcome.stderr.strip(), "")
        self.assertFalse((kata_dir / "main.py").exists())

        broken_kata = workspace_dir / "practice" / "broken_skeleton_link"
        (broken_kata / ".skeleton").mkdir(parents=True)
        os.symlink("/nonexistent/dangling/file", broken_kata / ".skeleton" / "main.py")
        broken_outcome = execute_script(
            "reset.sh", [str(broken_kata)], workspace_dir, temp_probe_dir
        )
        self.assertNotEqual(broken_outcome.returncode, 0)

    def _assert_skeleton_dir_symlink_blocked(
        self, workspace_dir: Path, temp_probe_dir: Path, outside_dir: Path
    ) -> None:
        escape_workspace_dir = workspace_dir / "escape_workspace"
        kata_dir = escape_workspace_dir / "practice" / "dir_escape"
        kata_dir.mkdir(parents=True)
        os.symlink(str(outside_dir), kata_dir / ".skeleton")

        direct_outcome = execute_script(
            "reset.sh", [str(kata_dir)], escape_workspace_dir, temp_probe_dir
        )
        recursive_outcome = execute_script(
            "reset.sh", ["practice"], escape_workspace_dir, temp_probe_dir
        )
        self.assertNotEqual(direct_outcome.returncode, 0)
        self.assertNotEqual(recursive_outcome.returncode, 0)
        self.assertFalse((kata_dir / "leaked.py").exists())

        linked_kata = escape_workspace_dir / "practice" / "linked_kata"
        os.symlink(str(outside_dir), linked_kata)
        link_outcome = execute_script(
            "reset.sh", [str(linked_kata)], escape_workspace_dir, temp_probe_dir
        )
        self.assertNotEqual(link_outcome.returncode, 0)

        internal_parent = escape_workspace_dir / "practice" / "internal_real_parent"
        internal_target = internal_parent / "kata"
        (internal_target / ".skeleton").mkdir(parents=True)
        (internal_target / ".skeleton" / "main.py").write_text("clean\n", encoding="utf-8")
        (internal_target / "main.py").write_text("dirty\n", encoding="utf-8")
        internal_target_link = escape_workspace_dir / "practice" / "internal_link"
        os.symlink(str(internal_parent), internal_target_link)
        internal_link_outcome = execute_script(
            "reset.sh", ["practice/internal_link"], escape_workspace_dir, temp_probe_dir
        )
        self.assertNotEqual(internal_link_outcome.returncode, 0)
        self.assertEqual((internal_target / "main.py").read_text(encoding="utf-8"), "dirty\n")

        internal_skel_kata = escape_workspace_dir / "practice" / "internal_skel_link"
        internal_skel_kata.mkdir(parents=True)
        os.symlink(str(internal_target / ".skeleton"), internal_skel_kata / ".skeleton")
        internal_skel_outcome = execute_script(
            "reset.sh", ["practice/internal_skel_link"], escape_workspace_dir, temp_probe_dir
        )
        self.assertNotEqual(internal_skel_outcome.returncode, 0)
        self.assertFalse((internal_skel_kata / "main.py").exists())

    def _assert_readonly_kata_dir_fails_cleanly(
        self, workspace_dir: Path, temp_probe_dir: Path
    ) -> None:
        readonly_kata = workspace_dir / "practice" / "readonly_kata"
        (readonly_kata / ".skeleton").mkdir(parents=True)
        (readonly_kata / ".skeleton" / "main.py").write_text("new\n", encoding="utf-8")
        (readonly_kata / "main.py").write_text("old\n", encoding="utf-8")
        readonly_kata.chmod(0o555)
        try:
            outcome = execute_script(
                "reset.sh", [str(readonly_kata)], workspace_dir, temp_probe_dir
            )
            self.assertNotEqual(outcome.returncode, 0)
            self.assertIn("쓰기 권한", outcome.stderr)
            self.assertEqual(
                (readonly_kata / "main.py").read_text(encoding="utf-8"), "old\n"
            )
            self.assertEqual(list(readonly_kata.glob(".reset.*")), [])
        finally:
            readonly_kata.chmod(0o755)

    def test_fifo_nonblocking_missing_runtime_and_sigpipe(self) -> None:
        """Verify FIFO non-blocking behavior and clean diagnostics for missing compilers."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / "fifo_kata"
            skeleton_dir = kata_dir / ".skeleton"
            skeleton_dir.mkdir(parents=True)
            (skeleton_dir / "main.py").write_text("# @snippet fifo_ok\n", encoding="utf-8")
            os.mkfifo(skeleton_dir / "blocked_pipe")
            os.mkfifo(kata_dir / "top_pipe")

            reset_outcome = execute_script(
                "reset.sh",
                [str(kata_dir)],
                workspace_dir,
                temp_probe_dir,
                RunOptions(timeout_seconds=4.0),
            )
            self.assertEqual(reset_outcome.returncode, 0, reset_outcome.stderr)
            locate_outcome = execute_script(
                "locate.sh",
                ["fifo_ok"],
                workspace_dir,
                temp_probe_dir,
                RunOptions(timeout_seconds=4.0),
            )
            self.assertEqual(locate_outcome.returncode, 0, locate_outcome.stderr)
            self.assertIn("fifo_ok", locate_outcome.stdout)
            snippets_outcome = execute_script(
                "snippets.sh",
                ["fifo_ok"],
                workspace_dir,
                temp_probe_dir,
                RunOptions(timeout_seconds=4.0),
            )
            self.assertEqual(snippets_outcome.returncode, 0, snippets_outcome.stderr)
            self.assertIn("fifo_ok", snippets_outcome.stdout)

            cpp_dir = workspace_dir / "practice" / "missing_cxx"
            cpp_dir.mkdir(parents=True)
            (cpp_dir / "main.cpp").write_text("int main(){return 0;}\n", encoding="utf-8")
            empty_bin_dir = workspace_dir / "empty_bin"
            empty_bin_dir.mkdir()
            missing_cxx = execute_script(
                "run.sh",
                [str(cpp_dir)],
                workspace_dir,
                temp_probe_dir,
                RunOptions(minimal_path_without=f"{empty_bin_dir}:/bin"),
            )
            self.assertNotEqual(missing_cxx.returncode, 0)
            self.assertIn("clang++", missing_cxx.stderr)
            self.assertEqual(os.listdir(temp_probe_dir), [])


if __name__ == "__main__":
    sys.exit(unittest.main())
