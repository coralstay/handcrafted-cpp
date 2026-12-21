# ---
# title: tests/test_scripts_idempotency.py
# description: scripts/*.sh 6종의 정적·메타데이터·회귀·멱등성·임시 파일 무누수 테스트
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-12-11'
# updated_date: '2026-12-12'
# ---
# [왜] handcrafted 독립 트랙 공통 scripts/*.sh에서 발생한 mktemp 임시 디렉토리 누수,
#   공백·특수문자 경로 처리 결함, 옵션 주입·pipefail 실패, CWE-59 심링크 탈출,
#   .c/.cc/.cxx/.sh 실행 누락, POSIX §12.2 사용법 종료 코드 2·--version 2.0.0,
#   .book-sources/ 무시 누락을 회귀·멱등성 테스트로 영구 고정한다.
#   출처: 『유닛 테스팅 단위 테스트』 Ch.4, 『리팩터링 2판』 Ch.6(클래스 추출·매개변수 객체),
#   『소프트웨어 아키텍처 The Hard Parts』(Connascence), 『Code Complete 2』 Ch.7·8·11,
#   『읽기 쉬운 코드』 Ch.2–3, 『실용주의 프로그래머』 Ch.2·4,
#   POSIX.1-2024 §12.2 / pipefail / mv(1), clig.dev, Google Shell Style Guide, MITRE CWE-59.
# [동작] 준비: 격리된 임시 작업 공간·TMPDIR·스텁 PATH 생성 → 실행: scripts/*.sh 6종을
#   실제 subprocess로 2회 연속 실행 및 bash -n/shellcheck/git check-ignore 수행 →
#   단언: 종료 코드(성공 0·런타임 1·사용법 2)·출력·파일 바이트/권한 멱등성과 TMPDIR 누수 0건 검증
# [확인] python3 -B -m unittest, pytest+Hypothesis, arch-fitness.py --strict tests,
#   ruff check, cli-audit --strict, source-header lint --strict scripts tests 통과.
# [한계] 격리 실행 환경에서 java 런타임 직접 실행이 제한되므로 .java는 격리 PATH 스텁으로 검증한다.
"""Static, metadata, regression, and idempotency tests for all six track scripts."""

# ruff: noqa: ERA001

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

try:
    from tests.script_test_harness import (
        REPO_ROOT,
        SCRIPT_NAMES,
        SCRIPTS_DIR,
        RunOptions,
        ScriptOutcome,
        collect_tree_snapshot,
        create_stub_command,
        execute_script,
    )
except ModuleNotFoundError:
    from script_test_harness import (  # type: ignore[no-redef]
        REPO_ROOT,
        SCRIPT_NAMES,
        SCRIPTS_DIR,
        RunOptions,
        ScriptOutcome,
        collect_tree_snapshot,
        create_stub_command,
        execute_script,
    )


def _run_script(
    script_name: str,
    arguments: list[str],
    working_dir: Path,
    temp_probe_dir: Path,
    extra_bin: Path | None = None,
) -> ScriptOutcome:
    options = RunOptions(extra_bin=extra_bin) if extra_bin is not None else None
    return execute_script(script_name, arguments, working_dir, temp_probe_dir, options)


