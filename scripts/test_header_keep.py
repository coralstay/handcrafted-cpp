# ---
# title: test_header_keep
# description: header_keep.keep_header 의 헤더 보존·멱등과 locate.clean_frontmatter 의 헤더 제거를 확인하는 unittest
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-12'
# updated_date: '2026-11-12'
# ---
"""header_keep.keep_header 와 locate.clean_frontmatter 의 자체 점검 (표준 라이브러리 unittest만 쓴다).

실행: python3 scripts/test_header_keep.py

점검 대상 동작(TASK-38):
  - 기존 파일 맨 위의 source-header 헤더를 새 내용에 그대로 옮긴다 (md/py/sh/cpp/Jekyll 변환 헤더)
  - 헤더가 없거나 파일이 없으면 새 헤더를 만들지 않는다
  - 새 내용이 이미 헤더를 갖고 있으면 중복 삽입하지 않는다
  - 두 번 적용해도 같다 (멱등), 헤더 바이트는 한 글자도 바뀌지 않는다
  - locate.clean_frontmatter 가 새 헤더도 표시에서 걷어낸다 (정상 입력 출력은 그대로)
"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from header_keep import keep_header  # noqa: E402
import locate  # noqa: E402

MD_HEADER = (
    "---\n"
    "title: snippets\n"
    "description: 스니펫 모음\n"
    "authors: [coralstay]\n"
    "license: AGPL-3.0-only\n"
    "status: draft\n"
    "created_date: '2026-11-06'\n"
    "updated_date: '2026-11-06'\n"
    "---\n"
)
JEKYLL_HEADER = (
    "---\n"
    'title: "split()"\n'
    "description: 포스트\n"
    "created_date: '2026-10-24'\n"
    "# 변환 전 블로그 프런트매터에서 옮기지 못한 정보\n"
    "# layout: post\n"
    "# date: 2026-10-24 00:00:00 +0900\n"
    "---\n"
)
PY_HEADER = (
    "# ---\n"
    "# title: gen\n"
    "# description: 생성기\n"
    "# license: AGPL-3.0-only\n"
    "# ---\n"
)
CPP_HEADER = (
    "// ---\n"
    "// title: main\n"
    "// description: 예제\n"
    "// license: AGPL-3.0-only\n"
    "// ---\n"
)


class KeepHeaderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def put(self, name, text):
        p = self.dir / name
        p.write_bytes(text.encode("utf-8"))
        return p

    def test_md_header_kept(self):
        p = self.put("a.md", MD_HEADER + "# 옛 본문\n")
        self.assertEqual(keep_header(p, "# 새 본문\n"), MD_HEADER + "# 새 본문\n")

    def test_jekyll_converted_header_kept_verbatim(self):
        p = self.put("post.md", JEKYLL_HEADER + "옛\n")
        out = keep_header(p, "## 새\n")
        self.assertEqual(out, JEKYLL_HEADER + "## 새\n")
        self.assertIn("# layout: post\n", out)

    def test_py_header_after_shebang_and_coding(self):
        lead = "#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n"
        p = self.put("g.py", lead + PY_HEADER + '"""옛"""\n')
        new = lead + '"""새"""\n'
        self.assertEqual(keep_header(p, new), lead + PY_HEADER + '"""새"""\n')

    def test_py_header_inserted_after_new_text_shebang(self):
        p = self.put("g.py", "#!/usr/bin/env python3\n" + PY_HEADER + "x = 1\n")
        out = keep_header(p, "#!/usr/bin/env python3\nx = 2\n")
        self.assertEqual(out, "#!/usr/bin/env python3\n" + PY_HEADER + "x = 2\n")

    def test_sh_header_kept(self):
        p = self.put("r.sh", "#!/bin/sh\n" + PY_HEADER + "echo old\n")
        self.assertEqual(
            keep_header(p, "#!/bin/sh\necho new\n"), "#!/bin/sh\n" + PY_HEADER + "echo new\n"
        )

    def test_cpp_slash_header_kept(self):
        p = self.put("m.cpp", CPP_HEADER + "int main() {}\n")
        self.assertEqual(keep_header(p, "int x;\n"), CPP_HEADER + "int x;\n")

    def test_existing_file_without_header_gets_none(self):
        p = self.put("n.md", "# 헤더 없음\n")
        self.assertEqual(keep_header(p, "# 새\n"), "# 새\n")

    def test_missing_file_gets_none(self):
        self.assertEqual(keep_header(self.dir / "nope.md", "# 새\n"), "# 새\n")

    def test_unterminated_header_is_not_a_header(self):
        p = self.put("u.md", "---\ntitle: x\n본문\n")
        self.assertEqual(keep_header(p, "# 새\n"), "# 새\n")

    def test_new_text_with_header_not_duplicated(self):
        p = self.put("d.md", MD_HEADER + "옛\n")
        new = MD_HEADER.replace("snippets", "other") + "새\n"
        self.assertEqual(keep_header(p, new), new)

    def test_generators_own_jekyll_block_is_not_a_header(self):
        # snippets.py 는 layout/date 가 든 Jekyll 블록을 직접 내보낸다. 헤더가 아니므로 헤더를 앞에 붙인다.
        jekyll = "---\nlayout: post\ntitle: \"t\"\ndate: 2026-10-24\n---\n본문\n"
        p = self.put("j.md", MD_HEADER + "옛\n")
        self.assertEqual(keep_header(p, jekyll), MD_HEADER + jekyll)
        once = keep_header(p, jekyll)
        p.write_bytes(once.encode("utf-8"))
        self.assertEqual(keep_header(p, jekyll), once)

    def test_idempotent(self):
        p = self.put("i.md", MD_HEADER + "옛\n")
        once = keep_header(p, "새\n")
        self.assertEqual(keep_header(p, once), once)
        p.write_bytes(once.encode("utf-8"))
        self.assertEqual(keep_header(p, "새\n"), once)

    def test_bytes_preserved_crlf_and_trailing_space(self):
        header = "---\r\ntitle: x  \r\ndescription: y\r\n---\r\n"
        p = self.put("c.md", header + "옛\r\n")
        out = keep_header(p, "새\r\n")
        self.assertEqual(out.encode("utf-8"), (header + "새\r\n").encode("utf-8"))


class CleanFrontmatterTest(unittest.TestCase):
    def test_md_header_stripped(self):
        self.assertEqual(locate.clean_frontmatter(MD_HEADER + "# 제목\n본문 (p.49)\n"), "# 제목\n본문 (p.49)")

    def test_jekyll_header_stripped(self):
        self.assertEqual(locate.clean_frontmatter(JEKYLL_HEADER + "본문\n"), "본문")

    def test_slash_header_stripped(self):
        self.assertEqual(locate.clean_frontmatter(CPP_HEADER + "int main() {}\n"), "int main() {}")

    def test_hash_header_stripped(self):
        self.assertEqual(locate.clean_frontmatter(PY_HEADER + "x = 1\n"), "x = 1")

    def test_normal_input_unchanged(self):
        self.assertEqual(locate.clean_frontmatter("  # 제목\n\n본문 p.38\n"), "# 제목\n\n본문 p.38")

    def test_inner_dashes_not_stripped(self):
        text = "본문\n---\n표\n---\n"
        self.assertEqual(locate.clean_frontmatter(text), text.strip())

    def test_old_banner_still_stripped(self):
        old = "<!--\n====\n@file: a\n@path: b\n====\n-->\n본문\n"
        self.assertEqual(locate.clean_frontmatter(old), "본문")

    def test_header_then_old_banner_both_stripped(self):
        old = "<!--\n====\n@file: a\n@path: b\n====\n-->\n본문\n"
        self.assertEqual(locate.clean_frontmatter(MD_HEADER + old), "본문")


if __name__ == "__main__":
    unittest.main()
