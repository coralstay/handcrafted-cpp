#!/usr/bin/env bash
# ---
# title: snippets
# description: 스니펫 검색을 doctree에 넘기고 없으면 grep으로 대신하는 셸 진입점
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-06'
# updated_date: '2026-11-06'
# ---
# 프로젝트 내 핵심 코드 스니펫([[snippet]] / @snippet) 검색·검증·추출기
set -euo pipefail
if command -v doctree >/dev/null 2>&1; then
  exec doctree snippet "$@"
fi
query="${1:-@snippet}"
grep -rn "$query" practice tips 2>/dev/null || true