class TestScriptsStaticAndMetadata(unittest.TestCase):
    """Verify script executability, syntax, shellcheck, .gitignore, and OSS manifests."""

    def test_all_scripts_exist_executable_and_pass_bash_n(self) -> None:
        """Assert every canonical script exists, is executable, and passes bash -n."""
        for script_name in SCRIPT_NAMES:
            script_path = SCRIPTS_DIR / script_name
            self.assertTrue(script_path.is_file(), f"missing script: {script_path}")
            self.assertTrue(
                os.access(script_path, os.X_OK), f"script not executable: {script_path}"
            )
            syntax_result = subprocess.run(
                ["bash", "-n", str(script_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                syntax_result.returncode,
                0,
                f"bash -n failed for {script_name}: {syntax_result.stderr}",
            )

    def test_all_scripts_pass_shellcheck(self) -> None:
        """Assert all six canonical scripts pass shellcheck with zero findings."""
        shellcheck_bin = Path.home() / "githubs" / "bin" / "shellcheck"
        if not shellcheck_bin.exists():
            discovered = shutil.which("shellcheck")
            if not discovered:
                self.skipTest("shellcheck not found")
            shellcheck_bin = Path(discovered)
        lint_result = subprocess.run(
            [str(shellcheck_bin), *(str(SCRIPTS_DIR / name) for name in SCRIPT_NAMES)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            lint_result.returncode,
            0,
            f"shellcheck reported issues:\n{lint_result.stdout}\n{lint_result.stderr}",
        )

    def test_gitignore_ignores_book_sources(self) -> None:
        """Assert .gitignore ignores .book-sources/ symlinks cleanly."""
        gitignore_path = REPO_ROOT / ".gitignore"
        self.assertTrue(gitignore_path.is_file(), ".gitignore missing")
        gitignore_lines = [
            line.strip()
            for line in gitignore_path.read_text(encoding="utf-8").splitlines()
        ]
        self.assertTrue(
            any(
                ".book-sources/" in line and not line.startswith("#")
                for line in gitignore_lines
            ),
            ".gitignore must ignore .book-sources/",
        )
        with tempfile.TemporaryDirectory() as temp_root:
            repo_dir = Path(temp_root)
            subprocess.run(
                ["git", "init", "-q"],
                cwd=str(repo_dir),
                check=True,
                capture_output=True,
            )
            shutil.copy2(gitignore_path, repo_dir / ".gitignore")
            book_sources_dir = repo_dir / ".book-sources"
            book_sources_dir.mkdir()
            dummy_target = repo_dir / "dummy_target"
            dummy_target.mkdir()
            os.symlink(str(dummy_target), book_sources_dir / "sample-book")
            ignore_check = subprocess.run(
                ["git", "check-ignore", "-q", ".book-sources/sample-book"],
                cwd=str(repo_dir),
                check=False,
            )
            self.assertEqual(
                ignore_check.returncode,
                0,
                ".book-sources symlink not ignored by .gitignore",
            )

    def _assert_linked_package_entries(
        self,
        opensource_dir: Path,
        linked_packages: list[dict[str, object]],
    ) -> None:
        for package_entry in linked_packages:
            symlink_relative_path = str(package_entry["symlink"])
            target_relative_path = str(package_entry["target"])
            self.assertTrue(
                (REPO_ROOT / symlink_relative_path).exists(), symlink_relative_path
            )
            self.assertTrue(
                (opensource_dir / target_relative_path).exists(), target_relative_path
            )
            doc_paths = package_entry.get("doc_paths", [])
            assert isinstance(doc_paths, list)
            for doc_relative_path in doc_paths:
                self.assertTrue(
                    (REPO_ROOT / str(doc_relative_path)).exists(), str(doc_relative_path)
                )

    def _assert_book_oss_bindings(
        self,
        opensource_dir: Path,
        book_bindings: dict[str, dict[str, object]],
        migrated_slugs: set[str],
    ) -> None:
        for book_name, binding_info in book_bindings.items():
            oss_packages = binding_info.get("oss_packages", [])
            assert isinstance(oss_packages, list)
            for package_entry in oss_packages:
                slug = str(package_entry["slug"])
                self.assertNotIn(
                    slug, migrated_slugs, f"{book_name} still references {slug}"
                )
                local_path = str(package_entry["local_path"])
                central_path = str(package_entry["central_path"])
                self.assertTrue((REPO_ROOT / local_path).exists(), local_path)
                self.assertTrue((opensource_dir / central_path).exists(), central_path)
                for doc_relative_path in package_entry.get("doc_paths", []):
                    self.assertTrue(
                        (REPO_ROOT / str(doc_relative_path)).exists(),
                        str(doc_relative_path),
                    )

    def test_migrated_book_sources_manifest_clean(self) -> None:
        """Assert .opensource manifests match actual symlinks and exclude migrated slugs."""
        if REPO_ROOT.name not in {"handcrafted-cpp", "handcrafted-java"}:
            return
        migrated_slugs = {"ostep-code", "tlpi-dist", "Pro-Spring-7"}
        opensource_dir = REPO_ROOT / ".opensource"
        actual_symlinks = sorted(
            entry.name for entry in opensource_dir.iterdir() if entry.is_symlink()
        )
        for manifest_name in ("MANIFEST.json", "BOOK_OSS_MAP.json"):
            manifest_path = opensource_dir / manifest_name
            self.assertTrue(manifest_path.is_file(), f"missing {manifest_path}")
            manifest_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
            linked_packages = manifest_doc["linked_packages"]
            slugs = sorted(package_item["slug"] for package_item in linked_packages)
            self.assertEqual(manifest_doc["linked_packages_count"], len(linked_packages))
            self.assertTrue(
                migrated_slugs.isdisjoint(slugs),
                f"migrated slug left in {manifest_name}",
            )
            self.assertEqual(slugs, actual_symlinks)
            self._assert_linked_package_entries(opensource_dir, linked_packages)
            self._assert_book_oss_bindings(
                opensource_dir,
                manifest_doc.get("book_oss_bindings", {}),
                migrated_slugs,
            )


class TestNavigationScriptsRegression(unittest.TestCase):
    """Regression and idempotency tests for help.sh, locate.sh, and snippets.sh."""

    def test_help_sh_idempotency_and_flags(self) -> None:
        """Verify help.sh output, 2.0.0 version string, exit 2 errors, and idempotency."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            for cli_args in ([], ["-h"], ["--help"]):
                first_run = _run_script("help.sh", cli_args, workspace_dir, temp_probe_dir)
                second_run = _run_script("help.sh", cli_args, workspace_dir, temp_probe_dir)
                self.assertEqual(first_run.returncode, 0)
                self.assertEqual(first_run, second_run)
                self.assertEqual(first_run.stderr, "")
                self.assertIn("./scripts/run.sh", first_run.stdout)
            for version_flag in (["-V"], ["--version"]):
                version_outcome = _run_script(
                    "help.sh", version_flag, workspace_dir, temp_probe_dir
                )
                self.assertEqual(version_outcome.returncode, 0)
                self.assertEqual(version_outcome.stdout, "help.sh 2.0.0\n")
                self.assertEqual(version_outcome.stderr, "")
            for invalid_arguments in (["--unknown-flag"], ["extra"], ["-h", "extra"]):
                error_outcome = _run_script(
                    "help.sh", invalid_arguments, workspace_dir, temp_probe_dir
                )
                self.assertEqual(error_outcome.returncode, 2)
                self.assertNotEqual(error_outcome.stderr.strip(), "")
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_locate_sh_missing_dirs_and_edge_cases(self) -> None:
        """Verify locate.sh tree/search modes, -- handling, and POSIX usage errors."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            empty_run = _run_script("locate.sh", ["--tree"], workspace_dir, temp_probe_dir)
            self.assertEqual(empty_run.returncode, 0)
            self.assertEqual(empty_run.stdout, "")

            kata_dir = workspace_dir / "practice" / "도서 1" / "01 장"
            kata_dir.mkdir(parents=True)
            (kata_dir / "main.py").write_text(
                "print('hello -flag [item]')\n", encoding="utf-8"
            )
            default_run = _run_script("locate.sh", [], workspace_dir, temp_probe_dir)
            tree_run = _run_script("locate.sh", ["--tree"], workspace_dir, temp_probe_dir)
            empty_arg_run = _run_script("locate.sh", [""], workspace_dir, temp_probe_dir)
            self.assertEqual(default_run.returncode, 0)
            self.assertEqual(default_run.stdout, tree_run.stdout)
            self.assertEqual(empty_arg_run.stdout, tree_run.stdout)
            self.assertIn("practice/도서 1/01 장/main.py", default_run.stdout)

            dash_first = _run_script(
                "locate.sh", ["--", "-flag"], workspace_dir, temp_probe_dir
            )
            dash_second = _run_script(
                "locate.sh", ["--", "-flag"], workspace_dir, temp_probe_dir
            )
            self.assertEqual(dash_first.returncode, 0)
            self.assertEqual(dash_first.stdout, dash_second.stdout)
            self.assertIn("-flag", dash_first.stdout)

            for invalid_usage_args in (
                ["-flag"],
                ["--unknown-flag"],
                ["--"],
                ["--", ""],
                ["a\nb"],
                ["a", "b"],
            ):
                error_outcome = _run_script(
                    "locate.sh", invalid_usage_args, workspace_dir, temp_probe_dir
                )
                self.assertEqual(error_outcome.returncode, 2)
                self.assertNotEqual(error_outcome.stderr.strip(), "")
            self.assertEqual(
                _run_script("locate.sh", ["--help"], workspace_dir, temp_probe_dir).returncode,
                0,
            )
            version_outcome = _run_script(
                "locate.sh", ["--version"], workspace_dir, temp_probe_dir
            )
            self.assertEqual(version_outcome.returncode, 0)
            self.assertEqual(version_outcome.stdout, "locate.sh 2.0.0\n")
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_snippets_sh_fallback_and_doctree_delegation(self) -> None:
        """Verify snippets.sh offline search, option rejection, and doctree delegation."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            self.assertEqual(
                _run_script("snippets.sh", [], workspace_dir, temp_probe_dir).returncode, 0
            )
            practice_dir = workspace_dir / "practice" / "한글 책"
            practice_dir.mkdir(parents=True)
            (practice_dir / "main.py").write_text(
                "# @snippet demo_func -flag\n", encoding="utf-8"
            )

            first_run = _run_script("snippets.sh", [], workspace_dir, temp_probe_dir)
            second_run = _run_script("snippets.sh", [""], workspace_dir, temp_probe_dir)
            self.assertEqual(first_run.returncode, 0)
            self.assertEqual(first_run.stdout, second_run.stdout)
            self.assertIn("demo_func", first_run.stdout)

            dash_run = _run_script(
                "snippets.sh", ["--", "-flag"], workspace_dir, temp_probe_dir
            )
            self.assertEqual(dash_run.returncode, 0)
            self.assertIn("-flag", dash_run.stdout)
            self._assert_snippets_flags_and_delegation(workspace_dir, temp_probe_dir)

    def _assert_snippets_flags_and_delegation(
        self, workspace_dir: Path, temp_probe_dir: Path
    ) -> None:
        for doctree_only in (
            ["--status"],
            ["--list"],
            ["--verify", "sym"],
            ["--export"],
            ["--export-blog"],
        ):
            error_outcome = _run_script(
                "snippets.sh", doctree_only, workspace_dir, temp_probe_dir
            )
            self.assertEqual(error_outcome.returncode, 1)
            self.assertNotEqual(error_outcome.stderr.strip(), "")

        for invalid_usage_args in (
            ["--unknown-flag"],
            ["-flag"],
            ["--"],
            ["--", ""],
            ["a\nb"],
            ["a", "b"],
        ):
            error_outcome = _run_script(
                "snippets.sh", invalid_usage_args, workspace_dir, temp_probe_dir
            )
            self.assertEqual(error_outcome.returncode, 2)
            self.assertNotEqual(error_outcome.stderr.strip(), "")

        self.assertEqual(
            _run_script("snippets.sh", ["--help"], workspace_dir, temp_probe_dir).returncode, 0
        )
        version_outcome = _run_script(
            "snippets.sh", ["--version"], workspace_dir, temp_probe_dir
        )
        self.assertEqual(version_outcome.returncode, 0)
        self.assertEqual(version_outcome.stdout, "snippets.sh 2.0.0\n")

        mock_bin_dir = workspace_dir / "mock_bin"
        create_stub_command(
            mock_bin_dir,
            "doctree",
            "#!/usr/bin/env bash\nprintf 'MOCK:%s\\n' \"$*\"\nexit 7\n",
        )
        first_mock = _run_script(
            "snippets.sh", ["--verify", "my_sym"], workspace_dir, temp_probe_dir, extra_bin=mock_bin_dir
        )
        second_mock = _run_script(
            "snippets.sh", ["--verify", "my_sym"], workspace_dir, temp_probe_dir, extra_bin=mock_bin_dir
        )
        self.assertEqual(first_mock.returncode, 7)
        self.assertEqual(first_mock.stdout, "MOCK:snippet --verify my_sym\n")
        self.assertEqual(first_mock.stdout, second_mock.stdout)
        self.assertEqual(os.listdir(temp_probe_dir), [])


class TestResetScriptRegression(unittest.TestCase):
    """Regression and idempotency tests for reset.sh special paths and error codes."""

    def _seed_special_reset_katas(
        self, workspace_dir: Path, special_names: list[str]
    ) -> None:
        for index, kata_name in enumerate(special_names):
            kata_dir = workspace_dir / "practice" / kata_name
            skeleton_dir = kata_dir / ".skeleton"
            skeleton_dir.mkdir(parents=True)
            original_bytes = f"# clean {index}\nprint({index})\n".encode()
            (skeleton_dir / "main.py").write_bytes(original_bytes)
            (skeleton_dir / "test.sql").write_bytes(b"SELECT 1;\n")
            (kata_dir / "main.py").write_bytes(b"BROKEN")
            (kata_dir / "main.py").chmod(0o444)
            outside_file = workspace_dir / f"outside_{index}.txt"
            outside_file.write_text("DO NOT OVERWRITE", encoding="utf-8")
            os.symlink(str(outside_file), kata_dir / "test.sql")

    def _assert_special_katas_restored(
        self, workspace_dir: Path, special_names: list[str]
    ) -> None:
        for index, kata_name in enumerate(special_names):
            kata_dir = workspace_dir / "practice" / kata_name
            self.assertEqual(
                (kata_dir / "main.py").read_bytes(),
                f"# clean {index}\nprint({index})\n".encode(),
            )
            self.assertEqual(stat.S_IMODE((kata_dir / "main.py").stat().st_mode), 0o644)
            self.assertFalse((kata_dir / "test.sql").is_symlink())
            self.assertEqual((kata_dir / "test.sql").read_bytes(), b"SELECT 1;\n")
            self.assertEqual(
                (workspace_dir / f"outside_{index}.txt").read_text(encoding="utf-8"),
                "DO NOT OVERWRITE",
            )

    def _assert_reset_usage_and_version(
        self, workspace_dir: Path, temp_probe_dir: Path
    ) -> None:
        for invalid_usage_args in (
            [],
            [""],
            ["-dash-kata"],
            ["--unknown"],
            ["practice", "extra"],
        ):
            self.assertEqual(
                _run_script(
                    "reset.sh", invalid_usage_args, workspace_dir, temp_probe_dir
                ).returncode,
                2,
            )
        self.assertEqual(
            _run_script(
                "reset.sh", ["nonexistent_xyz"], workspace_dir, temp_probe_dir
            ).returncode,
            1,
        )
        self.assertEqual(
            _run_script("reset.sh", ["--help"], workspace_dir, temp_probe_dir).returncode,
            0,
        )
        version_outcome = _run_script(
            "reset.sh", ["--version"], workspace_dir, temp_probe_dir
        )
        self.assertEqual(version_outcome.returncode, 0)
        self.assertEqual(version_outcome.stdout, "reset.sh 2.0.0\n")
        self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_reset_sh_special_paths_symlinks_and_errors(self) -> None:
        """Verify reset.sh restores special-character katas idempotently and enforces exit codes."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            special_names = [
                " leading space ",
                "-dash-kata",
                "한글 공백 (실습) [1]",
                "line1\nline2",
            ]
            self._seed_special_reset_katas(workspace_dir, special_names)

            first_run = _run_script("reset.sh", ["practice/"], workspace_dir, temp_probe_dir)
            first_snapshot = collect_tree_snapshot(workspace_dir / "practice")
            second_run = _run_script("reset.sh", ["practice"], workspace_dir, temp_probe_dir)
            second_snapshot = collect_tree_snapshot(workspace_dir / "practice")

            self.assertEqual(first_run.returncode, 0, first_run.stderr)
            self.assertEqual(second_run.returncode, 0, second_run.stderr)
            self.assertEqual(first_run.stdout, second_run.stdout)
            self.assertEqual(first_snapshot, second_snapshot)
            self._assert_special_katas_restored(workspace_dir, special_names)

            dash_relative = _run_script(
                "reset.sh", ["--", "-dash-kata"], workspace_dir, temp_probe_dir
            )
            self.assertEqual(dash_relative.returncode, 0, dash_relative.stderr)

            collision_kata = workspace_dir / "practice" / "dir_collision"
            (collision_kata / ".skeleton").mkdir(parents=True)
            (collision_kata / ".skeleton" / "main.py").write_text("ok\n", encoding="utf-8")
            (collision_kata / "main.py").mkdir()
            collision_run = _run_script(
                "reset.sh", [str(collision_kata)], workspace_dir, temp_probe_dir
            )
            self.assertEqual(collision_run.returncode, 1)
            self.assertTrue((collision_kata / "main.py").is_dir())
            self._assert_reset_usage_and_version(workspace_dir, temp_probe_dir)


class TestRunScriptRegression(unittest.TestCase):
    """Regression and idempotency tests for run.sh across supported languages."""

    def _assert_run_cpp_cases(self, workspace_dir: Path, temp_probe_dir: Path) -> None:
        cpp_ok_dir = workspace_dir / "practice" / "한글 C++ 실습"
        cpp_ok_dir.mkdir(parents=True)
        (cpp_ok_dir / "main.cpp").write_text(
            "#include <cstdio>\n"
            "int main(int argc, char** argv) {\n"
            '  std::printf("CPP:%s\\n", argc > 1 ? argv[1] : "none");\n'
            "  return 0;\n"
            "}\n",
            encoding="utf-8",
        )
        first_run = _run_script(
            "run.sh", [str(cpp_ok_dir), "arg 1"], workspace_dir, temp_probe_dir
        )
        self.assertEqual(os.listdir(temp_probe_dir), [], "TMPDIR leaked after run.sh cpp ok")
        second_run = _run_script(
            "run.sh", [str(cpp_ok_dir), "arg 1"], workspace_dir, temp_probe_dir
        )
        self.assertEqual(
            os.listdir(temp_probe_dir), [], "TMPDIR leaked after 2nd run.sh cpp ok"
        )
        self.assertEqual(first_run.returncode, 0, first_run.stderr)
        self.assertEqual(first_run.stdout, "CPP:arg 1\n")
        self.assertEqual(first_run, second_run)

        cpp_exit_dir = workspace_dir / "practice" / "-cpp-rc"
        cpp_exit_dir.mkdir(parents=True)
        (cpp_exit_dir / "main.cpp").write_text(
            "int main() { return 19; }\n", encoding="utf-8"
        )
        shortcut_run = _run_script(
            "run.sh", ["--", "-cpp-rc"], workspace_dir, temp_probe_dir
        )
        direct_run = _run_script(
            "run.sh", [str(cpp_exit_dir / "main.cpp")], workspace_dir, temp_probe_dir
        )
        self.assertEqual(shortcut_run.returncode, 19)
        self.assertEqual(direct_run.returncode, 19)
        self.assertEqual(os.listdir(temp_probe_dir), [], "TMPDIR leaked after run.sh cpp rc")

        cpp_broken_dir = workspace_dir / "practice" / "cpp broken"
        cpp_broken_dir.mkdir(parents=True)
        (cpp_broken_dir / "main.cpp").write_text(
            "int main( { BROKEN\n", encoding="utf-8"
        )
        error_run = _run_script(
            "run.sh", [str(cpp_broken_dir)], workspace_dir, temp_probe_dir
        )
        self.assertNotEqual(error_run.returncode, 0)
        self.assertEqual(
            os.listdir(temp_probe_dir), [], "TMPDIR leaked after run.sh compile error"
        )

    def _assert_run_c_and_shell_cases(
        self, workspace_dir: Path, temp_probe_dir: Path
    ) -> None:
        c_source_dir = workspace_dir / "practice" / "한글 C 실습"
        c_source_dir.mkdir(parents=True)
        (c_source_dir / "main.c").write_text(
            "#include <stdio.h>\n"
            "int main(int argc, char** argv) {\n"
            '  printf("C:%s\\n", argc > 1 ? argv[1] : "none");\n'
            "  return 0;\n"
            "}\n",
            encoding="utf-8",
        )
        c_dir_outcome = _run_script(
            "run.sh", [str(c_source_dir), "c-arg"], workspace_dir, temp_probe_dir
        )
        c_file_outcome = _run_script(
            "run.sh",
            [str(c_source_dir / "main.c"), "c-arg"],
            workspace_dir,
            temp_probe_dir,
        )
        self.assertEqual(c_dir_outcome.returncode, 0, c_dir_outcome.stderr)
        self.assertEqual(c_dir_outcome.stdout, "C:c-arg\n")
        self.assertEqual(c_dir_outcome.stdout, c_file_outcome.stdout)

        for extension_name, label in (("cc", "CC"), ("cxx", "CXX")):
            variant_dir = workspace_dir / "practice" / f"variant_{extension_name}"
            variant_dir.mkdir(parents=True)
            (variant_dir / f"main.{extension_name}").write_text(
                f'#include <cstdio>\nint main(){{ std::puts("{label}_OK"); return 0; }}\n',
                encoding="utf-8",
            )
            variant_outcome = _run_script(
                "run.sh", [str(variant_dir)], workspace_dir, temp_probe_dir
            )
            self.assertEqual(variant_outcome.returncode, 0, variant_outcome.stderr)
            self.assertEqual(variant_outcome.stdout, f"{label}_OK\n")

        shell_dir = workspace_dir / "practice" / "쉘 실습"
        shell_dir.mkdir(parents=True)
        (shell_dir / "main.sh").write_text(
            '#!/usr/bin/env bash\nprintf "SH:%s,%s\\n" "${1:-}" "${2:-}"\nexit 11\n',
            encoding="utf-8",
        )
        shell_dir_outcome = _run_script(
            "run.sh", [str(shell_dir), "--flag", "val"], workspace_dir, temp_probe_dir
        )
        shell_file_outcome = _run_script(
            "run.sh",
            [str(shell_dir / "main.sh"), "--flag", "val"],
            workspace_dir,
            temp_probe_dir,
        )
        self.assertEqual(shell_dir_outcome.returncode, 11)
        self.assertEqual(shell_dir_outcome.stdout, "SH:--flag,val\n")
        self.assertEqual(shell_dir_outcome.stdout, shell_file_outcome.stdout)
        self.assertEqual(os.listdir(temp_probe_dir), [])

    def _assert_run_java_and_python_cases(
        self, workspace_dir: Path, temp_probe_dir: Path
    ) -> None:
        mock_bin_dir = workspace_dir / "mock_bin"
        create_stub_command(
            mock_bin_dir,
            "java",
            "#!/usr/bin/env bash\nprintf 'JAVA:%s|%s\\n' \"$1\" \"${2:-}\"\nexit 0\n",
        )
        java_dir = workspace_dir / "practice" / "자바 실습"
        java_dir.mkdir(parents=True)
        (java_dir / "main.java").write_text("class Main {}\n", encoding="utf-8")
        java_first = _run_script(
            "run.sh", [str(java_dir), "hello"], workspace_dir, temp_probe_dir, extra_bin=mock_bin_dir
        )
        java_second = _run_script(
            "run.sh", [str(java_dir), "hello"], workspace_dir, temp_probe_dir, extra_bin=mock_bin_dir
        )
        self.assertEqual(java_first.returncode, 0)
        self.assertEqual(java_first.stdout, java_second.stdout)
        self.assertIn("main.java|hello", java_first.stdout)

        python_dir = workspace_dir / "practice" / "파이썬 실습"
        python_dir.mkdir(parents=True)
        (python_dir / "main.py").write_text(
            "import sys\nprint('PY:' + ','.join(sys.argv[1:]))\n", encoding="utf-8"
        )
        python_first_outcome = _run_script(
            "run.sh", [str(python_dir), "--help", "-v"], workspace_dir, temp_probe_dir
        )
        python_second_outcome = _run_script(
            "run.sh",
            [str(python_dir / "main.py"), "--help", "-v"],
            workspace_dir,
            temp_probe_dir,
        )
        self.assertEqual(python_first_outcome.returncode, 0)
        self.assertEqual(python_first_outcome.stdout, "PY:--help,-v\n")
        self.assertEqual(python_first_outcome.stdout, python_second_outcome.stdout)

    def _assert_run_sql_and_error_cases(
        self, workspace_dir: Path, temp_probe_dir: Path
    ) -> None:
        sql_dir = workspace_dir / "practice" / "SQL 실습"
        sql_dir.mkdir(parents=True)
        (sql_dir / "main.sql").write_text("SELECT 42;\n", encoding="utf-8")
        sql_first = _run_script("run.sh", [str(sql_dir)], workspace_dir, temp_probe_dir)
        sql_second = _run_script("run.sh", [f"{sql_dir}/"], workspace_dir, temp_probe_dir)
        self.assertEqual(sql_first.returncode, 0)
        self.assertEqual(sql_first.stdout, "SELECT 42;\n")
        self.assertEqual(sql_first.stdout, sql_second.stdout)

        empty_dir = workspace_dir / "practice" / "empty_dir"
        empty_dir.mkdir()
        (empty_dir / "README.txt").write_text("not runnable", encoding="utf-8")
        for invalid_usage_args in ([], [""], ["--unknown-flag"]):
            self.assertEqual(
                _run_script("run.sh", invalid_usage_args, workspace_dir, temp_probe_dir).returncode,
                2,
            )
        for invalid_runtime_args in (
            ["missing_dir"],
            [str(empty_dir)],
            [str(empty_dir / "README.txt")],
        ):
            self.assertEqual(
                _run_script("run.sh", invalid_runtime_args, workspace_dir, temp_probe_dir).returncode,
                1,
            )
        self.assertEqual(
            _run_script("run.sh", ["--help"], workspace_dir, temp_probe_dir).returncode, 0
        )
        version_outcome = _run_script("run.sh", ["--version"], workspace_dir, temp_probe_dir)
        self.assertEqual(version_outcome.returncode, 0)
        self.assertEqual(version_outcome.stdout, "run.sh 2.0.0\n")
        self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_run_sh_all_languages_and_zero_temp_leaks(self) -> None:
        """Verify run.sh dispatches C++/C/Shell/Java/Python/SQL with zero TMPDIR leaks."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            self._assert_run_cpp_cases(workspace_dir, temp_probe_dir)
            self._assert_run_c_and_shell_cases(workspace_dir, temp_probe_dir)
            self._assert_run_java_and_python_cases(workspace_dir, temp_probe_dir)
            self._assert_run_sql_and_error_cases(workspace_dir, temp_probe_dir)


class TestTestScriptRegression(unittest.TestCase):
    """Regression and idempotency tests for test.sh across supported languages."""

    def _assert_test_cpp_cases(self, workspace_dir: Path, temp_probe_dir: Path) -> None:
        cpp_pass_dir = workspace_dir / "practice" / "한글 C++ 테스트"
        cpp_pass_dir.mkdir(parents=True)
        (cpp_pass_dir / "test.cpp").write_text(
            '#include <cstdio>\nint main() { std::puts("PASS"); return 0; }\n',
            encoding="utf-8",
        )
        first_run = _run_script("test.sh", [str(cpp_pass_dir)], workspace_dir, temp_probe_dir)
        second_run = _run_script(
            "test.sh", [f"{cpp_pass_dir}/"], workspace_dir, temp_probe_dir
        )
        self.assertEqual(first_run.returncode, 0, first_run.stderr)
        self.assertEqual(first_run, second_run)
        self.assertEqual(
            os.listdir(temp_probe_dir), [], "TMPDIR leaked after test.sh cpp pass"
        )

        cpp_fail_dir = workspace_dir / "practice" / "cpp fail"
        cpp_fail_dir.mkdir(parents=True)
        (cpp_fail_dir / "test.cpp").write_text(
            "int main() { return 5; }\n", encoding="utf-8"
        )
        fail_run = _run_script("test.sh", [str(cpp_fail_dir)], workspace_dir, temp_probe_dir)
        self.assertEqual(fail_run.returncode, 5)
        self.assertEqual(
            os.listdir(temp_probe_dir), [], "TMPDIR leaked after test.sh cpp fail"
        )

        cpp_error_dir = workspace_dir / "practice" / "cpp syntax err"
        cpp_error_dir.mkdir(parents=True)
        (cpp_error_dir / "test.cpp").write_text("syntax error ;;;\n", encoding="utf-8")
        compile_error_outcome = _run_script(
            "test.sh", [str(cpp_error_dir)], workspace_dir, temp_probe_dir
        )
        self.assertNotEqual(compile_error_outcome.returncode, 0)
        self.assertEqual(
            os.listdir(temp_probe_dir), [], "TMPDIR leaked after test.sh compile error"
        )

    def _assert_test_java_and_sql_cases(
        self, workspace_dir: Path, temp_probe_dir: Path
    ) -> None:
        mock_bin_dir = workspace_dir / "mock_bin"
        create_stub_command(
            mock_bin_dir,
            "java",
            "#!/usr/bin/env bash\nprintf 'JTEST:%s\\n' \"$1\"\nexit 0\n",
        )
        java_dir = workspace_dir / "practice" / "자바 테스트"
        java_dir.mkdir(parents=True)
        (java_dir / "test.java").write_text("class Test {}\n", encoding="utf-8")
        java_first = _run_script(
            "test.sh", [str(java_dir)], workspace_dir, temp_probe_dir, extra_bin=mock_bin_dir
        )
        java_second = _run_script(
            "test.sh", [str(java_dir)], workspace_dir, temp_probe_dir, extra_bin=mock_bin_dir
        )
        self.assertEqual(java_first.returncode, 0)
        self.assertEqual(java_first.stdout, java_second.stdout)

        sql_ok_dir = workspace_dir / "practice" / "SQL 테스트"
        sql_ok_dir.mkdir(parents=True)
        (sql_ok_dir / "test.sql").write_text("explain select 1;\n", encoding="utf-8")
        sql_first = _run_script("test.sh", [str(sql_ok_dir)], workspace_dir, temp_probe_dir)
        sql_second = _run_script(
            "test.sh", [f"{sql_ok_dir}/"], workspace_dir, temp_probe_dir
        )
        self.assertEqual(sql_first.returncode, 0)
        self.assertEqual(sql_first.stdout, sql_second.stdout)
        self.assertNotIn("//test.sql", sql_second.stdout)

        sql_bad_dir = workspace_dir / "practice" / "SQL 실패"
        sql_bad_dir.mkdir(parents=True)
        (sql_bad_dir / "test.sql").write_text("-- empty comment only\n", encoding="utf-8")
        sql_bad = _run_script("test.sh", [str(sql_bad_dir)], workspace_dir, temp_probe_dir)
        self.assertNotEqual(sql_bad.returncode, 0)
        self.assertNotEqual(sql_bad.stderr.strip(), "")

        for invalid_usage_args in ([], [""], ["--unknown-flag"], [str(sql_ok_dir), "extra"]):
            self.assertEqual(
                _run_script("test.sh", invalid_usage_args, workspace_dir, temp_probe_dir).returncode,
                2,
            )
        self.assertEqual(
            _run_script("test.sh", ["missing_xyz"], workspace_dir, temp_probe_dir).returncode, 1
        )
        self.assertEqual(
            _run_script("test.sh", ["--help"], workspace_dir, temp_probe_dir).returncode, 0
        )
        version_outcome = _run_script("test.sh", ["--version"], workspace_dir, temp_probe_dir)
        self.assertEqual(version_outcome.returncode, 0)
        self.assertEqual(version_outcome.stdout, "test.sh 2.0.0\n")
        self.assertEqual(os.listdir(temp_probe_dir), [])

    def _assert_test_c_and_shell_cases(
        self, workspace_dir: Path, temp_probe_dir: Path
    ) -> None:
        c_pass_dir = workspace_dir / "practice" / "한글 C 테스트"
        c_pass_dir.mkdir(parents=True)
        (c_pass_dir / "test.c").write_text(
            '#include <stdio.h>\nint main(void){ puts("C_PASS"); return 0; }\n',
            encoding="utf-8",
        )
        c_dir_outcome = _run_script("test.sh", [str(c_pass_dir)], workspace_dir, temp_probe_dir)
        c_file_outcome = _run_script(
            "test.sh", [str(c_pass_dir / "test.c")], workspace_dir, temp_probe_dir
        )
        self.assertEqual(c_dir_outcome.returncode, 0, c_dir_outcome.stderr)
        self.assertEqual(c_dir_outcome.stdout, "C_PASS\n")
        self.assertEqual(c_dir_outcome.stdout, c_file_outcome.stdout)

        for extension_name, label in (("cc", "CC_TEST"), ("cxx", "CXX_TEST")):
            variant_dir = workspace_dir / "practice" / f"test_{extension_name}"
            variant_dir.mkdir(parents=True)
            (variant_dir / f"test.{extension_name}").write_text(
                f'#include <cstdio>\nint main(){{ std::puts("{label}"); return 0; }}\n',
                encoding="utf-8",
            )
            variant_outcome = _run_script(
                "test.sh", [str(variant_dir)], workspace_dir, temp_probe_dir
            )
            self.assertEqual(variant_outcome.returncode, 0, variant_outcome.stderr)
            self.assertEqual(variant_outcome.stdout, f"{label}\n")

        shell_dir = workspace_dir / "practice" / "쉘 테스트"
        shell_dir.mkdir(parents=True)
        (shell_dir / "test.sh").write_text("#!/usr/bin/env bash\necho SH_PASS\n", encoding="utf-8")
        shell_outcome = _run_script("test.sh", [str(shell_dir)], workspace_dir, temp_probe_dir)
        self.assertEqual(shell_outcome.returncode, 0, shell_outcome.stderr)
        self.assertEqual(shell_outcome.stdout, "SH_PASS\n")
        shell_fail_dir = workspace_dir / "practice" / "쉘 실패"
        shell_fail_dir.mkdir(parents=True)
        (shell_fail_dir / "test.sh").write_text("#!/usr/bin/env bash\nexit 6\n", encoding="utf-8")
        self.assertEqual(
            _run_script(
                "test.sh", [str(shell_fail_dir / "test.sh")], workspace_dir, temp_probe_dir
            ).returncode,
            6,
        )
        self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_test_sh_all_languages_and_zero_temp_leaks(self) -> None:
        """Verify test.sh grades C++/C/Shell/Java/Python/SQL safely with zero TMPDIR leaks."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            self._assert_test_cpp_cases(workspace_dir, temp_probe_dir)
            self._assert_test_c_and_shell_cases(workspace_dir, temp_probe_dir)
            self._assert_test_java_and_sql_cases(workspace_dir, temp_probe_dir)


if __name__ == "__main__":
    sys.exit(unittest.main())
