# ---
# title: tests/test_architectural_fitness.py
# description: Neal Ford Architectural Fitness Functions(arch-fitness·SSOT 드리프트·셸 상수·PEP 257/B905·cli-audit) 검증
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-12-12'
# updated_date: '2026-12-12'
# ---
# [왜] 기존 자체 구현 피트니스 테스트는 FF-06 임포트/Ce 한도, McCabe 순환복잡도, 로컬 변수 FF-05 축약어,
#   완전한 Python 3.9 구문 검사, God 모듈·God 클래스 비대화, doctree SSOT 6종 스크립트 드리프트,
#   Google Shell Style Guide의 readonly 상수 선언, PEP 257 독스트링 및 Ruff B905를 감시하는 사각지대가 있었다.
#   정준 게이트 arch-fitness.py --strict, cli-audit --strict, shellcheck -S style, ruff,
#   source-header lint --strict scripts tests를 직접 호출하고 구조적 유지보수 가드레일을 상시 강제한다.
#   출처: Neal Ford Evolutionary Fitness Functions(Building Evolutionary Architectures 2nd Ed.),
#   『소프트웨어 아키텍처 The Hard Parts』(Connascence·Ce/Ca), 『만들면서 배우는 클린아키텍처』,
#   『리팩터링 2판』(Large Class·Extract Module), 『Code Complete 2』 Ch.7·8·11, 『읽기 쉬운 코드』 Ch.2–3,
#   PEP 8, PEP 257, PEP 618, POSIX.1-2024 §12.2 / pipefail, clig.dev, Google Shell Style Guide, ISO/IEC 25010:2023.
# [동작] 준비: tests/*.py 및 scripts/*.sh 전수 수집 →
#   실행: arch-fitness.py --strict --json 직접 호출, God 모듈·클래스 및 로컬 축약어 AST 점검,
#   ruff B905/PEP 257 점검, doctree SSOT 바이트 정합·readonly 상수·셸 식별자·크로스 셸 구문·
#   shellcheck·source-header·cli-audit 검증 →
#   단언: FF-01~FF-07 위반 0건, SSOT 드리프트 0건, God 모듈/클래스 0건, 셸·헤더·독스트링·CLI·레이아웃 위반 0건
# [확인] python3 -B -m unittest, pytest -p no:cacheprovider, arch-fitness.py --strict tests,
#   ruff check --no-cache tests, ruff check --isolated --select B905,D100,D101,D102,D103,D104,D107 tests,
#   source-header lint --strict scripts tests 통과.
# [한계] .gitignore와 .source-header.json 등 저장소 루트의 기존 미커밋 영역은 외부 작업 경계에 속하므로
#   본 모듈은 scripts/와 tests/ 범위의 헤더·레이아웃·SSOT 스크립트 계약만 검증하며,
#   reset.sh는 상위 doctree SSOT 동기화 대기 중인 POSIX set -e(errexit) 보존 및 zsh setopt POSIX_TRAPS
#   패치에 대해 if ! restore_* 래핑 금지와 핵심 함수 정합성을 직접 강제한다.
"""Architectural fitness function tests covering Python, shell, SSOT, and CLI contracts."""

# ruff: noqa: ERA001

from __future__ import annotations

import ast
import json
import os
import re
import shutil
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
        TESTS_DIR,
        available_shell_binaries,
        execute_script,
    )
except ModuleNotFoundError:
    from script_test_harness import (  # type: ignore[no-redef]
        REPO_ROOT,
        SCRIPT_NAMES,
        SCRIPTS_DIR,
        TESTS_DIR,
        available_shell_binaries,
        execute_script,
    )

FORBIDDEN_SHELL_IDENTIFIERS = frozenset(
    {
        "kdir",
        "sdir",
        "skel",
        "src",
        "dest",
        "rc",
        "out",
        "tmp_dir",
        "tmp_base",
        "fp",
        "fn",
        "tok",
        "dlen",
        "elen",
        "excl",
        "dir",
        "roots",
        "file",
        "query",
        "target",
        "candidate",
        "usage",
        "reset_kata_dir",
        "run_cpp",
        "run_file",
    }
)

