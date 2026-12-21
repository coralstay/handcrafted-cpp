# ---
# title: tests/test_shell_mutation.py
# description: scripts/*.sh 6종의 57종 실제 행위 테스트 스위트 기반 변이 테스트(Mutation Score 100% 검증)
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-12-12'
# updated_date: '2026-12-12'
# ---
# [왜] 기존 test_shell_mutation.py + shell_mutation_probes.py는 실제 행위 테스트 스위트 대신
#   전용 사설 프로브만 실행하는 순환 구조여서, 실제 스위트의 11개 변이체 생존(run.sh @argfile,
#   reset.sh .skeleton 권한/사전검증/.DS_Store/TMPDIR, test.sh SQL 인용/권한, locate/snippets grep rc=2·값 누락)을
#   가리고 있었다. 사설 프로브를 전면 폐기하고 override_scripts_dir 샌드박스 위에서 실제 unittest 행위 테스트를
#   직접 실행해 57개 비동치 변이체 전수 살해(100%)와 reset.sh POSIX errexit/zsh POSIX_TRAPS 회귀를 검증한다.
#   출처: Papadakis et al. 2019 (DOI:10.1016/bs.adcom.2018.03.015), Jia & Harman(2011) Mutation Testing,
#   ISO/IEC/IEEE 29119-4, ISTQB CTFL v4.0.1 §4.3, MITRE CWE-22, MITRE CWE-59,
#   OpenJDK JEP 330 (https://openjdk.org/jeps/330), 『유닛 테스팅 단위 테스트』 Ch.1·4,
#   『레거시코드활용전략』, 『리팩터링 2판』 Ch.6, 『Code Complete 2』 Ch.7·8·11, 『읽기 쉬운 코드』 Ch.2–3,
#   POSIX.1-2024 set -e (errexit) / pipefail, no-color.org, Google Shell Style Guide.
# [동작] 준비: 격리 샌드박스에 scripts/*.sh 복제 및 실제 행위 테스트 기준선(무변이) 통과 검증 →
#   실행: 57개 실행 코드 변이체 각각에 대해 단일 변이 주입 후 override_scripts_dir 아래에서
#   실제 행위 테스트(test_scripts_idempotency, test_ssot_hardening_regression, test_concurrency_and_signals,
#   test_differential_and_metamorphic)를 failfast 모드로 실행 →
#   단언: 모든 비동치 변이체가 실제 행위 테스트 스위트에 의해 살해(생존자 0건, 100%)됨을 검증
# [확인] python3 -B -m unittest, pytest -p no:cacheprovider, arch-fitness.py --strict tests,
#   ruff check --no-cache tests, source-header lint --strict scripts tests 통과.
# [한계] 변이 테스트는 6개 셸 스크립트의 보안·원자성·errexit·환경위생·언어분배·CLI 계약 핵심 57개 지점을 대상으로 하며
#   다중 초 소요 스트레스/PBT 테스트 대신 결정적 행위 회귀 스위트를 실행한다.
"""Real-suite mutation testing verifying 100% kill rate across 57 canonical shell mutants."""

# ruff: noqa: ERA001

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

try:
    from tests.script_test_harness import SCRIPTS_DIR, override_scripts_dir
except ModuleNotFoundError:
    from script_test_harness import (  # type: ignore[no-redef]
        SCRIPTS_DIR,
        override_scripts_dir,
    )


@dataclass(frozen=True)
class RealSuiteMutantSpec:
    """Single executable shell mutant evaluated strictly against real behavioral tests."""

    mutant_id: str
    script_name: str
    target_snippet: str
    replacement_snippet: str
    prioritized_tests: tuple[str, ...]
    occurrence: int = 1


