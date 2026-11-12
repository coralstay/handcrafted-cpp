#!/usr/bin/env bash
# ---
# title: sync_all
# description: 목차나 메타데이터가 바뀔 때 스캐폴드·프론트매터·색인 갱신을 한 번에 돌리는 파이프라인
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-06'
# updated_date: '2026-11-06'
# ---
# ==============================================================================
# handcrafted-cpp Master TOC & Scaffold Sync Pipeline
# 목차 트리구조나 메타데이터 변경 시 전수 스캐폴드, 프론트매터, 색인을 일괄 갱신한다.
# ==============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=============================================================================="
echo " 🔄 handcrafted-cpp 목차 및 트리구조 동기화 파이프라인 (Master Sync)"
echo "=============================================================================="

PYTHON_BIN="python3"
if [ -x /usr/bin/python3 ]; then
  PYTHON_BIN="/usr/bin/python3"
fi

# 1. 모든 말단 파일의 source-header 헤더 동기화 (옛 @file / @path 배너는 헤더로 변환)
echo -e "\n[Step 1/2] 말단 노드 파일 주석 프론트매터 동기화..."
"$PYTHON_BIN" scripts/apply_file_frontmatter.py  # ---- 1

# 2. 동적 목차 트리 출력 및 무결성 검증
echo -e "\n[Step 2/2] 동적 목차 트리 무결성 검증..."
"$PYTHON_BIN" scripts/locate.py --tree  # ---- 2

echo -e "\n✨ 목차 및 트리구조 동기화가 성공적으로 완료되었습니다!"

# ======== 노트 ========
# 1 헤더 일괄 동기화
#   설명: practice/ 아래 모든 말단 파일의 머리 주석을 생성기로 다시 쓴다. 생성기는 멱등이라 여러 번 돌려도 같은 결과다.
#   관련: scripts/apply_file_frontmatter.py, scripts/test_apply_file_frontmatter.py
#   개념: 멱등
# 2 목차 트리로 무결성 확인
#   설명: set -e 때문에 locate.py가 실패하면 파이프라인 전체가 멈춘다. 트리를 못 읽을 만큼 깨진 메타데이터를 여기서 잡는다.
#   관련: scripts/locate.py
