#!/usr/bin/env bash
# ---
# title: reset
# description: 실습 폴더의 main·test를 .skeleton 초기 스켈레톤 상태로 되돌리는 리셋 도구
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-06'
# updated_date: '2026-11-06'
# ---
# 실습 과제(main.* / test.*)를 초기 스켈레톤(.skeleton/) 상태로 복원하는 리셋 도구
set -euo pipefail

if [ "$#" -lt 1 ]; then
  echo "사용법: $0 <실습_폴더_경로>" >&2
  exit 1
fi

target="$1"
if [ ! -e "$target" ] && [ -e "practice/$target" ]; then
  target="practice/$target"
fi

if [ ! -d "$target" ]; then
  echo "실습 디렉토리를 찾을 수 없습니다: $target" >&2
  exit 1
fi

reset_kata_dir() {
  local kdir="$1"
  local skel="$kdir/.skeleton"
  [ -d "$skel" ] || return 0  # ---- 1
  for src in "$skel"/*; do
    [ -f "$src" ] || continue
    local base
    base="$(basename "$src")"
    cp -f "$src" "$kdir/$base"  # ---- 2
    chmod 644 "$kdir/$base"
  done
  echo "초기화 완료: $kdir"
}

if [ -d "$target/.skeleton" ]; then  # ---- 3
  reset_kata_dir "$target"
else
  find "$target" -type d -name ".skeleton" | sort | while read -r sdir; do  # ---- 4
    reset_kata_dir "$(dirname "$sdir")"
  done
fi

# ======== 노트 ========
# 1 스켈레톤이 없는 폴더는 건너뜀
#   설명: .skeleton이 없는 항목은 되돌릴 원본이 없으므로 오류가 아니라 조용히 반환한다.
#         상위 폴더를 통째로 지정했을 때 스켈레톤 없는 하위 폴더가 섞여 있어도 끝까지 돈다.
# 2 학습자 파일을 덮어쓰는 지점
#   설명: 스켈레톤 사본으로 현재 main.*/test.*를 -f로 덮어쓴다. 학습자가 타이핑한 내용이 사라지는 유일한 곳이다.
#         복구 수단이 없으므로 호출 전에 커밋하거나 백업해야 한다.
# 3 단일 항목과 상위 폴더 구분
#   설명: 대상 바로 아래에 .skeleton이 있으면 항목 하나를 리셋하고, 없으면 하위의 모든 항목을 찾는다.
# 4 하위 항목 일괄 리셋
#   설명: find 결과를 정렬해 순서를 고정하고 .skeleton의 부모 폴더(항목)마다 reset_kata_dir를 부른다.
