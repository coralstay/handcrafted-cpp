#!/usr/bin/env bash
# ---
# title: cxx_wrapper
# description: snippet 태그를 같은 길이의 공백으로 가려 컴파일러에 넘기는 CMake·run.sh용 컴파일러 래퍼
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-06'
# updated_date: '2026-11-06'
# ---
# 컴파일러 래퍼 스크립트 (CMake RULE_LAUNCH_COMPILE 및 scripts/run.sh 용)
# 소스 파일에 [[snippet]] / [[snippet(...)]] 또는 @snippet 태그가 있으면,
# 원본 파일은 그대로 보존한 채 컴파일러에게 넘기는 스트림에서만 동일 길이의 공백으로 치환하여
# 클래스/함수/템플릿 어디에 붙이든 줄 번호(Line)와 칸 번호(Column) 왜곡 없이 100% 컴파일되게 한다.

set -euo pipefail

# 1. 빠른 경로(Fast path): 인자 중 snippet 태그가 포함된 소스 파일이 있는지 확인
needs_filter=0
for arg in "$@"; do
  case "$arg" in
    *.cpp|*.cc|*.cxx|*.c)
      if [ -f "$arg" ] && grep -Eq '(\[\[\s*snippet|@snippet)' "$arg" 2>/dev/null; then  # ---- 1
        needs_filter=1
        break
      fi
      ;;
  esac
done

# 태그가 없는 일반 파일(예: GoogleTest 등)은 오버헤드 없이 즉시 원본 명령 실행
if [ "$needs_filter" -eq 0 ]; then
  exec "$@"  # ---- 2
fi

# 2. 태그가 포함된 파일이 있으면 임시 디렉토리에서 전처리 후 컴파일
tmp_dir="$(mktemp -d)"
cleanup() {
  rm -rf "$tmp_dir"
}
trap cleanup EXIT  # ---- 3

new_args=()
idx=0

for arg in "$@"; do
  case "$arg" in
    *.cpp|*.cc|*.cxx|*.c)
      if [ -f "$arg" ] && grep -Eq '(\[\[\s*snippet|@snippet)' "$arg" 2>/dev/null; then
        idx=$((idx + 1))
        src_dir="$(cd "$(dirname "$arg")" && pwd)"
        src_base="$(basename "$arg")"
        abs_src="$src_dir/$src_base"
        tmp_src="$tmp_dir/${idx}_${src_base}"

        # 원본 파일의 줄 번호/컬럼 번호/파일명을 디버거와 에러 메시지에서 100% 유지하기 위해
        # #line 1 "원본절대경로" 를 삽입하고, [[snippet(...)]] / @snippet(...) 을 동일 길이의 공백으로 치환
        python3 - "$abs_src" "$tmp_src" << 'PYEOF'
import re
import sys

src_path, dst_path = sys.argv[1], sys.argv[2]
with open(src_path, 'r', encoding='utf-8', errors='replace') as f:
    content = f.read()

pattern = re.compile(
    r'(?:\[\[\s*snippet(?:\s*\((?:[^()\\]|\\.|"[^"]*"|\'[^\']*\')*\))?\s*\]\]'
    r'|@snippet(?:\s*\((?:[^()\\]|\\.|"[^"]*"|\'[^\']*\')*\))?)'
)
cleaned = pattern.sub(lambda m: re.sub(r'[^\n]', ' ', m.group(0)), content)

escaped_path = src_path.replace('\\', '\\\\').replace('"', '\\"')
with open(dst_path, 'w', encoding='utf-8') as f:
    f.write(f'#line 1 "{escaped_path}"\n')
    f.write(cleaned)
PYEOF

        # 원본 소스 폴더의 상대경로 #include "..." 가 정상 동작하도록 -I 추가
        new_args+=("-I$src_dir" "$tmp_src")  # ---- 4
      else
        new_args+=("$arg")
      fi
      ;;
    *)
      new_args+=("$arg")
      ;;
  esac
done

"${new_args[@]}"  # ---- 5

# ======== 노트 ========
# 1 snippet 태그가 있는 소스만 골라낸다
#   설명: 태그가 없는 파일(GoogleTest 등)까지 매번 python 전처리를 돌리면 모든 컴파일에 오버헤드가 붙는다.
#         그래서 grep으로 [[snippet]] / @snippet이 있는 .cpp/.cc/.cxx/.c 인자만 먼저 찾는다.
#   관련: scripts/run.sh, CMakeLists.txt (RULE_LAUNCH_COMPILE)
# 2 태그가 없으면 exec로 바로 교체
#   설명: exec는 래퍼 프로세스를 컴파일러로 바꿔 치우므로 종료 코드와 신호가 그대로 전달된다. 전처리 경로를 아예 타지 않는다.
#   개념: 빠른 경로(fast path)
# 3 임시 디렉터리 정리
#   설명: 전처리한 사본을 mktemp -d 폴더에 두므로 컴파일이 실패하거나 중단돼도 EXIT 트랩이 그 폴더를 지운다.
# 4 원본 폴더를 -I로 추가
#   설명: 컴파일러가 보는 파일은 임시 사본이라 상대 경로 #include "..."가 임시 폴더 기준으로 풀린다.
#         원본 소스 폴더를 -I로 넘겨 원래 헤더를 찾게 한다. 사본 맨 앞의 #line으로 줄 번호와 파일명은 원본으로 보인다.
#   개념: #line 지시자, 동일 길이 공백 치환(칸 번호 보존)
# 5 가공한 인자로 컴파일러 실행
#   설명: 원본 인자 중 태그가 있는 소스만 임시 사본으로 바뀐 new_args를 실행한다. 원본 파일은 수정하지 않는다.
