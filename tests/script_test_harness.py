# ---
# title: tests/script_test_harness.py
# description: scripts/*.sh 6종 테스트가 공유하는 격리 실행기·스냅샷·파라미터 객체(dataclass) 하니스
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-12-12'
# updated_date: '2026-12-12'
# ---
# [왜] 기존 테스트 파일 두 곳에 환경 구성·subprocess 실행·스냅샷 수집·스텁 생성 로직이 중복되어 있었고,
#   6~7개 위치 인자 나열(Connascence of Position)과 23개 과다 임포트(FF-06 MUST 위반)를 유발했다.
#   공유 실행 하니스와 타입 지정 dataclass 파라미터 객체를 단일 모듈로 추출해 DRY와 낮은 결합도를 확보하고,
#   GREP_OPTIONS·FREERIDE_TRACK_ROOT·NO_COLOR 격리 주입 인터페이스를 통합 제공한다.
#   출처: 『리팩터링 2판』 Ch.6(모듈 추출·매개변수 객체 만들기), 『소프트웨어 아키텍처 The Hard Parts』(Connascence),
#   『만들면서 배우는 클린아키텍처』, 『읽기 쉬운 코드』 Ch.2–3, 『Code Complete 2』 Ch.7·11,
#   『실용주의 프로그래머』 Ch.2(DRY), POSIX.1-2024, no-color.org, Google Shell Style Guide, ISO/IEC 25010:2023.
# [동작] 입력: 스크립트명·인자·작업 디렉토리·temp_probe_dir·RunOptions →
#   처리: 격리 PATH/TMPDIR/LC_ALL/NO_COLOR/GREP_OPTIONS/FREERIDE_TRACK_ROOT 환경 구성 및
#   실제 스위트 변이 테스트용 override_scripts_dir 샌드박스 바인딩 후 subprocess 실행,
#   스텁 바이너리 생성, 디렉토리 트리 스냅샷 수집 →
#   출력: ScriptOutcome 불변 값 객체 및 결정적 파일 트리 스냅샷 딕셔너리
# [확인] arch-fitness.py --strict tests(FF-01~FF-07 0건), unittest/pytest 전수,
#   ruff check, source-header lint --strict scripts tests 통과.
# [한계] 외부 도구 의존 없이 Python 3.9+ 표준 라이브러리만 사용하며 셸 탐색은 macOS 표준 bash/zsh 경로를 기준으로 한다.
"""Shared isolated execution harness, dataclasses, and snapshot helpers for script tests."""

# ruff: noqa: ERA001

from __future__ import annotations

import contextlib
import os
import signal
import stat
import subprocess
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
TESTS_DIR = REPO_ROOT / "tests"
_SCRIPTS_DIR_STACK: list[Path] = []
SCRIPT_NAMES = (
    "help.sh",
    "locate.sh",
    "reset.sh",
    "run.sh",
    "snippets.sh",
    "test.sh",
)


def resolve_scripts_dir(explicit_dir: Path | None = None) -> Path:
    """Return the active scripts directory, honoring any active mutation sandbox override."""
    if explicit_dir is not None:
        return explicit_dir
    if _SCRIPTS_DIR_STACK:
        return _SCRIPTS_DIR_STACK[-1]
    return SCRIPTS_DIR


@contextlib.contextmanager
def override_scripts_dir(scripts_dir: Path) -> Iterator[None]:
    """Temporarily redirect harness script invocations to an isolated sandbox directory."""
    _SCRIPTS_DIR_STACK.append(scripts_dir)
    try:
        yield
    finally:
        _SCRIPTS_DIR_STACK.pop()


@dataclass(frozen=True)
class ScriptOutcome:
    """Immutable subprocess result for a single shell script invocation."""

    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class RunOptions:
    """Typed execution options replacing long positional parameter lists."""

    shell_binary: str | None = None
    scripts_dir: Path | None = None
    extra_bin: Path | None = None
    locale_value: str = "C"
    tmpdir_override: str | None = None
    no_color: str | None = None
    grep_options: str | None = None
    track_root: str | None = None
    minimal_path_without: str | None = None
    timeout_seconds: float = 15.0


@dataclass(frozen=True)
class KataCorruptionSpec:
    """Typed corruption scenario for reset.sh property-based tests (Connascence of Name)."""

    kata_dir: Path
    skeleton_payloads: dict[str, bytes]
    mutation_kind: str
    corrupt_bytes: bytes
    sentinel_path: Path
    victim_dir: Path


