#!/usr/bin/env python3
# ---
# title: test_apply_file_frontmatter
# description: apply_file_frontmatter.py가 헤더 변환·옛 배너 제거·멱등을 지키는지 확인하는 unittest
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-12'
# updated_date: '2026-11-12'
# ---
"""apply_file_frontmatter.py 의 자체 점검 (표준 라이브러리 unittest만 쓴다).

이 저장소에는 파이썬 테스트 체계가 없어(scripts/test.sh 는 practice 항목의 GoogleTest 용)
생성기 전용으로 작게 만든 점검 스크립트다. 실행: python3 scripts/test_apply_file_frontmatter.py

점검 대상 동작(TASK-30 #4):
  - 옛 @file/@path/@book 배너 대신 source-header 헤더를 내보낸다 (@path -> title, @book -> description)
  - 옛 배너를 제거한다
  - 두 번 돌려도 결과가 같다 (멱등) — 날짜가 바뀐 뒤에 돌려도 created/updated 는 그대로다
  - 내보낸 헤더를 source-header lint 가 통과시킨다 (도구가 있을 때만)
"""

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE_HEADER = Path.home() / "githubs" / "dev-tools" / "source-header" / "source-header.py"


def load_generator():
    spec = importlib.util.spec_from_file_location("apply_file_frontmatter", HERE / "apply_file_frontmatter.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


OLD_CPP = (
    "// ==============================================================================\n"
    "// @file: stone-lecture-01_문법_STL_01_기본_03_define_main.cpp\n"
    "// @path: practice/stone-lecture/01_문법_STL/01_기본/03_define/main.cpp\n"
    "// @book: 《10주완성 C++ 코딩테스트》(큰돌 저)\n"
    "// ==============================================================================\n"
    "\n"
    "#include <iostream>\n"
    "int main() { return 0; }\n"
)
OLD_PY = (
    "#!/usr/bin/env python3\n"
    "# ==============================================================================\n"
    "# @file: linux-01_tlpi_system_programming_01_a_b_main.py\n"
    "# @path: practice/linux/01_tlpi_system_programming/01_a/b/main.py\n"
    "# @book: 《리눅스 프로그래밍 인터페이스 (The Linux Programming Interface) 1·2권》(Michael Kerrisk 저, 길벗 / No Starch)\n"
    "# ==============================================================================\n"
    "\n"
    "print('hi')\n"
)
OLD_MD = (
    "<!--\n"
    "==============================================================================\n"
    "@file: knuth-01_a_README.md\n"
    "@path: practice/knuth/01_a/README.md\n"
    "@book: 《The Art of Computer Programming Vol 4A: Combinatorial Algorithms》(Donald E. Knuth 저, Addison-Wesley)\n"
    "==============================================================================\n"
    "-->\n"
    "\n"
    "# 제목\n"
)


class GeneratorTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_generator()
        self.tmp = Path(tempfile.mkdtemp(prefix="afm-test-")).resolve()
        self.practice = self.tmp / "practice"
        self.mod.PRACTICE_DIR = self.practice
        self.mod.today_iso = lambda: "2026-11-12"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def make(self, rel, text):
        p = self.practice / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def test_30_4_cpp_emits_header_not_banner(self):
        p = self.make("stone-lecture/01_문법_STL/01_기본/03_define/main.cpp", OLD_CPP)
        self.assertTrue(self.mod.process_file(p))
        out = p.read_text(encoding="utf-8")
        self.assertTrue(out.startswith("// ---\n"), out[:80])
        self.assertIn("// title: practice/stone-lecture/01_문법_STL/01_기본/03_define/main.cpp\n", out)
        self.assertIn("《10주완성 C++ 코딩테스트》(큰돌 저)", out)
        self.assertIn("// authors: [coralstay]\n", out)
        self.assertIn("// license: AGPL-3.0-only\n", out)
        self.assertIn("// status: draft\n", out)
        self.assertIn("// created_date: '2026-11-12'\n", out)
        self.assertIn("// updated_date: '2026-11-12'\n", out)
        self.assertNotIn("@path:", out)
        self.assertNotIn("@book:", out)
        self.assertNotIn("// ====", out)
        self.assertTrue(out.endswith("#include <iostream>\nint main() { return 0; }\n"))

    def test_30_4_py_keeps_shebang_first(self):
        p = self.make("linux/01_tlpi_system_programming/01_a/b/main.py", OLD_PY)
        self.mod.process_file(p)
        out = p.read_text(encoding="utf-8")
        self.assertTrue(out.startswith("#!/usr/bin/env python3\n# ---\n"), out[:80])
        self.assertNotIn("@book", out)
        self.assertTrue(out.endswith("print('hi')\n"))

    def test_30_4_md_header_is_first_block(self):
        p = self.make("knuth/01_a/README.md", OLD_MD)
        self.mod.process_file(p)
        out = p.read_text(encoding="utf-8")
        self.assertTrue(out.startswith("---\ntitle: practice/knuth/01_a/README.md\n"), out[:80])
        self.assertNotIn("<!--\n", out)  # 옛 배너 여는 줄
        self.assertNotIn("@path", out)
        self.assertNotIn("@book", out)
        self.assertIn("[설계 메모] 식별자(@file): knuth-01_a_README.md", out)  # @file 은 B4 로 보존
        self.assertTrue(out.endswith("# 제목\n"))

    def test_30_4_idempotent(self):
        for rel, text in [
            ("stone-lecture/01_문법_STL/01_기본/03_define/main.cpp", OLD_CPP),
            ("linux/01_tlpi_system_programming/01_a/b/main.py", OLD_PY),
            ("knuth/01_a/README.md", OLD_MD),
            ("stone-lecture/x/y/z/new.sh", "echo hi\n"),
        ]:
            p = self.make(rel, text)
            self.assertTrue(self.mod.process_file(p), rel)
            first = p.read_text(encoding="utf-8")
            self.assertFalse(self.mod.process_file(p), rel)
            self.assertEqual(first, p.read_text(encoding="utf-8"), rel)

    def test_30_4_rerun_on_later_day_keeps_dates(self):
        p = self.make("stone-lecture/01_문법_STL/01_기본/03_define/main.cpp", OLD_CPP)
        self.mod.process_file(p)
        first = p.read_text(encoding="utf-8")
        self.mod.today_iso = lambda: "2027-01-01"
        self.assertFalse(self.mod.process_file(p))
        self.assertEqual(first, p.read_text(encoding="utf-8"))

    @unittest.skipUnless(SOURCE_HEADER.exists(), "source-header 도구가 없다")
    def test_30_4_output_passes_lint(self):
        self.make("stone-lecture/01_문법_STL/01_기본/03_define/main.cpp", OLD_CPP)
        self.make("linux/01_tlpi_system_programming/01_a/b/main.py", OLD_PY)
        self.make("knuth/01_a/README.md", OLD_MD)
        self.make("stone-lecture/x/y/z/new.sh", "#!/bin/bash\necho hi\n")
        for p in list(self.practice.rglob("*")):
            if p.is_file():
                self.mod.process_file(p)
        r = subprocess.run(
            [sys.executable, str(SOURCE_HEADER), "lint", "--strict", str(self.practice)],
            capture_output=True, text=True, cwd=self.tmp,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
