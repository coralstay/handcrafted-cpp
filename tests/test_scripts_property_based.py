# ---
# title: tests/test_scripts_property_based.py
# description: scripts/*.sh 6종의 Hypothesis / stdlib 100회 시드 폴백 프로퍼티 기반 테스트(PBT)
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-12-12'
# updated_date: '2026-12-12'
# ---
# [왜] 기존 test_scripts_idempotency.py(1,252L)에 프로퍼티 기반 테스트가 혼재해 모듈 비대화(>1,000L)와
#   대형 클래스(374L)를 유발했다. 탐색군(help/locate/snippets)과 실행·복원군(reset/run/test) PBT를
#   독립 모듈과 두 개의 응집 클래스로 분리하고 6위치인자를 KataCorruptionSpec으로 치환해 결합도를 낮춘다.
#   출처: 『유닛 테스팅 단위 테스트』 Ch.4, 『리팩터링 2판』 Ch.6(모듈·클래스 추출·매개변수 객체 만들기),
#   『소프트웨어 아키텍처 The Hard Parts』(Connascence), 『Code Complete 2』 Ch.7·8·11,
#   『읽기 쉬운 코드』 Ch.2–3, 『실용주의 프로그래머』 Ch.2·4,
#   POSIX.1-2024 §12.2, Google Shell Style Guide, MITRE CWE-59.
# [동작] 준비: Hypothesis 전략(미설치 시 stdlib 100회 시드 폴백) 및 KataCorruptionSpec 생성 →
#   실행: 6종 스크립트를 2회 연속 실행해 멱등성(f(f(x))==f(x))·종료 코드·파일 바이트/권한·외부 센티넬 불변 검증 →
#   단언: 모든 생성 입력에서 TMPDIR 누수 0건·외부 오염 0건·결정적 출력 일치 확인
# [확인] python3 -B -m unittest(stdlib 100회 폴백), pytest+Hypothesis, arch-fitness.py --strict tests,
#   ruff check, source-header lint --strict scripts tests 통과.
# [한계] stdlib 폴백 모드는 Hypothesis 축소(shrinking) 대신 결정적 시드 100회 샘플링으로 동일 속성을 검증한다.
"""Property-based tests for scripts/*.sh using Hypothesis with seeded stdlib fallback."""

# ruff: noqa: ERA001

from __future__ import annotations

import os
import random
import stat
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path

try:
    from hypothesis import given, settings
    from hypothesis import strategies as hypothesis_strategies

    HAS_HYPOTHESIS = True
except ImportError:
    HAS_HYPOTHESIS = False

try:
    from tests.script_test_harness import (
        KataCorruptionSpec,
        collect_tree_snapshot,
        execute_script,
    )
except ModuleNotFoundError:
    from script_test_harness import (  # type: ignore[no-redef]
        KataCorruptionSpec,
        collect_tree_snapshot,
        execute_script,
    )

FALLBACK_ITERATIONS = 100
PYTHON_FALLBACK_PROBABILITY = 0.1
SAFE_DIR_ALPHABET = (
    "abcdefghijklmnopqrstuvwxyz0123456789 _-()[]가나다라마바사실습과제"
)
KEYWORD_ALPHABET = (
    "abcdefghijklmnopqrstuvwxyz0123456789 _-.*+?[]()가나다실습"
)


def _random_dir_name(random_generator: random.Random) -> str:
    prefixes = ["", " ", "-", "한글 ", "kata "]
    suffixes = ["", " ", " 실습", "_01"]
    core_text = "".join(
        random_generator.choice(SAFE_DIR_ALPHABET)
        for _ in range(random_generator.randint(2, 10))
    )
    candidate_name = (
        f"{random_generator.choice(prefixes)}{core_text}{random_generator.choice(suffixes)}"
    )
    candidate_name = candidate_name.replace("/", "_").replace("\x00", "")
    if (
        not candidate_name.strip()
        or candidate_name in {".", "..", ".skeleton"}
        or candidate_name.startswith(".")
    ):
        return f"kata {random_generator.randint(1, 9999)}"
    return candidate_name


def _random_keyword(
    random_generator: random.Random, forbidden_tokens: set[str]
) -> str:
    prefixes = ["", "-", "--", "[", "한글-"]
    for _ in range(50):
        core_text = "".join(
            random_generator.choice(KEYWORD_ALPHABET)
            for _ in range(random_generator.randint(2, 12))
        )
        keyword = f"{random_generator.choice(prefixes)}{core_text}".strip("\r\n")
        if keyword and keyword not in forbidden_tokens:
            return keyword
    return "fallback-token"