@dataclass(frozen=True)
class SignalProbeSpec:
    """Typed signal-handling scenario replacing 7 positional arguments."""

    shell_binary: str
    script_name: str
    kata_dir: Path
    workspace_dir: Path
    temp_probe_dir: Path
    sent_signal: signal.Signals
    expected_exit_code: int


def build_isolated_env(
    temp_probe_dir: Path,
    options: RunOptions | None = None,
) -> dict[str, str]:
    """Construct a deterministic environment with isolated PATH, TMPDIR, and env guards."""
    resolved = options if options is not None else RunOptions()
    environment = os.environ.copy()
    base_path = "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin"
    if resolved.minimal_path_without is not None:
        environment["PATH"] = resolved.minimal_path_without
    elif resolved.extra_bin is not None:
        environment["PATH"] = f"{resolved.extra_bin}:{base_path}"
    else:
        environment["PATH"] = base_path
    environment["TMPDIR"] = (
        resolved.tmpdir_override
        if resolved.tmpdir_override is not None
        else str(temp_probe_dir)
    )
    environment["LC_ALL"] = resolved.locale_value
    environment.pop("PYTHONDONTWRITEBYTECODE", None)
    _apply_optional_env(environment, "NO_COLOR", resolved.no_color)
    _apply_optional_env(environment, "GREP_OPTIONS", resolved.grep_options)
    _apply_optional_env(environment, "FREERIDE_TRACK_ROOT", resolved.track_root)
    return environment


def _apply_optional_env(
    environment: dict[str, str], variable_name: str, value: str | None
) -> None:
    if value is None:
        environment.pop(variable_name, None)
    else:
        environment[variable_name] = value


def execute_script(
    script_name: str,
    arguments: Sequence[str],
    working_dir: Path,
    temp_probe_dir: Path,
    options: RunOptions | None = None,
) -> ScriptOutcome:
    """Invoke a track shell script in an isolated subprocess and return its outcome."""
    resolved = options if options is not None else RunOptions()
    script_path = str(resolve_scripts_dir(resolved.scripts_dir) / script_name)
    command = (
        [resolved.shell_binary, script_path, *arguments]
        if resolved.shell_binary
        else [script_path, *arguments]
    )
    completed = subprocess.run(
        command,
        cwd=str(working_dir),
        env=build_isolated_env(temp_probe_dir, resolved),
        capture_output=True,
        text=True,
        timeout=resolved.timeout_seconds,
        check=False,
    )
    return ScriptOutcome(completed.returncode, completed.stdout, completed.stderr)


def create_stub_command(bin_dir: Path, command_name: str, script_body: str) -> Path:
    """Write an executable stub command into an isolated PATH directory."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    stub_path = bin_dir / command_name
    stub_path.write_text(script_body, encoding="utf-8")
    stub_path.chmod(0o755)
    return stub_path


def available_shell_binaries() -> list[str]:
    """Return executable bash and zsh binaries available on the current host."""
    candidates = ["/bin/bash", "/opt/homebrew/bin/bash", "/bin/zsh"]
    return [shell_path for shell_path in candidates if os.access(shell_path, os.X_OK)]


def collect_tree_snapshot(root_dir: Path) -> dict[str, tuple[str, bytes | str, int]]:
    """Capture a deterministic snapshot of file types, contents, symlinks, and modes."""
    tree_snapshot: dict[str, tuple[str, bytes | str, int]] = {}
    if not root_dir.exists():
        return tree_snapshot
    for current_dir_text, dir_names, file_names in os.walk(root_dir):
        dir_names.sort()
        file_names.sort()
        current_dir = Path(current_dir_text)
        for entry_name in dir_names:
            _store_snapshot_entry(tree_snapshot, root_dir, current_dir / entry_name, True)
        for entry_name in file_names:
            _store_snapshot_entry(
                tree_snapshot, root_dir, current_dir / entry_name, False
            )
    return tree_snapshot


def _store_snapshot_entry(
    tree_snapshot: dict[str, tuple[str, bytes | str, int]],
    root_dir: Path,
    entry_path: Path,
    is_directory: bool,
) -> None:
    relative_path = entry_path.relative_to(root_dir).as_posix()
    if entry_path.is_symlink():
        tree_snapshot[relative_path] = ("symlink", os.readlink(entry_path), 0)
        return
    file_mode = stat.S_IMODE(entry_path.lstat().st_mode)
    if is_directory:
        tree_snapshot[relative_path] = ("dir", b"", file_mode)
    else:
        tree_snapshot[relative_path] = ("file", entry_path.read_bytes(), file_mode)