TEST_HELP = (
    "test_scripts_idempotency.TestNavigationScriptsRegression"
    ".test_help_sh_idempotency_and_flags"
)
TEST_LOCATE = (
    "test_scripts_idempotency.TestNavigationScriptsRegression"
    ".test_locate_sh_missing_dirs_and_edge_cases"
)
TEST_SNIPPETS = (
    "test_scripts_idempotency.TestNavigationScriptsRegression"
    ".test_snippets_sh_fallback_and_doctree_delegation"
)
TEST_SEARCH_ORACLE = (
    "test_differential_and_metamorphic.TestDifferentialBashVsZshAndReference"
    ".test_differential_locate_and_snippets_against_python_oracle"
)
TEST_FIFO = (
    "test_concurrency_and_signals.TestResetSymlinkAndFaultInjection"
    ".test_fifo_nonblocking_missing_runtime_and_sigpipe"
)
TEST_LOCATE_HYGIENE = (
    "test_ssot_hardening_regression.TestSearchHygieneAndTrackRootRegression"
    ".test_locate_grep_options_no_color_and_track_root"
)
TEST_SNIPPETS_HYGIENE = (
    "test_ssot_hardening_regression.TestSearchHygieneAndTrackRootRegression"
    ".test_snippets_grep_options_export_flags_and_track_root"
)
TEST_GREP_RC2 = (
    "test_ssot_hardening_regression.TestSearchHygieneAndTrackRootRegression"
    ".test_locate_and_snippets_propagate_grep_rc2_and_keep_rc1_zero"
)
TEST_SNIPPETS_MISSING_VALUE = (
    "test_ssot_hardening_regression.TestSearchHygieneAndTrackRootRegression"
    ".test_snippets_rejects_missing_option_values_and_accepts_dash_value"
)

TEST_RESET_REG = (
    "test_scripts_idempotency.TestResetScriptRegression"
    ".test_reset_sh_special_paths_symlinks_and_errors"
)
TEST_RESET_SYMLINK = (
    "test_concurrency_and_signals.TestResetSymlinkAndFaultInjection"
    ".test_reset_blocks_all_symlink_escapes_and_readonly_directory"
)
TEST_RESET_CONFINEMENT = (
    "test_concurrency_and_signals.TestResetConfinementAndFindPipefail"
    ".test_reset_blocks_outside_symlink_absolute_and_dotdot_escapes"
)
TEST_RESET_FIND_PERM = (
    "test_concurrency_and_signals.TestResetConfinementAndFindPipefail"
    ".test_reset_propagates_find_permission_errors_across_shells"
)
TEST_RESET_SKEL_PERM = (
    "test_ssot_hardening_regression.TestResetHardeningAndErrexitRegression"
    ".test_reset_skeleton_dir_permission_modes_report_permission_error"
)
TEST_RESET_PREVAL = (
    "test_ssot_hardening_regression.TestResetHardeningAndErrexitRegression"
    ".test_reset_prevalidates_unreadable_skeleton_file_before_mutating_kata"
)
TEST_RESET_DS_STORE = (
    "test_ssot_hardening_regression.TestResetHardeningAndErrexitRegression"
    ".test_reset_skips_ds_store_in_skeleton_during_prevalidate_and_restore"
)
TEST_RESET_TMPDIR = (
    "test_ssot_hardening_regression.TestResetHardeningAndErrexitRegression"
    ".test_reset_tmpdir_validation_and_relative_paths"
)
TEST_RESET_ERREXIT = (
    "test_ssot_hardening_regression.TestResetHardeningAndErrexitRegression"
    ".test_reset_preserves_posix_errexit_and_cleans_temp_on_faults_across_shells"
)

