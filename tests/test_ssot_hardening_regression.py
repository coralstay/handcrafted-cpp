# ---
# title: tests/test_ssot_hardening_regression.py
# description: doctree SSOT 2.0.0 및 Round 4 회귀 테스트(errexit·권한·TMPDIR·SQL 인용·@argfile·grep rc=2·옵션 값 누락)
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-12-12'
# updated_date: '2026-12-12'
# ---
# [왜] Round 3·4 검증에서 확인된 reset.sh POSIX set -e(errexit) 무력화·.skeleton 권한·사전검증·.DS_Store·TMPDIR,
#   run.sh/test.sh @argfile 인자 주입(OpenJDK JEP 330)·네이티브 TMPDIR, test.sh SQL 블록주석·단일따옴표 문자열·
#   권한 오류·단어 경계(SELECTOR/CREATED_AT), locate.sh/snippets.sh GREP_OPTIONS·NO_COLOR·grep rc=2 전파·
#   값 누락 옵션 종료 코드 2·FREERIDE_TRACK_ROOT·--export-path/--export-blog-dir·TS/JS를 영구 회귀 방어한다.
#   출처: 『유닛 테스팅 단위 테스트』 Ch.4, 『레거시코드활용전략』, 『리팩터링 2판』 Ch.6(모듈 추출),
#   『Code Complete 2』 Ch.8·11, 『읽기 쉬운 코드』 Ch.2–3,
#   Papadakis et al. 2019 (DOI:10.1016/bs.adcom.2018.03.015), ISO/IEC/IEEE 29119-4,
#   ISTQB CTFL v4.0.1 §4.3, OpenJDK JEP 330 (https://openjdk.org/jeps/330),
#   POSIX.1-2024 §12.2 / set -e (errexit), no-color.org, clig.dev, Google Shell Style Guide.
# [동작] 준비: 격리 임시 트랙·권한 차단 파일·스텁 런타임(doctree/java/tsx/node/mv/sort) 구성 →
#   실행: 오염된 환경·권한 오류·단일따옴표 SQL·@evil.java·미존재/상대 TMPDIR·결함 주입에서 6종 스크립트 실행 →
#   단언: ANSI 0건, grep rc=2 및 누락 값 종료 2 전파, SQL 인용/권한/블록주석 정확 판정,
#   run.sh·test.sh @argfile ./ 방어, reset.sh errexit·무누수·사전검증 원자성·.DS_Store 건너뛰기 검증
# [확인] python3 -B -m unittest, pytest -p no:cacheprovider, arch-fitness.py --strict tests,
#   ruff check --no-cache tests, source-header lint --strict scripts tests 통과.
# [한계] TypeScript/JavaScript·Java·doctree 위임 및 mv/sort 결함 주입은 격리 PATH 스텁으로 검증한다.
"""Regression tests for doctree SSOT 2.0.0 SQL, JEP 330, env hygiene, track-root, and TS/JS."""

# ruff: noqa: ERA001

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

try:
    from tests.script_test_harness import (
        RunOptions,
        available_shell_binaries,
        create_stub_command,
        execute_script,
    )
except ModuleNotFoundError:
    from script_test_harness import (  # type: ignore[no-redef]
        RunOptions,
        available_shell_binaries,
        create_stub_command,
        execute_script,
    )