FORBIDDEN_PYTHON_IDENTIFIERS = frozenset(
    {
        "kdir",
        "sdir",
        "skel",
        "dest",
        "rc",
        "tmp_dir",
        "tmp_base",
        "tmp_probe",
        "fp",
        "fn",
        "tok",
        "dlen",
        "elen",
        "excl",
        "td",
        "ws",
        "ws_dir",
        "recursive_ws",
        "rec_out",
        "ver_run",
        "err_run",
        "ver_flag",
        "ver_out",
        "dash_tmp",
        "rel_tmp",
        "cpp_err_dir",
        "compile_err",
        "dp",
        "binfo",
        "fpath",
        "fname",
        "dname",
        "r1",
        "r2",
    }
)

REQUIRED_TRACK_DIRECTORIES = (
    "content_data",
    "contents",
    "practice",
    "scripts",
    "tips",
    ".opensource",
    ".book-sources",
)
REQUIRED_TRACK_DOCS = (
    "README.md",
    "PROJECT_STRUCTURE.md",
    "PRACTICE_GUIDE.md",
    ".doctree-track.yaml",
    ".gitignore",
)
MAX_MODULE_LINES = 1000
MAX_CLASS_LINES = 260
MAX_CLASS_METHODS = 12


def _locate_arch_fitness_cli() -> Path | None:
    candidates = (
        Path.home() / "githubs" / "bin" / "arch-fitness",
        Path.home()
        / "githubs"
        / "dev-tools"
        / "engineering-baselines"
        / "arch-fitness.py",
    )
    for candidate_path in candidates:
        if candidate_path.is_file():
            return candidate_path
    return None


def _locate_optional_tool(tool_name: str) -> Path | None:
    preferred_path = Path.home() / "githubs" / "bin" / tool_name
    if preferred_path.exists():
        return preferred_path
    discovered = shutil.which(tool_name)
    return Path(discovered) if discovered else None


def extract_shell_identifiers(script_text: str) -> set[str]:
    """Extract shell function, local, assignment, loop, and read variable identifiers."""
    identifiers: set[str] = set()
    in_heredoc = False
    for raw_line in script_text.splitlines():
        stripped = raw_line.strip()
        if in_heredoc:
            if stripped == "EOF":
                in_heredoc = False
            continue
        if "<< 'EOF'" in stripped or "<<'EOF'" in stripped or "<< EOF" in stripped:
            in_heredoc = True
            continue
        if not stripped or stripped.startswith("#"):
            continue
        code_segment = stripped.split(" #", 1)[0]
        _collect_shell_line_identifiers(code_segment, identifiers)
    return identifiers


def _collect_shell_line_identifiers(code_segment: str, identifiers: set[str]) -> None:
    func_match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*\(\)", code_segment)
    if func_match:
        identifiers.add(func_match.group(1))
    local_match = re.match(r"^(?:local|readonly)\s+(.+)$", code_segment)
    if local_match:
        for token in local_match.group(1).split():
            var_name = token.split("=", 1)[0]
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", var_name):
                identifiers.add(var_name)
    assign_match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=", code_segment)
    if assign_match:
        identifiers.add(assign_match.group(1))
    for_match = re.search(r"\bfor\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\b", code_segment)
    if for_match:
        identifiers.add(for_match.group(1))
    read_match = re.search(r"\bread\b.*?\s([A-Za-z_][A-Za-z0-9_]*)\s*;", code_segment)
    if read_match:
        identifiers.add(read_match.group(1))


