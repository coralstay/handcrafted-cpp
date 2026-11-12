# ---
# title: header_keep
# description: 재생성 스크립트가 파일을 다시 쓸 때 기존 source-header 헤더를 새 내용에 그대로 옮기는 keep_header 도우미
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-12'
# updated_date: '2026-11-12'
# ---
"""재생성 스크립트가 파일을 통째로 다시 쓸 때 기존 source-header 헤더를 지우지 않게 하는 도우미.

keep_header(path, new_text) -> str
  path 가 이미 있고 맨 위(py/sh 는 shebang·coding 줄 다음, 그 외는 1행부터)에 헤더 블록
  (접두사 `---` … 접두사 `---`, md 는 `---` … `---`)이 있으면, 같은 위치에 그 헤더를 한 글자도
  바꾸지 않고 new_text 에 넣어 돌려준다. 파일이 없거나 헤더가 없으면 new_text 그대로(새 헤더를
  만들지 않는다). new_text 가 이미 헤더를 갖고 있으면 중복 삽입하지 않는다. 멱등이다.
"""

import re
from pathlib import Path
from typing import List, Optional, Tuple

_HASH_EXT = {".py", ".sh"}
_SLASH_EXT = {".c", ".cc", ".cpp", ".cppm", ".h", ".hpp"}


def _open_line(path: Path) -> Optional[str]:
    ext = path.suffix.lower()
    if ext in _HASH_EXT:
        return "# ---"
    if ext in _SLASH_EXT:
        return "// ---"
    if ext == ".md":
        return "---"
    return None


def _split_lead(lines: List[str], ext: str) -> int:
    """py/sh 의 shebang·coding 줄 수. 헤더는 그 다음에 온다."""
    if ext not in _HASH_EXT:
        return 0
    n = 0
    while n < len(lines):
        s = lines[n].rstrip("\r\n")
        is_shebang = n == 0 and s.startswith("#!")
        is_coding = n > 0 and n < 2 and re.match(r"^#.*coding[:=]\s*[-\w.]+", s)
        if not (is_shebang or is_coding):
            break
        n += 1
    return n


def _header_span(lines: List[str], start: int, open_line: str) -> Optional[Tuple[int, int]]:
    """lines[start] 가 여는 줄이면 (start, 닫는 줄 다음 인덱스). 아니면 None."""
    if start >= len(lines) or lines[start].rstrip("\r\n") != open_line:
        return None
    prefix = open_line[: -len("---")].rstrip()
    for i in range(start + 1, len(lines)):
        s = lines[i].rstrip("\r\n")
        if s == open_line:
            return start, i + 1
        if prefix and not s.startswith(prefix):
            return None
    return None


def _is_source_header(block: List[str], open_line: str) -> bool:
    """생성기가 직접 내보내는 Jekyll 프론트매터(layout/date 등)와 구분한다: title·license 가 둘 다 있어야 헤더다."""
    prefix = open_line[: -len("---")]
    keys = {line[len(prefix):].split(":", 1)[0].strip() for line in block[1:-1] if line.startswith(prefix)}
    return {"title", "license"} <= keys


def keep_header(path, new_text: str) -> str:
    path = Path(path)
    open_line = _open_line(path)
    if open_line is None or not path.is_file():
        return new_text
    old_lines = path.read_bytes().decode("utf-8").splitlines(keepends=True)
    ext = path.suffix.lower()
    span = _header_span(old_lines, _split_lead(old_lines, ext), open_line)
    if span is None:
        return new_text
    header = "".join(old_lines[span[0]:span[1]])
    new_lines = new_text.splitlines(keepends=True)
    at = _split_lead(new_lines, ext)
    new_span = _header_span(new_lines, at, open_line)
    if new_span is not None and _is_source_header(new_lines[new_span[0]:new_span[1]], open_line):
        return new_text
    return "".join(new_lines[:at]) + header + "".join(new_lines[at:])
