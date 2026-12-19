---
title: docs-readme
description: handcrafted-cpp 저장소 문서 색인 및 docsync 검증 산출물 안내
authors: [coralstay, ai-antigravity]
license: AGPL-3.0-only
status: draft
created_date: '2026-12-19'
updated_date: '2026-12-19'
---

# handcrafted-cpp 전체 문서 색인

<!-- [왜] 학습 트랙 규격·실습 가이드·참고 출처·문서일치 검증 산출물이 저장소 루트와 docs/ 아래에 나뉘어 있어 단일 탐색 색인이 필요하다. -->
<!-- [동작] 루트 문서(README, PROJECT_STRUCTURE, PRACTICE_GUIDE), 트랙 설정, 오픈소스 매니페스트, docs/docsync 산출물을 표로 연결한다. -->
<!-- [확인] ~/githubs/bin/docsync check . --strict 및 ~/githubs/bin/source-header lint --strict 실행으로 상대 링크·표·머리말을 검증한다. -->
<!-- [한계] .gitignore 격리 대상인 contents/, content_data/, practice/ 하위 개별 문서는 본 색인에 포함하지 않는다. -->

## 1. 트랙 규격 및 가이드 문서

| 구분 | 경로 | 역할 |
| :--- | :--- | :--- |
| **트랙 대문** | [`README.md`](../README.md) | 5단 요약, 핵심 구조, 빠른 시작, 문서 지도 |
| **디렉터리 · 미러링 규격** | [`PROJECT_STRUCTURE.md`](../PROJECT_STRUCTURE.md) | `doctree scaffold handcrafted` 기준 6대 디렉터리 및 1:1 미러링 규격 |
| **실습 진행 안내** | [`PRACTICE_GUIDE.md`](../PRACTICE_GUIDE.md) | 실행·단위 테스트·초기화·함정 점검·역추적·스니펫 6단계 안내 |
| **참고 도서 · 오픈소스 출처** | [`docs/references.md`](references.md) | 코퍼스 30종, 연동 오픈소스 7종, 적용 공학 표준 목록 |

## 2. 설정 · 매니페스트 · 검증 산출물

| 구분 | 경로 | 역할 |
| :--- | :--- | :--- |
| **트랙 언어 · 컴파일 설정** | [`.doctree-track.yaml`](../.doctree-track.yaml) | `target_lang: cpp`, `content_langs: [cpp, c, bash]`, `clang++ -std=c++20 -fsyntax-only` |
| **오픈소스 바인딩 매니페스트** | [`.opensource/MANIFEST.json`](../.opensource/MANIFEST.json) | 30종 도서와 7종 외부 오픈소스 패키지 버전·상류 저장소 매핑 |
| **문서일치 매니페스트** | [`.docsync.json`](../.docsync.json) | `docsync` v2 (`learning_track`) 선언적 문서 역할 및 포맷 규칙 |
| **검증 리포트** | [`docs/docsync/VERIFICATION.md`](docsync/VERIFICATION.md) | `docsync` 기계 검증 요약 리포트 |
| **사실 원장 · 증거** | [`docs/docsync/facts.v1.json`](docsync/facts.v1.json) · [`evidence.v1.json`](docsync/evidence.v1.json) | 결정론 사실 원장 및 `SHA-256` 해시 매니페스트 |
| **라이선스** | [`LICENSE`](../LICENSE) | `GNU AFFERO GENERAL PUBLIC LICENSE` 버전 3 (`AGPL-3.0-only`) |