class TestSearchHygieneAndTrackRootRegression(unittest.TestCase):
    """Verify locate.sh and snippets.sh env hygiene, FREERIDE_TRACK_ROOT, and export flags."""

    def test_locate_grep_options_no_color_and_track_root(self) -> None:
        """Ensure locate.sh resists GREP_OPTIONS, honors NO_COLOR, and respects FREERIDE_TRACK_ROOT."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            track_dir = workspace_dir / "track_root"
            (track_dir / "practice").mkdir(parents=True)
            (track_dir / "practice" / "main.py").write_text("print('locate_hit')\n", encoding="utf-8")

            color_outcome = execute_script(
                "locate.sh",
                ["locate_hit"],
                track_dir,
                temp_probe_dir,
                RunOptions(no_color="1", grep_options="--color=always"),
            )
            self.assertEqual(color_outcome.returncode, 0)
            self.assertIn("locate_hit", color_outcome.stdout)
            self.assertNotIn("\x1b[", color_outcome.stdout)

            inverted_outcome = execute_script(
                "locate.sh",
                ["NONEXISTENT_TOKEN_999"],
                track_dir,
                temp_probe_dir,
                RunOptions(grep_options="-v"),
            )
            self.assertEqual(inverted_outcome.returncode, 0)
            self.assertEqual(inverted_outcome.stdout, "")

            unrelated_cwd = workspace_dir / "unrelated_cwd"
            unrelated_cwd.mkdir()
            track_root_outcome = execute_script(
                "locate.sh",
                ["locate_hit"],
                unrelated_cwd,
                temp_probe_dir,
                RunOptions(track_root=str(track_dir)),
            )
            self.assertEqual(track_root_outcome.returncode, 0)
            self.assertIn("locate_hit", track_root_outcome.stdout)
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_snippets_grep_options_export_flags_and_track_root(self) -> None:
        """Ensure snippets.sh handles GREP_OPTIONS, --export-path, and FREERIDE_TRACK_ROOT."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            track_dir = workspace_dir / "track_root"
            (track_dir / "practice").mkdir(parents=True)
            (track_dir / "practice" / "main.py").write_text("# @snippet demo_tok\n", encoding="utf-8")

            color_outcome = execute_script(
                "snippets.sh",
                ["demo_tok"],
                track_dir,
                temp_probe_dir,
                RunOptions(no_color="1", grep_options="--color=always"),
            )
            self.assertEqual(color_outcome.returncode, 0)
            self.assertIn("demo_tok", color_outcome.stdout)
            self.assertNotIn("\x1b[", color_outcome.stdout)

            inverted_outcome = execute_script(
                "snippets.sh",
                ["NONEXISTENT_SNIPPET_999"],
                track_dir,
                temp_probe_dir,
                RunOptions(grep_options="-v"),
            )
            self.assertEqual(inverted_outcome.returncode, 0)
            self.assertEqual(inverted_outcome.stdout, "")

            for official_args in (
                ["--export-path", "/tmp/out.md"],
                ["--export-blog-dir", "/tmp/blog"],
                ["--include-unverified"],
            ):
                offline_outcome = execute_script(
                    "snippets.sh", official_args, track_dir, temp_probe_dir
                )
                self.assertEqual(offline_outcome.returncode, 1, f"expected 1 for {official_args}")

            self._assert_snippets_track_root_forwarding(workspace_dir, track_dir, temp_probe_dir)

    def _assert_snippets_track_root_forwarding(
        self, workspace_dir: Path, track_dir: Path, temp_probe_dir: Path
    ) -> None:
        unrelated_cwd = workspace_dir / "unrelated_cwd"
        unrelated_cwd.mkdir()
        offline_root = execute_script(
            "snippets.sh",
            ["demo_tok"],
            unrelated_cwd,
            temp_probe_dir,
            RunOptions(track_root=str(track_dir)),
        )
        self.assertEqual(offline_root.returncode, 0)
        self.assertIn("demo_tok", offline_root.stdout)

        mock_bin_dir = workspace_dir / "mock_bin"
        create_stub_command(
            mock_bin_dir,
            "doctree",
            "#!/usr/bin/env bash\nprintf 'MOCK:%s\\n' \"$*\"\nexit 7\n",
        )
        forwarded = execute_script(
            "snippets.sh",
            ["--export", "--export-path", "/tmp/out.md"],
            unrelated_cwd,
            temp_probe_dir,
            RunOptions(extra_bin=mock_bin_dir, track_root=str(track_dir)),
        )
        self.assertEqual(forwarded.returncode, 7)
        self.assertEqual(
            forwarded.stdout,
            f"MOCK:snippet --path={track_dir} --export --export-path /tmp/out.md\n",
        )
        explicit_path = execute_script(
            "snippets.sh",
            ["--path", "/custom/root", "--status"],
            unrelated_cwd,
            temp_probe_dir,
            RunOptions(extra_bin=mock_bin_dir, track_root=str(track_dir)),
        )
        self.assertEqual(explicit_path.stdout, "MOCK:snippet --path /custom/root --status\n")
        explicit_equals_path = execute_script(
            "snippets.sh",
            ["--path=/custom/root", "--status"],
            unrelated_cwd,
            temp_probe_dir,
            RunOptions(extra_bin=mock_bin_dir, track_root=str(track_dir)),
        )
        self.assertEqual(
            explicit_equals_path.stdout,
            "MOCK:snippet --path=/custom/root --status\n",
        )

    def test_locate_and_snippets_propagate_grep_rc2_and_keep_rc1_zero(self) -> None:
        """Propagate grep exit code >1 on unreadable files while keeping no-match exit 0."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            practice_dir = workspace_dir / "practice"
            practice_dir.mkdir()
            readable_file = practice_dir / "readable.txt"
            readable_file.write_text("known_token\n", encoding="utf-8")

            for script_name in ("locate.sh", "snippets.sh"):
                no_match = execute_script(
                    script_name, ["ABSENT_QUERY_404"], workspace_dir, temp_probe_dir
                )
                self.assertEqual(no_match.returncode, 0, f"{script_name} no-match")
                self.assertEqual(no_match.stdout, "")

            if os.geteuid() == 0:
                return
            locked_file = practice_dir / "unreadable.txt"
            locked_file.write_text("secret_needle\n", encoding="utf-8")
            locked_file.chmod(0o000)
            try:
                for script_name in ("locate.sh", "snippets.sh"):
                    error_outcome = execute_script(
                        script_name, ["secret_needle"], workspace_dir, temp_probe_dir
                    )
                    self.assertGreater(
                        error_outcome.returncode,
                        1,
                        f"{script_name} swallowed grep rc=2: {error_outcome}",
                    )
                    self.assertNotEqual(error_outcome.stderr.strip(), "")
            finally:
                locked_file.chmod(0o644)

    def test_snippets_rejects_missing_option_values_and_accepts_dash_value(self) -> None:
        """Reject trailing value-requiring flags with exit 2 and accept dash-prefixed values."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            mock_bin_dir = workspace_dir / "mock_bin"
            create_stub_command(
                mock_bin_dir,
                "doctree",
                "#!/usr/bin/env bash\nprintf 'MOCK:%s\\n' \"$*\"\nexit 7\n",
            )
            value_flags = (
                "--verify",
                "--reviewer",
                "--path",
                "--export-path",
                "--export-blog-dir",
            )
            for flag_name in value_flags:
                offline_missing = execute_script(
                    "snippets.sh", [flag_name], workspace_dir, temp_probe_dir
                )
                self.assertEqual(offline_missing.returncode, 2, f"offline {flag_name}")
                self.assertIn("옵션에 값이 필요합니다", offline_missing.stderr)

                online_missing = execute_script(
                    "snippets.sh",
                    [flag_name],
                    workspace_dir,
                    temp_probe_dir,
                    RunOptions(extra_bin=mock_bin_dir),
                )
                self.assertEqual(online_missing.returncode, 2, f"online {flag_name}")
                self.assertEqual(online_missing.stdout, "")

            dash_value = execute_script(
                "snippets.sh",
                ["--verify", "-dash-symbol"],
                workspace_dir,
                temp_probe_dir,
                RunOptions(extra_bin=mock_bin_dir),
            )
            self.assertEqual(dash_value.returncode, 7)
            self.assertEqual(dash_value.stdout, "MOCK:snippet --verify -dash-symbol\n")