TEST_RUN_REG = (
    "test_scripts_idempotency.TestRunScriptRegression"
    ".test_run_sh_all_languages_and_zero_temp_leaks"
)
TEST_TEST_REG = (
    "test_scripts_idempotency.TestTestScriptRegression"
    ".test_test_sh_all_languages_and_zero_temp_leaks"
)
TEST_MM01 = (
    "test_differential_and_metamorphic.TestMetamorphicRelations"
    ".test_mm01_zero_pycache_and_mm02_path_equivalence"
)
TEST_MM05 = (
    "test_differential_and_metamorphic.TestMetamorphicRelations"
    ".test_mm05_unicode_nfc_nfd_and_mm06_single_file_and_sql_invariance"
)
TEST_SQL_HYGIENE = (
    "test_ssot_hardening_regression.TestSqlBlockCommentAndJsTsRegression"
    ".test_sql_block_comments_and_grep_options_hygiene"
)
TEST_SQL_PERM = (
    "test_ssot_hardening_regression.TestSqlBlockCommentAndJsTsRegression"
    ".test_test_sh_rejects_unreadable_sql_file_with_permission_error"
)
TEST_ATFILE = (
    "test_ssot_hardening_regression.TestSqlBlockCommentAndJsTsRegression"
    ".test_test_sh_guards_java_atfile_injection"
)
TEST_NATIVE_TMPDIR = (
    "test_ssot_hardening_regression.TestSqlBlockCommentAndJsTsRegression"
    ".test_run_and_test_native_tmpdir_validation_and_relative_paths"
)
TEST_TS_JS = (
    "test_ssot_hardening_regression.TestSqlBlockCommentAndJsTsRegression"
    ".test_run_and_test_dispatch_typescript_and_javascript"
)


def _mutate_executable_code_only(
    test_case: unittest.TestCase,
    original_text: str,
    mutant: RealSuiteMutantSpec,
) -> str:
    mutated_lines: list[str] = []
    match_count = 0
    replaced = False
    for line in original_text.splitlines(keepends=True):
        if not line.lstrip().startswith("#") and mutant.target_snippet in line:
            match_count += 1
            if match_count == mutant.occurrence:
                mutated_lines.append(
                    line.replace(mutant.target_snippet, mutant.replacement_snippet, 1)
                )
                replaced = True
                continue
        mutated_lines.append(line)
    test_case.assertTrue(
        replaced,
        f"{mutant.mutant_id}: occurrence #{mutant.occurrence} of "
        f"{mutant.target_snippet!r} not found in {mutant.script_name}",
    )
    return "".join(mutated_lines)


def _load_real_test_suite(test_names: Sequence[str]) -> unittest.TestSuite:
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    for dotted_name in test_names:
        try:
            suite.addTests(loader.loadTestsFromName(f"tests.{dotted_name}"))
        except (ImportError, AttributeError):
            suite.addTests(loader.loadTestsFromName(dotted_name))
    return suite


def _run_real_test_suite(test_names: Sequence[str]) -> bool:
    suite = _load_real_test_suite(test_names)
    result = unittest.TestResult()
    result.failfast = True
    suite.run(result)
    return result.wasSuccessful() and result.testsRun > 0


def _ordered_domain_tests(
    mutant: RealSuiteMutantSpec, domain_tests: Sequence[str]
) -> list[str]:
    ordered: list[str] = []
    for test_name in (*mutant.prioritized_tests, *domain_tests):
        if test_name not in ordered:
            ordered.append(test_name)
    return ordered


def _evaluate_single_mutant(
    test_case: unittest.TestCase,
    sandbox_scripts: Path,
    mutant: RealSuiteMutantSpec,
    domain_tests: Sequence[str],
) -> bool:
    target_script = sandbox_scripts / mutant.script_name
    original_text = target_script.read_text(encoding="utf-8")
    mutated_text = _mutate_executable_code_only(test_case, original_text, mutant)
    target_script.write_text(mutated_text, encoding="utf-8")
    target_script.chmod(0o755)
    try:
        with override_scripts_dir(sandbox_scripts):
            return _run_real_test_suite(_ordered_domain_tests(mutant, domain_tests))
    finally:
        target_script.write_text(original_text, encoding="utf-8")
        target_script.chmod(0o755)


def _assert_all_mutants_killed_by_real_suite(
    test_case: unittest.TestCase,
    mutants: Sequence[RealSuiteMutantSpec],
    domain_tests: Sequence[str],
) -> None:
    test_case.assertTrue(
        _run_real_test_suite(domain_tests),
        f"unmodified baseline real behavioral suite failed: {domain_tests}",
    )
    killed_count = 0
    survivors: list[str] = []
    with tempfile.TemporaryDirectory() as sandbox_root:
        sandbox_scripts = Path(sandbox_root) / "scripts"
        shutil.copytree(SCRIPTS_DIR, sandbox_scripts)
        for mutant in mutants:
            suite_passed = _evaluate_single_mutant(
                test_case, sandbox_scripts, mutant, domain_tests
            )
            if not suite_passed:
                killed_count += 1
            else:
                survivors.append(f"{mutant.mutant_id}:{mutant.script_name}")

    mutation_score = (killed_count / len(mutants)) * 100.0
    test_case.assertEqual(
        survivors,
        [],
        f"Real-suite mutation score {mutation_score:.1f}% < 100%; survivors={survivors}",
    )


