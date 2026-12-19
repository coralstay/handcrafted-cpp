---
title: docs-references
description: handcrafted-cpp 코퍼스 도서·연동 오픈소스 패키지·스크립트 및 테스트 적용 표준 출처
authors: [coralstay, ai-antigravity]
license: AGPL-3.0-only
status: draft
created_date: '2026-12-19'
updated_date: '2026-12-19'
---

# 참고 자료 및 출처

<!-- [왜] 수련 트랙의 원서 코퍼스·오픈소스 참조 버전·셸 및 테스트 품질 게이트가 의존하는 외부 규격의 단일 출처 정본이 필요하다. -->
<!-- [동작] .opensource/MANIFEST.json, .tool-versions, tests/test_architectural_fitness.py, scripts/help.sh에 명시된 출처를 분류해 기록한다. -->
<!-- [확인] ~/githubs/bin/docsync check . --strict 및 ~/githubs/bin/source-header lint --strict 실행으로 상대 링크·표·머리말을 검증한다. -->
<!-- [한계] 상류 저장소와 외부 표준 문서의 원격 가용성은 오프라인 환경에서 검사하지 않으며, .opensource 심볼릭 링크 대상은 저장소 외부 중앙 캐시에 위치한다. -->

## 1. 연동 외부 오픈소스 패키지 (7종)

[`.opensource/MANIFEST.json`](../.opensource/MANIFEST.json)에 선언된 30종 도서 바인딩 대상 오픈소스 패키지 목록입니다.

| 패키지 | 핀 버전 | 로컬 심볼릭 경로 | 상류 출처 |
| :--- | :--- | :--- | :--- |
| **`linux`** | `v6.12.6` | `.opensource/linux` | https://kernel.org/ |
| **`man-pages`** | `man-pages-6.9.1` | `.opensource/man-pages` | https://www.kernel.org/doc/man-pages/ |
| **`libbpf`** | `v1.5.0` | `.opensource/libbpf` | https://github.com/libbpf/libbpf |
| **`bcc`** | `v0.31.0` | `.opensource/bcc` | https://github.com/iovisor/bcc |
| **`bpftrace`** | `v0.22.1` | `.opensource/bpftrace` | https://github.com/bpftrace/bpftrace |
| **`googletest`** | `v1.15.2` | `.opensource/googletest` | https://github.com/google/googletest |
| **`git`** | `v2.48.1` | `.opensource/git` | https://github.com/git/git |

## 2. 원서 코퍼스 및 부록 소스

- **코퍼스 규모**: [`.opensource/MANIFEST.json`](../.opensource/MANIFEST.json) 기준 30종 도서 (`C`/`C++20·23`, 리눅스 시스템 프로그래밍, 알고리즘·자료구조, `eBPF`·성능 분석, 명령줄·편집기·버전 관리). 저작권 보호를 위해 `contents/` 및 `content_data/`는 [`.gitignore`](../.gitignore)로 격리합니다.
- **도서 부록 소스**: `.book-sources/` 심볼릭 링크(`ostep-code`, `tlpi-dist`)를 통해 실습 참고 소스를 연결합니다.
- **도구 버전 선언**: [`.tool-versions`](../.tool-versions) (`python 3.14.11`, `@oss cpp googletest v1.15.2`) 및 [`.doctree-track.yaml`](../.doctree-track.yaml) (`clang++ -std=c++20 -fsyntax-only`)을 따릅니다.

## 3. 스크립트 · 테스트 적용 공학 표준

[`scripts/help.sh`](../scripts/help.sh)와 [`tests/test_architectural_fitness.py`](../tests/test_architectural_fitness.py)에 명시된 준거 표준입니다.

| 영역 | 적용 표준 · 규격 |
| :--- | :--- |
| **셸 스크립트 · CLI 계약** | `POSIX.1-2024` (`set -euo pipefail`), `Google Shell Style Guide`, `clig.dev`, `no-color.org` |
| **Python · 코드 품질** | `PEP 8`, `PEP 257`, `PEP 618` (`ruff` `B905` · `D100`~`D107`), `ISO/IEC 25010:2023` |
| **아키텍처 · 테스트** | `arch-fitness` (`FF-01`~`FF-07`), `cli-audit`, `source-header`, `shellcheck -S style` |
| **문서일치 규격** | `docsync` v2 (`learning_track`, [`.docsync.json`](../.docsync.json)) |