class TestSqlBlockCommentAndJsTsRegression(unittest.TestCase):
    """Verify SQL block comment stripping, GREP_OPTIONS immunity, and TS/JS dispatch."""

    def test_sql_block_comments_and_grep_options_hygiene(self) -> None:
        """Reject comment-only and substring-only SQL tokens while resisting GREP_OPTIONS=-v."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            sql_dir = workspace_dir / "practice" / "sql_cases"
            sql_dir.mkdir(parents=True)

            for invalid_sql in (
                "/* SELECT 1; */\n",
                "/*\nSELECT * FROM users;\n*/\n",
                "-- only comment\n",
                "'hello' -- SELECT 1;\n",
                "'hello' /* SELECT 1; */\n",
                "SELECTOR 1;\n",
                "MY_SELECT_COL = 1;\n",
                "CREATED_AT = 2;\n",
                "WITHOUT_KEYWORD;\n",
                "REINSERTED;\n",
            ):
                (sql_dir / "test.sql").write_text(invalid_sql, encoding="utf-8")
                outcome = execute_script(
                    "test.sh",
                    [str(sql_dir)],
                    workspace_dir,
                    temp_probe_dir,
                    RunOptions(grep_options="-v"),
                )
                self.assertEqual(outcome.returncode, 1, f"expected 1 for {invalid_sql!r}")

            for valid_sql in (
                "SELECT 1;\n",
                "/* leading */ SELECT 1;\n",
                "/* leading */SELECT 1;\n",
                "'--' SELECT 1;\n",
                "'/*' SELECT 1;\n",
                "'it''s -- still string' SELECT 1;\n",
                "(VALUES (1));\n",
            ):
                (sql_dir / "test.sql").write_text(valid_sql, encoding="utf-8")
                outcome = execute_script(
                    "test.sh",
                    [str(sql_dir)],
                    workspace_dir,
                    temp_probe_dir,
                    RunOptions(grep_options="-v"),
                )
                self.assertEqual(outcome.returncode, 0, f"expected 0 for {valid_sql!r}")
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_test_sh_rejects_unreadable_sql_file_with_permission_error(self) -> None:
        """Report an explicit permission error when test.sql is unreadable (chmod 000)."""
        if os.geteuid() == 0:
            return
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            sql_dir = workspace_dir / "practice" / "sql_locked"
            sql_dir.mkdir(parents=True)
            sql_file = sql_dir / "test.sql"
            sql_file.write_text("SELECT 1;\n", encoding="utf-8")
            sql_file.chmod(0o000)
            try:
                for target_arg in (str(sql_dir), str(sql_file)):
                    outcome = execute_script(
                        "test.sh", [target_arg], workspace_dir, temp_probe_dir
                    )
                    self.assertEqual(outcome.returncode, 1, target_arg)
                    self.assertIn("권한 오류", outcome.stderr)
                    self.assertNotIn("SQL test verified", outcome.stdout)
            finally:
                sql_file.chmod(0o644)

    def test_test_sh_guards_java_atfile_injection(self) -> None:
        """Ensure both run.sh and test.sh prefix @*.java with ./ to block JEP 330 @argfile."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            mock_bin_dir = workspace_dir / "mock_bin"
            create_stub_command(
                mock_bin_dir,
                "java",
                '#!/usr/bin/env bash\ncase "$1" in @*) exit 99 ;; esac\nprintf \'JAVA_SAFE:%s\\n\' "$1"\n',
            )
            at_java_file = workspace_dir / "@evil.java"
            at_java_file.write_text("class EvilTest {}\n", encoding="utf-8")

            for script_name in ("run.sh", "test.sh"):
                for cli_args in (["@evil.java"], ["--", "@evil.java"], ["./@evil.java"]):
                    outcome = execute_script(
                        script_name,
                        cli_args,
                        workspace_dir,
                        temp_probe_dir,
                        RunOptions(extra_bin=mock_bin_dir),
                    )
                    self.assertEqual(
                        outcome.returncode, 0, f"{script_name} {cli_args}: {outcome.stderr}"
                    )
                    self.assertEqual(outcome.stdout, "JAVA_SAFE:./@evil.java\n")
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_run_and_test_native_tmpdir_validation_and_relative_paths(self) -> None:
        """Fail cleanly on missing TMPDIR and clean relative/trailing-slash TMPDIR for C++."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            relative_temp_dir = workspace_dir / "rel_native_temp"
            relative_temp_dir.mkdir()
            kata_dir = workspace_dir / "practice" / "native_tmpdir_case"
            kata_dir.mkdir(parents=True)
            (kata_dir / "main.cpp").write_text(
                '#include <cstdio>\nint main(){ std::puts("NATIVE_RUN"); return 0; }\n',
                encoding="utf-8",
            )
            (kata_dir / "test.cpp").write_text(
                '#include <cstdio>\nint main(){ std::puts("NATIVE_TEST"); return 0; }\n',
                encoding="utf-8",
            )

            missing_tmpdir = str(workspace_dir / "does_not_exist_tmpdir")
            for script_name, expected_stdout in (
                ("run.sh", "NATIVE_RUN\n"),
                ("test.sh", "NATIVE_TEST\n"),
            ):
                missing_outcome = execute_script(
                    script_name,
                    [str(kata_dir)],
                    workspace_dir,
                    temp_probe_dir,
                    RunOptions(tmpdir_override=missing_tmpdir),
                )
                self.assertEqual(missing_outcome.returncode, 1, script_name)
                self.assertIn("임시 디렉터리 오류", missing_outcome.stderr)

                for valid_tmpdir in ("rel_native_temp", "./rel_native_temp", f"{temp_probe_dir}///"):
                    valid_outcome = execute_script(
                        script_name,
                        [str(kata_dir)],
                        workspace_dir,
                        temp_probe_dir,
                        RunOptions(tmpdir_override=valid_tmpdir),
                    )
                    self.assertEqual(valid_outcome.returncode, 0, valid_outcome.stderr)
                    self.assertEqual(valid_outcome.stdout, expected_stdout)
            self.assertEqual(os.listdir(relative_temp_dir), [])
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_run_and_test_dispatch_typescript_and_javascript(self) -> None:
        """Verify run.sh and test.sh dispatch .ts/.js entrypoints in dir and file modes."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            mock_bin_dir = workspace_dir / "mock_bin"
            create_stub_command(
                mock_bin_dir,
                "tsx",
                "#!/usr/bin/env bash\nprintf 'TSX:%s\\n' \"$*\"\n",
            )
            create_stub_command(
                mock_bin_dir,
                "node",
                "#!/usr/bin/env bash\nprintf 'NODE:%s\\n' \"$*\"\n",
            )

            for script_name, prefix in (("run.sh", "main"), ("test.sh", "test")):
                for extension_name, expected_tag in (("ts", "TSX:"), ("js", "NODE:")):
                    kata_dir = workspace_dir / "practice" / f"{prefix}_{extension_name}"
                    kata_dir.mkdir(parents=True)
                    source_file = kata_dir / f"{prefix}.{extension_name}"
                    source_file.write_text("console.log('ok')\n", encoding="utf-8")
                    dir_outcome = execute_script(
                        script_name,
                        [str(kata_dir)],
                        workspace_dir,
                        temp_probe_dir,
                        RunOptions(extra_bin=mock_bin_dir),
                    )
                    file_outcome = execute_script(
                        script_name,
                        [str(source_file)],
                        workspace_dir,
                        temp_probe_dir,
                        RunOptions(extra_bin=mock_bin_dir),
                    )
                    self.assertEqual(dir_outcome.returncode, 0, dir_outcome.stderr)
                    self.assertIn(expected_tag, dir_outcome.stdout)
                    self.assertEqual(dir_outcome.stdout, file_outcome.stdout)
            self.assertEqual(os.listdir(temp_probe_dir), [])