NAVIGATION_DOMAIN_TESTS: tuple[str, ...] = (
    TEST_HELP,
    TEST_LOCATE,
    TEST_SNIPPETS,
    TEST_SEARCH_ORACLE,
    TEST_LOCATE_HYGIENE,
    TEST_SNIPPETS_HYGIENE,
    TEST_GREP_RC2,
    TEST_SNIPPETS_MISSING_VALUE,
    TEST_FIFO,
)

NAVIGATION_MUTANTS: tuple[RealSuiteMutantSpec, ...] = (
    RealSuiteMutantSpec(
        "MT-01", "help.sh", '[ "$#" -eq 0 ]', '[ "$#" -ge 0 ]', (TEST_HELP,)
    ),
    RealSuiteMutantSpec(
        "MT-02", "help.sh", "-h|--help)", "-x|--help)", (TEST_HELP,)
    ),
    RealSuiteMutantSpec(
        "MT-03",
        "locate.sh",
        "grep -rnFI -D skip --color=never --",
        "grep -rnF -D skip --color=never --",
        (TEST_SEARCH_ORACLE,),
    ),
    RealSuiteMutantSpec(
        "MT-04",
        "locate.sh",
        "grep -rnFI -D skip --color=never --",
        "grep -rnI -D skip --color=never --",
        (TEST_SEARCH_ORACLE,),
    ),
    RealSuiteMutantSpec(
        "MT-05",
        "locate.sh",
        "grep -rnFI -D skip --color=never --",
        "grep -rnFI --color=never --",
        (TEST_FIFO,),
    ),
    RealSuiteMutantSpec(
        "MT-06", "locate.sh", '*"$newline_char"*)', '*"__NEVER__"*)', (TEST_LOCATE,)
    ),
    RealSuiteMutantSpec("MT-07", "locate.sh", "--)", "---)", (TEST_LOCATE,)),
    RealSuiteMutantSpec(
        "MT-08", "locate.sh", "    -*)\n", "    --never-match-opt*)\n", (TEST_LOCATE,)
    ),
    RealSuiteMutantSpec(
        "MT-09", "locate.sh", "unset GREP_OPTIONS", "true", (TEST_LOCATE_HYGIENE,)
    ),
    RealSuiteMutantSpec(
        "MT-10", "locate.sh", "--color=never", "--color=always", (TEST_LOCATE_HYGIENE,)
    ),
    RealSuiteMutantSpec(
        "MT-11",
        "locate.sh",
        'local root_dir="${FREERIDE_TRACK_ROOT:-}"',
        'local root_dir=""',
        (TEST_LOCATE_HYGIENE,),
    ),
    RealSuiteMutantSpec(
        "M_L_GREP_RC2",
        "locate.sh",
        'if [ "$grep_exit_code" -gt 1 ]; then',
        "if false; then",
        (TEST_GREP_RC2,),
    ),
    RealSuiteMutantSpec(
        "MT-13",
        "snippets.sh",
        "grep -rnFI -D skip --color=never --",
        "grep -rnF -D skip --color=never --",
        (TEST_SEARCH_ORACLE,),
    ),
    RealSuiteMutantSpec(
        "MT-14",
        "snippets.sh",
        "--list|--status|--export|--export-blog",
        "--list|--never-status|--export|--export-blog",
        (TEST_SNIPPETS,),
    ),
    RealSuiteMutantSpec(
        "MT-15", "snippets.sh", 'exec doctree snippet "$@"', "printf 'NOOP\\n' #", (TEST_SNIPPETS,)
    ),
    RealSuiteMutantSpec(
        "MT-16", "snippets.sh", "-*)", "--never-match-opt*)", (TEST_SNIPPETS,)
    ),
    RealSuiteMutantSpec(
        "MT-17",
        "snippets.sh",
        'exec doctree snippet --path="$normalized_track_root" "$@"',
        'exec doctree snippet "$@"',
        (TEST_SNIPPETS_HYGIENE,),
    ),
    RealSuiteMutantSpec(
        "MT-18",
        "snippets.sh",
        "--export-path|--export-path=*|",
        "--never-export-path|",
        (TEST_SNIPPETS_HYGIENE,),
    ),
    RealSuiteMutantSpec(
        "MT-19", "snippets.sh", "has_explicit_path=1", "has_explicit_path=0", (TEST_SNIPPETS_HYGIENE,)
    ),
    RealSuiteMutantSpec(
        "M_S_GREP_RC2",
        "snippets.sh",
        'if [ "$grep_exit_code" -gt 1 ]; then',
        "if false; then",
        (TEST_GREP_RC2,),
    ),
    RealSuiteMutantSpec(
        "M_S_MISSING_VAL",
        "snippets.sh",
        'if [ "$expect_value" -eq 1 ]; then',
        "if false; then",
        (TEST_SNIPPETS_MISSING_VALUE,),
        occurrence=2,
    ),
)