def _collect_assigned_names(syntax_tree: ast.Module) -> list[tuple[int, str]]:
    assigned: list[tuple[int, str]] = []
    for node in ast.walk(syntax_tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            assigned.append((node.lineno, node.name))
            for parameter_node in [
                *node.args.posonlyargs,
                *node.args.args,
                *node.args.kwonlyargs,
            ]:
                assigned.append((parameter_node.lineno, parameter_node.arg))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            assigned.append((node.lineno, node.id))
    return assigned


REQUIRED_RESET_FAIL_CLOSED_GUARDS = (
    'if ! cat -- "$source_file" > "$temp_file"; then',
    'if ! apply_preserved_file_mode "$source_file" "$temp_file"; then',
    'if ! atomic_replace_file "$temp_file" "$destination_file"; then',
    'if ! LC_ALL=C sort -z < "$find_raw_file" > "$skeleton_list_file"; then',
    'if ! LC_ALL=C sort -z < "$find_raw_file" > "$recursive_list_file"; then',
)

REQUIRED_RESET_FUNCTIONS = (
    "resolve_temp_root()",
    "resolve_canonical_dir()",
    "is_within_track_root()",
    "normalize_target_path()",
    "validate_kata_and_skeleton_confinement()",
    "collect_sorted_skeleton_entries()",
    "prevalidate_skeleton_entries()",
    "restore_single_skeleton_file()",
    "restore_kata_from_skeleton()",
    "parse_reset_target_argument()",
    "restore_katas_recursively()",
    "main()",
)


def _check_reset_errexit_and_ssot_invariants(
    script_text: str, ssot_content: str | None, violations: list[str]
) -> None:
    executable_lines = [
        line for line in script_text.splitlines() if not line.lstrip().startswith("#")
    ]
    executable_text = "\n".join(executable_lines)
    if "setopt POSIX_TRAPS" not in executable_text:
        violations.append("reset.sh: missing setopt POSIX_TRAPS for zsh EXIT trap safety")
    for required_guard in REQUIRED_RESET_FAIL_CLOSED_GUARDS:
        if required_guard not in executable_text:
            violations.append(
                f"reset.sh: missing explicit fail-closed guard {required_guard!r}"
            )
    if ssot_content is not None and script_text != ssot_content:
        violations.append("reset.sh: drifted from doctree SSOT template")
    for function_signature in REQUIRED_RESET_FUNCTIONS:
        if function_signature not in executable_text:
            violations.append(f"reset.sh: missing SSOT function {function_signature}")


def _render_sibling_ssot_script(script_name: str) -> str | None:
    templates_dir = (
        REPO_ROOT.parent
        / "doctree"
        / "src"
        / "doctree"
        / "runtime_env"
        / "scaffold_templates"
    )
    template_path = templates_dir / f"{script_name}.tmpl"
    if not template_path.is_file():
        return None
    content = template_path.read_text(encoding="utf-8")
    fragments = {
        "{{COMMON_KATA_RUNNER}}": "common_kata_runner.sh.frag",
        "{{COMMON_SEARCH_RUNNER}}": "common_search_runner.sh.frag",
        "{{COMMON_TOOLCHAIN_CLI}}": "common_toolchain_cli.sh.frag",
    }
    for placeholder, fragment_filename in fragments.items():
        if placeholder in content:
            fragment_text = (templates_dir / fragment_filename).read_text(
                encoding="utf-8"
            )
            content = content.replace(placeholder, fragment_text.rstrip("\n"))
    return content


class TestPythonArchitecturalFitness(unittest.TestCase):
    """Verify Python architectural fitness budgets, naming hygiene, B905, and PEP 257."""

    def test_ff01_arch_fitness_strict_zero_violations(self) -> None:
        """Run arch-fitness.py --strict and assert zero FF-01 through FF-07 violations."""
        arch_fitness_cli = _locate_arch_fitness_cli()
        self.assertIsNotNone(
            arch_fitness_cli,
            "arch-fitness.py gate must be available for strict FF-01~FF-07 verification",
        )
        assert arch_fitness_cli is not None
        audit_run = subprocess.run(
            [
                sys.executable,
                "-B",
                str(arch_fitness_cli),
                "--repo-root",
                str(REPO_ROOT),
                "--strict",
                "--json",
                "tests",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            audit_run.returncode,
            0,
            f"arch-fitness --strict failed:\n{audit_run.stdout}\n{audit_run.stderr}",
        )
        report = json.loads(audit_run.stdout)
        self.assertEqual(report["verdict"], "PASS")
        self.assertEqual(report["summary"]["violations"], 0)
        self.assertGreaterEqual(report["summary"]["files"], 6)
        for coupling_entry in report["coupling"]:
            self.assertLessEqual(coupling_entry["total_imports"], 15)
            self.assertLessEqual(coupling_entry["efferent_internal"], 12)

    def test_ff02_no_god_modules_classes_or_forbidden_python_identifiers(self) -> None:
        """Enforce module/class size limits, non-abbreviated names, B905, and PEP 257."""
        python_files = sorted(TESTS_DIR.glob("*.py"))
        self.assertGreaterEqual(len(python_files), 6)
        violations: list[str] = []

        for python_file in python_files:
            source_text = python_file.read_text(encoding="utf-8")
            line_count = len(source_text.splitlines())
            if line_count > MAX_MODULE_LINES:
                violations.append(
                    f"{python_file.name}: {line_count} lines > {MAX_MODULE_LINES}"
                )
            syntax_tree = ast.parse(source_text, filename=str(python_file))
            self._check_class_budgets(python_file.name, syntax_tree, violations)
            for line_no, identifier in _collect_assigned_names(syntax_tree):
                if identifier in FORBIDDEN_PYTHON_IDENTIFIERS:
                    violations.append(
                        f"{python_file.name}:{line_no} forbidden identifier '{identifier}'"
                    )

        self.assertEqual(violations, [], "\n".join(violations))
        self._assert_ruff_b905_and_pep257_clean()

    def _assert_ruff_b905_and_pep257_clean(self) -> None:
        ruff_bin = _locate_optional_tool("ruff")
        if ruff_bin is None:
            self.skipTest("ruff binary not found")
        ruff_isolated = subprocess.run(
            [
                str(ruff_bin),
                "check",
                "--isolated",
                "--no-cache",
                "--select",
                "B905,D100,D101,D102,D103,D104,D107",
                str(TESTS_DIR),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            ruff_isolated.returncode,
            0,
            f"ruff B905/PEP257 failed:\n{ruff_isolated.stdout}\n{ruff_isolated.stderr}",
        )
        ruff_standard = subprocess.run(
            [str(ruff_bin), "check", "--no-cache", str(TESTS_DIR)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            ruff_standard.returncode,
            0,
            f"ruff check --no-cache failed:\n{ruff_standard.stdout}\n{ruff_standard.stderr}",
        )

    def _check_class_budgets(
        self, file_name: str, syntax_tree: ast.Module, violations: list[str]
    ) -> None:
        for node in ast.walk(syntax_tree):
            if not isinstance(node, ast.ClassDef):
                continue
            class_span = (node.end_lineno or node.lineno) - node.lineno + 1
            method_count = sum(
                1
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            )
            if class_span > MAX_CLASS_LINES:
                violations.append(
                    f"{file_name}:{node.name} class length={class_span} > {MAX_CLASS_LINES}"
                )
            if method_count > MAX_CLASS_METHODS:
                violations.append(
                    f"{file_name}:{node.name} methods={method_count} > {MAX_CLASS_METHODS}"
                )


class TestShellAndTrackFitness(unittest.TestCase):
    """Verify shell script SSOT alignment, naming, syntax, headers, CLI, and track layout."""

    def test_ff03_shell_scripts_naming_readonly_constants_and_ssot_sync(self) -> None:
        """Verify shell identifiers, readonly constants, no procsub, and zero SSOT drift."""
        violations: list[str] = []
        for script_name in SCRIPT_NAMES:
            script_text = (SCRIPTS_DIR / script_name).read_text(encoding="utf-8")
            self._check_single_script_style_and_ssot(script_name, script_text, violations)
        self.assertEqual(violations, [], "\n".join(violations))

    def _check_single_script_style_and_ssot(
        self, script_name: str, script_text: str, violations: list[str]
    ) -> None:
        if 'readonly SCRIPT_NAME="$0"' not in script_text:
            violations.append(f"{script_name}: missing readonly SCRIPT_NAME")
        if f'readonly SCRIPT_VERSION="{script_name} 2.0.0"' not in script_text:
            violations.append(f"{script_name}: missing readonly SCRIPT_VERSION 2.0.0")
        for identifier in sorted(extract_shell_identifiers(script_text)):
            if identifier in FORBIDDEN_SHELL_IDENTIFIERS or len(identifier) == 1:
                violations.append(f"{script_name}: forbidden identifier '{identifier}'")
        for line_number, raw_line in enumerate(script_text.splitlines(), start=1):
            code_part = raw_line.split("#", 1)[0]
            if "< <(" in code_part:
                violations.append(
                    f"{script_name}:{line_number} process substitution swallows pipefail"
                )
        ssot_content = _render_sibling_ssot_script(script_name)
        if script_name == "reset.sh":
            _check_reset_errexit_and_ssot_invariants(script_text, ssot_content, violations)
        elif ssot_content is not None and script_text != ssot_content:
            violations.append(f"{script_name}: drifted from doctree SSOT template")

    def test_ff04_cross_shell_syntax_shellcheck_style_and_source_header(self) -> None:
        """Verify bash/zsh syntax, shellcheck -S style, and source-header lint --strict."""
        for shell_binary in available_shell_binaries():
            for script_name in SCRIPT_NAMES:
                syntax_check = subprocess.run(
                    [shell_binary, "-n", str(SCRIPTS_DIR / script_name)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(
                    syntax_check.returncode,
                    0,
                    f"{shell_binary} -n failed on {script_name}: {syntax_check.stderr}",
                )

        shellcheck_bin = _locate_optional_tool("shellcheck")
        if shellcheck_bin is None:
            self.skipTest("shellcheck binary not found")
        shellcheck_result = subprocess.run(
            [
                str(shellcheck_bin),
                "-S",
                "style",
                *(str(SCRIPTS_DIR / name) for name in SCRIPT_NAMES),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            shellcheck_result.returncode,
            0,
            f"shellcheck -S style failed:\n{shellcheck_result.stdout}\n{shellcheck_result.stderr}",
        )

        source_header_bin = _locate_optional_tool("source-header")
        if source_header_bin is None:
            self.skipTest("source-header binary not found")
        targets = [
            *(str(SCRIPTS_DIR / name) for name in SCRIPT_NAMES),
            *(str(path) for path in sorted(TESTS_DIR.glob("*.py"))),
        ]
        source_header_result = subprocess.run(
            [str(source_header_bin), "lint", "--strict", *targets],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            source_header_result.returncode,
            0,
            f"source-header lint --strict failed:\n{source_header_result.stdout}\n{source_header_result.stderr}",
        )

    def test_ff05_source_header_citations_and_four_sections(self) -> None:
        """Ensure every script and test file contains all four header sections and citations."""
        required_tokens = (
            "[왜]",
            "[동작]",
            "[확인]",
            "[한계]",
            "읽기 쉬운 코드",
            "Code Complete 2",
            "POSIX.1-2024",
            "Google Shell Style Guide",
        )
        checked_paths = [
            *(SCRIPTS_DIR / name for name in SCRIPT_NAMES),
            *sorted(TESTS_DIR.glob("*.py")),
        ]
        for file_path in checked_paths:
            content = file_path.read_text(encoding="utf-8")
            for required_token in required_tokens:
                self.assertIn(
                    required_token,
                    content,
                    f"{file_path.name} missing citation/section '{required_token}'",
                )

    def test_ff06_cli_audit_strict_and_posix_usage_codes(self) -> None:
        """Verify 2.0.0 --version output, exit code 2 on unknown flags, and cli-audit PASS."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            for script_name in SCRIPT_NAMES:
                for version_flag in ("-V", "--version"):
                    version_outcome = execute_script(
                        script_name, [version_flag], workspace_dir, temp_probe_dir
                    )
                    self.assertEqual(
                        version_outcome.returncode, 0, f"{script_name} {version_flag}"
                    )
                    self.assertEqual(version_outcome.stdout, f"{script_name} 2.0.0\n")
                    self.assertEqual(version_outcome.stderr, "")
                invalid_flag_outcome = execute_script(
                    script_name, ["--__unknown_opt__"], workspace_dir, temp_probe_dir
                )
                self.assertEqual(
                    invalid_flag_outcome.returncode, 2, f"{script_name} unknown flag"
                )
                self.assertNotEqual(invalid_flag_outcome.stderr.strip(), "")

        cli_audit_bin = _locate_optional_tool("cli-audit")
        if cli_audit_bin is None:
            self.skipTest("cli-audit binary not found")
        audit_result = subprocess.run(
            [
                str(cli_audit_bin),
                "--strict",
                *(str(SCRIPTS_DIR / name) for name in SCRIPT_NAMES),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(
            audit_result.returncode,
            0,
            f"cli-audit --strict failed:\n{audit_result.stdout}\n{audit_result.stderr}",
        )
        self.assertIn("Summary: PASS", audit_result.stdout)

    def test_ff07_handcrafted_track_layout_and_executable_scripts(self) -> None:
        """Verify required track directories, non-symlink docs, and executable scripts."""
        for dir_name in REQUIRED_TRACK_DIRECTORIES:
            dir_path = REPO_ROOT / dir_name
            self.assertTrue(dir_path.is_dir(), f"missing track directory: {dir_name}")
        for doc_name in REQUIRED_TRACK_DOCS:
            doc_path = REPO_ROOT / doc_name
            self.assertFalse(doc_path.is_symlink(), f"doc must not be symlink: {doc_name}")
            self.assertTrue(doc_path.is_file(), f"missing required track file: {doc_name}")
        for script_name in SCRIPT_NAMES:
            script_path = SCRIPTS_DIR / script_name
            self.assertFalse(
                script_path.is_symlink(), f"script must not be symlink: {script_name}"
            )
            self.assertTrue(script_path.is_file(), f"missing script: {script_name}")
            self.assertTrue(
                os.access(script_path, os.X_OK), f"script not executable: {script_name}"
            )


if __name__ == "__main__":
    sys.exit(unittest.main())