def _dual_property(
    *,
    strategies_factory: Callable[[], dict[str, object]],
    fallback_generator: Callable[[random.Random], dict[str, object]],
    max_examples: int = 25,
    seed: int = 20261211,
) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Run with Hypothesis @given when available, else seeded stdlib loop."""

    def decorator(test_method: Callable[..., None]) -> Callable[..., None]:
        if HAS_HYPOTHESIS:
            strategy_kwargs = strategies_factory()

            @settings(max_examples=max_examples, deadline=None, database=None)
            @given(**strategy_kwargs)
            def wrapped_hypothesis(
                test_case: unittest.TestCase, **kwargs: object
            ) -> None:
                test_method(test_case, **kwargs)

            wrapped_hypothesis.__name__ = test_method.__name__
            return wrapped_hypothesis

        def wrapped_fallback(test_case: unittest.TestCase) -> None:
            random_generator = random.Random(seed)
            for iteration_index in range(FALLBACK_ITERATIONS):
                kwargs = fallback_generator(random_generator)
                with test_case.subTest(iteration=iteration_index):
                    test_method(test_case, **kwargs)

        wrapped_fallback.__name__ = test_method.__name__
        return wrapped_fallback

    return decorator


def _hypothesis_dir_name() -> object:
    return (
        hypothesis_strategies.text(alphabet=SAFE_DIR_ALPHABET, min_size=1, max_size=14)
        .filter(lambda text: text not in {".", "..", ".skeleton"})
        .filter(lambda text: not text.startswith(".") and bool(text.strip()))
    )


def _hypothesis_keyword(forbidden_tokens: set[str]) -> object:
    return hypothesis_strategies.text(
        alphabet=KEYWORD_ALPHABET, min_size=1, max_size=14
    ).filter(lambda text: text not in forbidden_tokens)


SNIPPET_RESERVED_FLAGS = {
    "-h",
    "--help",
    "-V",
    "--version",
    "--",
    "--status",
    "--list",
    "--verify",
    "--export",
    "--export-path",
    "--export-blog",
    "--export-blog-dir",
    "--include-unverified",
    "--path",
    "--reviewer",
}


class TestNavigationScriptsPropertyBased(unittest.TestCase):
    """Property-based idempotency tests for help.sh, locate.sh, and snippets.sh."""

    @_dual_property(
        strategies_factory=lambda: {
            "arguments": hypothesis_strategies.lists(
                hypothesis_strategies.text(
                    alphabet=KEYWORD_ALPHABET, min_size=0, max_size=12
                ),
                min_size=1,
                max_size=3,
            ).filter(
                lambda items: items not in (["-h"], ["--help"], ["-V"], ["--version"])
            )
        },
        fallback_generator=lambda random_generator: {
            "arguments": [
                _random_keyword(random_generator, {"-h", "--help", "-V", "--version"})
                for _ in range(random_generator.randint(1, 3))
            ]
        },
        max_examples=30,
        seed=101,
    )
    def test_pbt_help_rejects_arbitrary_non_help_args(
        self, arguments: list[str]
    ) -> None:
        """Verify help.sh deterministically rejects arbitrary non-help arguments with exit 2."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            first_run = execute_script("help.sh", arguments, workspace_dir, temp_probe_dir)
            second_run = execute_script("help.sh", arguments, workspace_dir, temp_probe_dir)
            self.assertEqual(first_run.returncode, 2)
            self.assertEqual(first_run, second_run)
            self.assertEqual(os.listdir(temp_probe_dir), [])

    @_dual_property(
        strategies_factory=lambda: {
            "dir_name": _hypothesis_dir_name(),
            "keyword": _hypothesis_keyword({"-h", "--help", "-V", "--version", "--tree", "--"}),
        },
        fallback_generator=lambda random_generator: {
            "dir_name": _random_dir_name(random_generator),
            "keyword": _random_keyword(
                random_generator, {"-h", "--help", "-V", "--version", "--tree", "--"}
            ),
        },
        max_examples=30,
        seed=202,
    )
    def test_pbt_locate_fixed_string_and_idempotency(
        self, dir_name: str, keyword: str
    ) -> None:
        """Verify locate.sh fixed-string matching, -- guarding, and idempotency."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / dir_name
            kata_dir.mkdir(parents=True)
            (kata_dir / "note.txt").write_text(
                f"prefix {keyword} suffix\n", encoding="utf-8"
            )

            cli_args = (
                ["--", keyword] if keyword.startswith("-") else [keyword]
            )
            first_run = execute_script("locate.sh", cli_args, workspace_dir, temp_probe_dir)
            second_run = execute_script("locate.sh", cli_args, workspace_dir, temp_probe_dir)
            self.assertEqual(
                first_run.returncode,
                0,
                f"failed for keyword={keyword!r}: {first_run.stderr}",
            )
            self.assertEqual(first_run.stdout, second_run.stdout)
            self.assertIn(keyword, first_run.stdout)
            if keyword.startswith("-"):
                self.assertEqual(
                    execute_script("locate.sh", [keyword], workspace_dir, temp_probe_dir).returncode,
                    2,
                )
            self.assertEqual(os.listdir(temp_probe_dir), [])

    @_dual_property(
        strategies_factory=lambda: {
            "dir_name": _hypothesis_dir_name(),
            "keyword": _hypothesis_keyword(SNIPPET_RESERVED_FLAGS),
        },
        fallback_generator=lambda random_generator: {
            "dir_name": _random_dir_name(random_generator),
            "keyword": _random_keyword(random_generator, SNIPPET_RESERVED_FLAGS),
        },
        max_examples=30,
        seed=303,
    )
    def test_pbt_snippets_fallback_fixed_string_and_idempotency(
        self, dir_name: str, keyword: str
    ) -> None:
        """Verify snippets.sh offline fixed-string search, -- guarding, and idempotency."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / dir_name
            kata_dir.mkdir(parents=True)
            (kata_dir / "main.py").write_text(f"# token: {keyword}\n", encoding="utf-8")

            cli_args = (
                ["--", keyword] if keyword.startswith("-") else [keyword]
            )
            first_run = execute_script("snippets.sh", cli_args, workspace_dir, temp_probe_dir)
            second_run = execute_script("snippets.sh", cli_args, workspace_dir, temp_probe_dir)
            self.assertEqual(
                first_run.returncode,
                0,
                f"failed for keyword={keyword!r}: {first_run.stderr}",
            )
            self.assertEqual(first_run.stdout, second_run.stdout)
            self.assertIn(keyword, first_run.stdout)
            if keyword.startswith("-"):
                self.assertEqual(
                    execute_script("snippets.sh", [keyword], workspace_dir, temp_probe_dir).returncode,
                    2,
                )
            self.assertEqual(os.listdir(temp_probe_dir), [])