RESET_DOMAIN_TESTS: tuple[str, ...] = (
    TEST_RESET_REG,
    TEST_RESET_SYMLINK,
    TEST_RESET_CONFINEMENT,
    TEST_RESET_FIND_PERM,
    TEST_RESET_SKEL_PERM,
    TEST_RESET_PREVAL,
    TEST_RESET_DS_STORE,
    TEST_RESET_TMPDIR,
    TEST_RESET_ERREXIT,
)

RESET_MUTANTS: tuple[RealSuiteMutantSpec, ...] = (
    RealSuiteMutantSpec(
        "MT-22", "reset.sh", 'if [ -L "$skeleton_dir" ]; then', "if false; then", (TEST_RESET_SYMLINK,)
    ),
    RealSuiteMutantSpec(
        "MT-23", "reset.sh", 'if [ -L "$source_file" ]; then', "if false; then", (TEST_RESET_SYMLINK,)
    ),
    RealSuiteMutantSpec(
        "MT-24",
        "reset.sh",
        "((source_bits & 8#755) | 8#600)",
        "((source_bits & 8#644) | 8#600)",
        (TEST_RESET_SYMLINK,),
    ),
    RealSuiteMutantSpec(
        "MT-25",
        "reset.sh",
        'chmod -- "$preserved_mode" "$target_temp_file"',
        'chmod -- 600 "$target_temp_file"',
        (TEST_RESET_REG,),
    ),
    RealSuiteMutantSpec(
        "MT-26",
        "reset.sh",
        'atomic_replace_file "$temp_file" "$destination_file"',
        'mv -f -- "$temp_file" "$destination_file"',
        (TEST_RESET_SYMLINK,),
    ),
    RealSuiteMutantSpec(
        "MT-27",
        "reset.sh",
        '"$root_canonical"|"$root_canonical"/*) return 0 ;;',
        "*) return 0 ;;",
        (TEST_RESET_CONFINEMENT,),
    ),
    RealSuiteMutantSpec(
        "MT-28",
        "reset.sh",
        '"$root_canonical"|"$root_canonical"/*) return 0 ;;',
        '"$root_canonical"*) return 0 ;;',
        (TEST_RESET_CONFINEMENT,),
    ),
    RealSuiteMutantSpec(
        "MT-29", "reset.sh", 'if [ -L "$current_probe" ]; then', "if false; then", (TEST_RESET_SYMLINK,)
    ),
    RealSuiteMutantSpec(
        "M_R_SKEL_PERM",
        "reset.sh",
        'if [ ! -r "$skeleton_dir" ] || [ ! -x "$skeleton_dir" ]; then',
        "if false; then",
        (TEST_RESET_SKEL_PERM,),
    ),
    RealSuiteMutantSpec(
        "M_R_PREVAL_SRC",
        "reset.sh",
        'if [ ! -r "$source_file" ]; then',
        "if false; then",
        (TEST_RESET_PREVAL,),
    ),
    RealSuiteMutantSpec(
        "M_R_DS_STORE_PREVAL",
        "reset.sh",
        '[ "$base_name" = ".DS_Store" ] && continue',
        ":",
        (TEST_RESET_DS_STORE,),
        occurrence=1,
    ),
    RealSuiteMutantSpec(
        "M_R_DS_STORE_COPY",
        "reset.sh",
        '[ "$base_name" = ".DS_Store" ] && continue',
        ":",
        (TEST_RESET_DS_STORE,),
        occurrence=2,
    ),
    RealSuiteMutantSpec(
        "M_R_TMPDIR",
        "reset.sh",
        'if [ ! -d "$candidate_root" ]; then',
        "if false; then",
        (TEST_RESET_TMPDIR,),
    ),
    RealSuiteMutantSpec(
        "MT-34",
        "reset.sh",
        'find "$root_target_path" \\( -iname \'*.bak\' -prune \\) -o'
        ' -name ".skeleton" \\( -type d -o -type l \\) -print0'
        ' > "$find_raw_file" || recursive_find_exit_code=$?',
        'find "$root_target_path" \\( -iname \'*.bak\' -prune \\) -o'
        ' -name ".skeleton" \\( -type d -o -type l \\) -print0'
        ' > "$find_raw_file" 2>/dev/null || recursive_find_exit_code=0',
        (TEST_RESET_FIND_PERM,),
    ),
    RealSuiteMutantSpec(
        "MT-35_ZSH_TRAPS",
        "reset.sh",
        'if ! LC_ALL=C sort -z < "$find_raw_file" > "$recursive_list_file"; then',
        'LC_ALL=C sort -z < "$find_raw_file" > "$recursive_list_file" || true; if false; then',
        (TEST_RESET_ERREXIT,),
    ),
    RealSuiteMutantSpec(
        "MT-36_ERREXIT",
        "reset.sh",
        'if ! atomic_replace_file "$temp_file" "$destination_file"; then',
        'atomic_replace_file "$temp_file" "$destination_file" || true; if false; then',
        (TEST_RESET_ERREXIT,),
    ),
)