class TestResetHardeningAndErrexitRegression(unittest.TestCase):
    """Verify reset.sh permission checks, atomic prevalidation, .DS_Store, TMPDIR, and errexit."""

    def test_reset_skeleton_dir_permission_modes_report_permission_error(self) -> None:
        """Reject unreadable (0111) or non-traversable (0444/0000) .skeleton with permission error."""
        if os.geteuid() == 0:
            return
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / "perm_kata"
            skeleton_dir = kata_dir / ".skeleton"
            skeleton_dir.mkdir(parents=True)
            (skeleton_dir / "main.py").write_text("CLEAN\n", encoding="utf-8")
            (kata_dir / "main.py").write_text("BEFORE\n", encoding="utf-8")

            for locked_mode in (0o000, 0o111, 0o444):
                skeleton_dir.chmod(locked_mode)
                try:
                    outcome = execute_script(
                        "reset.sh", ["practice/perm_kata"], workspace_dir, temp_probe_dir
                    )
                    self.assertEqual(outcome.returncode, 1, f"mode={oct(locked_mode)}")
                    self.assertIn("권한 오류", outcome.stderr, f"mode={oct(locked_mode)}")
                    self.assertNotIn("초기화 완료", outcome.stdout)
                finally:
                    skeleton_dir.chmod(0o755)
            self.assertEqual((kata_dir / "main.py").read_text(encoding="utf-8"), "BEFORE\n")
            self.assertEqual(list(kata_dir.glob(".reset.*")), [])
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_reset_prevalidates_unreadable_skeleton_file_before_mutating_kata(self) -> None:
        """Abort before mutating earlier files when a later .skeleton entry is unreadable."""
        if os.geteuid() == 0:
            return
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / "atomic_preval_kata"
            skeleton_dir = kata_dir / ".skeleton"
            skeleton_dir.mkdir(parents=True)
            (skeleton_dir / "a_first.py").write_text("AFTER\n", encoding="utf-8")
            locked_second = skeleton_dir / "b_locked.py"
            locked_second.write_text("LOCKED\n", encoding="utf-8")
            (kata_dir / "a_first.py").write_text("BEFORE\n", encoding="utf-8")
            locked_second.chmod(0o000)
            try:
                for target_arg in ("practice/atomic_preval_kata", "practice"):
                    outcome = execute_script(
                        "reset.sh", [target_arg], workspace_dir, temp_probe_dir
                    )
                    self.assertEqual(outcome.returncode, 1, target_arg)
                    self.assertIn("권한 오류", outcome.stderr)
                    self.assertNotIn("초기화 완료", outcome.stdout)
                    self.assertEqual(
                        (kata_dir / "a_first.py").read_text(encoding="utf-8"), "BEFORE\n"
                    )
            finally:
                locked_second.chmod(0o644)
            self.assertEqual(list(kata_dir.glob(".reset.*")), [])
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_reset_skips_ds_store_in_skeleton_during_prevalidate_and_restore(self) -> None:
        """Ignore .DS_Store entries inside .skeleton during both prevalidation and restoration."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()

            normal_kata = workspace_dir / "practice" / "ds_normal"
            (normal_kata / ".skeleton").mkdir(parents=True)
            (normal_kata / ".skeleton" / "main.py").write_text("CLEAN1\n", encoding="utf-8")
            (normal_kata / ".skeleton" / ".DS_Store").write_bytes(b"finder_meta")

            locked_kata = workspace_dir / "practice" / "ds_locked"
            (locked_kata / ".skeleton").mkdir(parents=True)
            (locked_kata / ".skeleton" / "main.py").write_text("CLEAN2\n", encoding="utf-8")
            locked_ds_store = locked_kata / ".skeleton" / ".DS_Store"
            locked_ds_store.write_bytes(b"locked_finder_meta")
            if os.geteuid() != 0:
                locked_ds_store.chmod(0o000)
            try:
                outcome = execute_script(
                    "reset.sh", ["practice"], workspace_dir, temp_probe_dir
                )
                self.assertEqual(outcome.returncode, 0, outcome.stderr)
                self.assertEqual((normal_kata / "main.py").read_text(encoding="utf-8"), "CLEAN1\n")
                self.assertEqual((locked_kata / "main.py").read_text(encoding="utf-8"), "CLEAN2\n")
                self.assertFalse((normal_kata / ".DS_Store").exists())
                self.assertFalse((locked_kata / ".DS_Store").exists())
            finally:
                locked_ds_store.chmod(0o644)
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_reset_tmpdir_validation_and_relative_paths(self) -> None:
        """Reject nonexistent TMPDIR with diagnostic error and accept relative/trailing TMPDIR."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            relative_temp_dir = workspace_dir / "rel_reset_temp"
            relative_temp_dir.mkdir()
            kata_dir = workspace_dir / "practice" / "tmpdir_kata"
            (kata_dir / ".skeleton").mkdir(parents=True)
            (kata_dir / ".skeleton" / "main.py").write_text("CLEAN\n", encoding="utf-8")
            (kata_dir / "main.py").write_text("DIRTY\n", encoding="utf-8")

            missing_outcome = execute_script(
                "reset.sh",
                ["practice/tmpdir_kata"],
                workspace_dir,
                temp_probe_dir,
                RunOptions(tmpdir_override=str(workspace_dir / "no_such_reset_tmpdir")),
            )
            self.assertEqual(missing_outcome.returncode, 1)
            self.assertIn("임시 디렉터리 오류", missing_outcome.stderr)
            self.assertEqual((kata_dir / "main.py").read_text(encoding="utf-8"), "DIRTY\n")

            for valid_tmpdir in ("rel_reset_temp", "./rel_reset_temp", f"{temp_probe_dir}///"):
                (kata_dir / "main.py").write_text("DIRTY\n", encoding="utf-8")
                valid_outcome = execute_script(
                    "reset.sh",
                    ["practice/tmpdir_kata"],
                    workspace_dir,
                    temp_probe_dir,
                    RunOptions(tmpdir_override=valid_tmpdir),
                )
                self.assertEqual(valid_outcome.returncode, 0, valid_outcome.stderr)
                self.assertEqual((kata_dir / "main.py").read_text(encoding="utf-8"), "CLEAN\n")
            self.assertEqual(os.listdir(relative_temp_dir), [])
            self.assertEqual(os.listdir(temp_probe_dir), [])

    def test_reset_preserves_posix_errexit_and_cleans_temp_on_faults_across_shells(self) -> None:
        """Fail non-zero with zero .reset.*/TMPDIR leaks when mv or sort fails under bash/zsh."""
        for failing_command in ("mv", "sort"):
            for target_arg in ("practice", "practice/k1"):
                self._assert_fault_injected_reset_aborts_cleanly(failing_command, target_arg)

    def _assert_fault_injected_reset_aborts_cleanly(
        self, failing_command: str, target_arg: str
    ) -> None:
        for shell_binary in available_shell_binaries():
            with tempfile.TemporaryDirectory() as temp_root:
                workspace_dir = Path(temp_root)
                temp_probe_dir = workspace_dir / "temp_probe"
                temp_probe_dir.mkdir()
                stub_bin_dir = workspace_dir / "fault_bin"
                create_stub_command(stub_bin_dir, failing_command, "#!/bin/sh\nexit 1\n")
                kata_dir = workspace_dir / "practice" / "k1"
                (kata_dir / ".skeleton").mkdir(parents=True)
                (kata_dir / ".skeleton" / "main.py").write_text("CLEAN\n", encoding="utf-8")
                (kata_dir / "main.py").write_text("CORRUPTED_USER\n", encoding="utf-8")

                outcome = execute_script(
                    "reset.sh",
                    [target_arg],
                    workspace_dir,
                    temp_probe_dir,
                    RunOptions(shell_binary=shell_binary, extra_bin=stub_bin_dir),
                )
                self.assertNotEqual(
                    outcome.returncode,
                    0,
                    f"{shell_binary} {failing_command} {target_arg} silently returned 0",
                )
                self.assertNotIn("초기화 완료", outcome.stdout)
                self.assertEqual(
                    (kata_dir / "main.py").read_text(encoding="utf-8"), "CORRUPTED_USER\n"
                )
                self.assertEqual(
                    list(kata_dir.glob(".reset.*")),
                    [],
                    f"{shell_binary} {failing_command} {target_arg} leaked .reset.*",
                )
                self.assertEqual(
                    os.listdir(temp_probe_dir),
                    [],
                    f"{shell_binary} {failing_command} {target_arg} leaked TMPDIR",
                )


if __name__ == "__main__":
    sys.exit(unittest.main())