class TestExecutionScriptsPropertyBased(unittest.TestCase):
    """Property-based idempotency tests for reset.sh, run.sh, and test.sh."""

    def _corrupt_kata_entries(self, corruption_spec: KataCorruptionSpec) -> None:
        skeleton_dir = corruption_spec.kata_dir / ".skeleton"
        skeleton_dir.mkdir(parents=True, exist_ok=True)
        for file_name, payload in corruption_spec.skeleton_payloads.items():
            (skeleton_dir / file_name).write_bytes(payload)
            destination_file = corruption_spec.kata_dir / file_name
            if corruption_spec.mutation_kind == "overwrite":
                destination_file.write_bytes(corruption_spec.corrupt_bytes)
            elif corruption_spec.mutation_kind == "readonly":
                destination_file.write_bytes(corruption_spec.corrupt_bytes)
                destination_file.chmod(0o444)
            elif corruption_spec.mutation_kind in ("symlink", "symlink_dir"):
                if destination_file.exists() or destination_file.is_symlink():
                    destination_file.unlink()
                target_link = (
                    corruption_spec.sentinel_path
                    if corruption_spec.mutation_kind == "symlink"
                    else corruption_spec.victim_dir
                )
                os.symlink(str(target_link), destination_file)
            elif corruption_spec.mutation_kind == "delete" and (
                destination_file.exists() or destination_file.is_symlink()
            ):
                destination_file.unlink()

    def _assert_restored_payloads(
        self,
        workspace_dir: Path,
        dir_names: list[str],
        skeleton_payloads: dict[str, bytes],
    ) -> None:
        for dir_name in dir_names:
            kata_dir = workspace_dir / "practice" / dir_name
            for file_name, payload in skeleton_payloads.items():
                destination_file = kata_dir / file_name
                self.assertFalse(destination_file.is_symlink())
                self.assertEqual(destination_file.read_bytes(), payload)
                self.assertEqual(
                    stat.S_IMODE(destination_file.stat().st_mode), 0o644
                )

    @_dual_property(
        strategies_factory=lambda: {
            "dir_names": hypothesis_strategies.lists(
                _hypothesis_dir_name(), min_size=1, max_size=3, unique=True
            ),
            "skeleton_payloads": hypothesis_strategies.fixed_dictionaries(
                {
                    "main.py": hypothesis_strategies.binary(min_size=0, max_size=80),
                    "test.py": hypothesis_strategies.binary(min_size=0, max_size=80),
                    "main.sql": hypothesis_strategies.binary(min_size=0, max_size=80),
                }
            ),
            "mutation_kind": hypothesis_strategies.sampled_from(
                ["overwrite", "delete", "readonly", "symlink", "symlink_dir"]
            ),
            "corrupt_bytes": hypothesis_strategies.binary(min_size=0, max_size=60),
        },
        fallback_generator=lambda random_generator: {
            "dir_names": list(
                dict.fromkeys(
                    _random_dir_name(random_generator)
                    for _ in range(random_generator.randint(1, 3))
                )
            ),
            "skeleton_payloads": {
                "main.py": random_generator.randbytes(random_generator.randint(0, 80)),
                "test.py": random_generator.randbytes(random_generator.randint(0, 80)),
                "main.sql": random_generator.randbytes(random_generator.randint(0, 80)),
            },
            "mutation_kind": random_generator.choice(
                ["overwrite", "delete", "readonly", "symlink", "symlink_dir"]
            ),
            "corrupt_bytes": random_generator.randbytes(random_generator.randint(0, 60)),
        },
        max_examples=30,
        seed=404,
    )
    def test_pbt_reset_idempotency_and_corruption_recovery(
        self,
        dir_names: list[str],
        skeleton_payloads: dict[str, bytes],
        mutation_kind: str,
        corrupt_bytes: bytes,
    ) -> None:
        """Verify reset.sh recovers from arbitrary corruptions and satisfies reset(reset(x))==reset(x)."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            sentinel_path = workspace_dir / "sentinel.txt"
            sentinel_path.write_bytes(b"SENTINEL")
            victim_dir = workspace_dir / "victim_outside_dir"
            victim_dir.mkdir()

            for dir_name in dir_names:
                self._corrupt_kata_entries(
                    KataCorruptionSpec(
                        kata_dir=workspace_dir / "practice" / dir_name,
                        skeleton_payloads=skeleton_payloads,
                        mutation_kind=mutation_kind,
                        corrupt_bytes=corrupt_bytes,
                        sentinel_path=sentinel_path,
                        victim_dir=victim_dir,
                    )
                )

            first_run = execute_script("reset.sh", ["practice"], workspace_dir, temp_probe_dir)
            first_snapshot = collect_tree_snapshot(workspace_dir / "practice")
            second_run = execute_script("reset.sh", ["practice"], workspace_dir, temp_probe_dir)
            second_snapshot = collect_tree_snapshot(workspace_dir / "practice")

            self.assertEqual(first_run.returncode, 0, first_run.stderr)
            self.assertEqual(second_run.returncode, 0, second_run.stderr)
            self.assertEqual(first_run.stdout, second_run.stdout)
            self.assertEqual(first_run.stderr, second_run.stderr)
            self.assertEqual(first_snapshot, second_snapshot, "reset(reset(x)) != reset(x)")
            self.assertEqual(sentinel_path.read_bytes(), b"SENTINEL")
            self.assertEqual(os.listdir(victim_dir), [])
            self._assert_restored_payloads(workspace_dir, dir_names, skeleton_payloads)
            self.assertEqual(os.listdir(temp_probe_dir), [])

    @_dual_property(
        strategies_factory=lambda: {
            "dir_name": _hypothesis_dir_name(),
            "kind": hypothesis_strategies.sampled_from(["sql", "sql", "py"]),
            "payload": hypothesis_strategies.text(
                alphabet=KEYWORD_ALPHABET, min_size=1, max_size=40
            ),
            "exit_code": hypothesis_strategies.integers(min_value=0, max_value=125),
        },
        fallback_generator=lambda random_generator: {
            "dir_name": _random_dir_name(random_generator),
            "kind": "py"
            if random_generator.random() < PYTHON_FALLBACK_PROBABILITY
            else "sql",
            "payload": _random_keyword(random_generator, set()),
            "exit_code": random_generator.randint(0, 125),
        },
        max_examples=25,
        seed=505,
    )
    def test_pbt_run_sh_idempotency_and_exit_code(
        self, dir_name: str, kind: str, payload: str, exit_code: int
    ) -> None:
        """Verify run.sh preserves stdout, exit codes, and zero TMPDIR leaks idempotently."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / dir_name
            kata_dir.mkdir(parents=True)
            if kind == "sql":
                sql_content = f"-- {payload}\nSELECT 1;\n"
                (kata_dir / "main.sql").write_text(sql_content, encoding="utf-8")
                expected_exit_code = 0
                expected_stdout = sql_content
                cli_args = [str(kata_dir)]
            else:
                (kata_dir / "main.py").write_text(
                    "import sys\n"
                    "print(sys.argv[1])\n"
                    f"sys.exit({exit_code})\n",
                    encoding="utf-8",
                )
                expected_exit_code = exit_code
                expected_stdout = f"{payload}\n"
                cli_args = [str(kata_dir), payload]

            first_run = execute_script("run.sh", cli_args, workspace_dir, temp_probe_dir)
            second_run = execute_script("run.sh", cli_args, workspace_dir, temp_probe_dir)
            self.assertEqual(first_run.returncode, expected_exit_code)
            self.assertEqual(first_run.stdout, expected_stdout)
            self.assertEqual(first_run, second_run)
            self.assertEqual(os.listdir(temp_probe_dir), [])

    @_dual_property(
        strategies_factory=lambda: {
            "dir_name": _hypothesis_dir_name(),
            "mode": hypothesis_strategies.sampled_from(["sql_valid", "sql_invalid", "py"]),
            "keyword": hypothesis_strategies.sampled_from(
                ["SELECT", "select", "CREATE", "INSERT", "EXPLAIN", "Explain"]
            ),
            "exit_code": hypothesis_strategies.integers(min_value=0, max_value=125),
        },
        fallback_generator=lambda random_generator: {
            "dir_name": _random_dir_name(random_generator),
            "mode": "py"
            if random_generator.random() < PYTHON_FALLBACK_PROBABILITY
            else random_generator.choice(["sql_valid", "sql_invalid"]),
            "keyword": random_generator.choice(
                ["SELECT", "select", "CREATE", "INSERT", "EXPLAIN", "Explain"]
            ),
            "exit_code": random_generator.randint(0, 125),
        },
        max_examples=25,
        seed=606,
    )
    def test_pbt_test_sh_idempotency_and_verdict(
        self, dir_name: str, mode: str, keyword: str, exit_code: int
    ) -> None:
        """Verify test.sh SQL/Python verdicts and idempotency across arbitrary directory names."""
        with tempfile.TemporaryDirectory() as temp_root:
            workspace_dir = Path(temp_root)
            temp_probe_dir = workspace_dir / "temp_probe"
            temp_probe_dir.mkdir()
            kata_dir = workspace_dir / "practice" / dir_name
            kata_dir.mkdir(parents=True)
            if mode == "sql_valid":
                (kata_dir / "test.sql").write_text(f"{keyword} 1;\n", encoding="utf-8")
                expected_exit_code = 0
            elif mode == "sql_invalid":
                (kata_dir / "test.sql").write_text(
                    "-- no ddl or dml here\n/* SELECT 1; */\n", encoding="utf-8"
                )
                expected_exit_code = 1
            else:
                (kata_dir / "test.py").write_text(
                    f"import sys\nsys.exit({exit_code})\n", encoding="utf-8"
                )
                expected_exit_code = exit_code

            first_run = execute_script("test.sh", [str(kata_dir)], workspace_dir, temp_probe_dir)
            second_run = execute_script("test.sh", [str(kata_dir)], workspace_dir, temp_probe_dir)
            self.assertEqual(first_run.returncode, expected_exit_code)
            self.assertEqual(first_run, second_run)
            self.assertEqual(os.listdir(temp_probe_dir), [])


if __name__ == "__main__":
    sys.exit(unittest.main())