RUNNER_DOMAIN_TESTS: tuple[str, ...] = (
    TEST_MM01,
    TEST_MM05,
    TEST_SQL_HYGIENE,
    TEST_SQL_PERM,
    TEST_ATFILE,
    TEST_TS_JS,
    TEST_NATIVE_TMPDIR,
    TEST_RUN_REG,
    TEST_TEST_REG,
)

RUNNER_MUTANTS: tuple[RealSuiteMutantSpec, ...] = (
    RealSuiteMutantSpec(
        "MT-37", "run.sh", "exec python3 -B --", "exec python3 --", (TEST_MM01,)
    ),
    RealSuiteMutantSpec(
        "M_U_ATFILE", "run.sh", "-*|@*)", "-*)", (TEST_ATFILE,)
    ),
    RealSuiteMutantSpec(
        "MT-39", "run.sh", "trap 'cleanup_temp_dir' EXIT", "trap ':' EXIT", (TEST_RUN_REG,)
    ),
    RealSuiteMutantSpec(
        "M_U_TMPDIR",
        "run.sh",
        'if [ ! -d "$candidate_root" ]; then',
        "if false; then",
        (TEST_NATIVE_TMPDIR,),
    ),
    RealSuiteMutantSpec("MT-41", "run.sh", "*.c)", "*.never_c)", (TEST_RUN_REG,)),
    RealSuiteMutantSpec(
        "MT-42", "run.sh", "*.ts|*.mts|*.cts)", "*.never_ts)", (TEST_TS_JS,)
    ),
    RealSuiteMutantSpec(
        "MT-43", "run.sh", "*.js|*.mjs|*.cjs)", "*.never_js)", (TEST_TS_JS,)
    ),
    RealSuiteMutantSpec(
        "MT-44", "test.sh", 'if (pair == "--") break', 'if (pair == "@@") break', (TEST_SQL_HYGIENE,)
    ),
    RealSuiteMutantSpec(
        "MT-45",
        "test.sh",
        'if (pair == "/*") { block_depth = 1;',
        'if (pair == "@@") { block_depth = 1;',
        (TEST_SQL_HYGIENE,),
    ),
    RealSuiteMutantSpec(
        "M_T_SQL_QUOTE",
        "test.sh",
        "in_single_quote = 1",
        "in_single_quote = 0",
        (TEST_SQL_HYGIENE,),
    ),
    RealSuiteMutantSpec(
        "M_T_SQL_PERM",
        "test.sh",
        'if [ ! -r "$source_file" ]; then',
        "if false; then",
        (TEST_SQL_PERM,),
    ),
    RealSuiteMutantSpec(
        "MT-48", "test.sh", "unset GREP_OPTIONS", "true", (TEST_SQL_HYGIENE,)
    ),
    RealSuiteMutantSpec(
        "MT-49",
        "test.sh",
        "'(^|[^[:alnum:]_])(SELECT|WITH|CREATE|INSERT|UPDATE|DELETE|ALTER|DROP|EXPLAIN|PRAGMA|VALUES)([^[:alnum:]_]|$)'",
        "'(SELECT|WITH|CREATE|INSERT|UPDATE|DELETE|ALTER|DROP|EXPLAIN|PRAGMA|VALUES)'",
        (TEST_SQL_HYGIENE,),
    ),
    RealSuiteMutantSpec(
        "MT-50", "test.sh", "exec python3 -B --", "exec python3 --", (TEST_MM01,)
    ),
    RealSuiteMutantSpec(
        "MT-51", "test.sh", 'elif [ -f "$target_path" ]; then', "elif false; then", (TEST_MM05,)
    ),
    RealSuiteMutantSpec("MT-52", "test.sh", "*.sh)", "*.never_sh)", (TEST_TEST_REG,)),
    RealSuiteMutantSpec("MT-53", "test.sh", "-*|@*)", "-*)", (TEST_ATFILE,)),
    RealSuiteMutantSpec(
        "MT-54", "test.sh", "*.ts|*.mts|*.cts)", "*.never_ts)", (TEST_TS_JS,)
    ),
    RealSuiteMutantSpec(
        "MT-55", "test.sh", "*.js|*.mjs|*.cjs)", "*.never_js)", (TEST_TS_JS,)
    ),
    RealSuiteMutantSpec(
        "MT-56",
        "test.sh",
        'if [ ! -d "$candidate_root" ]; then',
        "if false; then",
        (TEST_NATIVE_TMPDIR,),
    ),
)


class TestNavigationShellMutations(unittest.TestCase):
    """Verify 100% real-suite mutation kill score across help.sh, locate.sh, and snippets.sh."""

    def test_navigation_shell_mutation_score_one_hundred_percent(self) -> None:
        """Kill all 21 navigation script mutants using the real behavioral test suite."""
        _assert_all_mutants_killed_by_real_suite(
            self, NAVIGATION_MUTANTS, NAVIGATION_DOMAIN_TESTS
        )


class TestResetShellMutations(unittest.TestCase):
    """Verify 100% real-suite mutation kill score across reset.sh security and errexit invariants."""

    def test_reset_shell_mutation_score_one_hundred_percent(self) -> None:
        """Kill all 16 reset.sh security, permission, TMPDIR, and errexit mutants."""
        _assert_all_mutants_killed_by_real_suite(
            self, RESET_MUTANTS, RESET_DOMAIN_TESTS
        )


class TestRunnerShellMutations(unittest.TestCase):
    """Verify 100% real-suite mutation kill score across run.sh and test.sh execution invariants."""

    def test_runner_shell_mutation_score_one_hundred_percent(self) -> None:
        """Kill all 20 runner and grader script mutants using the real behavioral test suite."""
        _assert_all_mutants_killed_by_real_suite(
            self, RUNNER_MUTANTS, RUNNER_DOMAIN_TESTS
        )


if __name__ == "__main__":
    sys.exit(unittest.main())
