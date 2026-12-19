---
title: handcrafted-cpp
description: C/C++20·23·리눅스 시스템·알고리즘·성능 분석 원서 코퍼스 수련 트랙 저장소 대문
authors: [coralstay, ai-antigravity]
license: AGPL-3.0-only
status: draft
created_date: '2026-12-19'
updated_date: '2026-12-19'
---

# handcrafted-cpp

<!-- [왜] 30종 원서 코퍼스와 6종 실습 스크립트·8종 테스트 스위트를 단일 트랙 대문과 v2 learning_track 문서 규격으로 정리해야 한다. -->
<!-- [동작] learning_track 5단 요약, 핵심 디렉터리 표, 저장소 트리, 실행·테스트 빠른 시작, 문서 지도, 적용 경계·라이선스를 제공한다. -->
<!-- [확인] ~/githubs/bin/docsync sync . && ~/githubs/bin/docsync check . --strict 및 source-header lint --strict로 검증한다. -->
<!-- [한계] 저작권 격리 대상인 contents/, content_data/, practice/ 생성 산출물 내부 항목 수는 본 문에 하드코딩하지 않는다. -->

- **소개**: 모던 `C`/`C++20·23`, 리눅스 시스템 프로그래밍, 알고리즘·자료구조, 저수준 성능 분석 원서 코퍼스를 직접 구현하고 단위 테스트로 검증하는 수련 과제(Kata)로 전환해 축적하는 [`freeride`](https://github.com/coralstay/freeride) 핸드크래프트 트랙 저장소입니다.
- **실측 · 특징**: 원서 코퍼스 30종([`.opensource/MANIFEST.json`](.opensource/MANIFEST.json)), 연동 오픈소스 7종(`linux v6.12.6`, `man-pages man-pages-6.9.1`, `libbpf v1.5.0`, `bcc v0.31.0`, `bpftrace v0.22.1`, `googletest v1.15.2`, `git v2.48.1`), 실습 스크립트 6종, 테스트 모듈 8종을 유지하며, 도서 원문과 `practice/` 생성 산출물은 `.gitignore`로 격리합니다.
- **트랙 · 실습 실행**: [`PRACTICE_GUIDE.md`](PRACTICE_GUIDE.md) · [`scripts/help.sh`](scripts/help.sh) · [`scripts/run.sh`](scripts/run.sh) · [`scripts/test.sh`](scripts/test.sh) · [`scripts/reset.sh`](scripts/reset.sh)
- **규격 · 문서 지도**: [트랙·미러링 규격 (`PROJECT_STRUCTURE.md`)](PROJECT_STRUCTURE.md) · [전체 문서 색인 (`docs/README.md`)](docs/README.md) · [트랙 설정 (`.doctree-track.yaml`)](.doctree-track.yaml)
- **검증 · 출처**: [문서일치 검증 리포트 (`VERIFICATION.md`)](docs/docsync/VERIFICATION.md) · [참고 도서·오픈소스 출처 (`docs/references.md`)](docs/references.md) · [오픈소스 매니페스트 (`.opensource/MANIFEST.json`)](.opensource/MANIFEST.json)

---

## 1. 핵심 구조

본 저장소는 `doctree scaffold handcrafted` 규격에 따라 원서 전사·중간 표현·실습 패키지·실행 도구를 1:1 계층으로 분리합니다.

| 구성 요소 | 역할 | 추적 · 격리 정책 |
| :--- | :--- | :--- |
| **`contents/`** | 원본 도서 PDF(`doctree pull`) 및 단계별 전처리 정본(`page_NNNN.ocr.txt` -> `vlm.txt` -> `md`) | `.gitignore` 격리 |
| **`content_data/`** | `contents/<도서명>/` 1:1 미러링 페이지별 텍스트 IR, 크롭 이미지(`.png`), 도식(`.svg`), `index.json` | `.gitignore` 격리 |
| **`practice/`** | `practice/<도서명>/<장>/<절>/` 계층 읽기 전용 가이드(`README.md`, `PITFALLS.md`, `.skeleton/`)와 실습 코드(`main.*`, `test.*`) | `README.md`·`assets/`·`.skeleton/` 격리 |
| **`scripts/`** | 실습 실행(`run.sh`), 테스트(`test.sh`), 복원(`reset.sh`), 역추적(`locate.sh`), 스니펫(`snippets.sh`), 도움말(`help.sh`) | Git 추적 |
| **`tips/`** | `@snippet` 마커 기반 스니펫 레지스트리(`snippets_registry.json`), 대시보드(`snippets.md`), 포스트(`posts/`) | Git 추적 |
| **`.opensource/` · `.book-sources/`** | 연동 오픈소스 7종 및 도서 부록(`ostep-code`, `tlpi-dist`) 심볼릭 링크 · 바인딩 매니페스트 | `.book-sources/` 격리 |
| **`tests/`** | 스크립트 멱등성·속성·동시성·변이·아키텍처 피트니스 검증 스위트 8종 | Git 추적 |

---

## 2. 저장소 구조

```text
handcrafted-cpp/
├── .book-sources/                 # 도서 부록 소스 심볼릭 링크 (ostep-code, tlpi-dist)
├── .opensource/                   # MANIFEST.json, BOOK_OSS_MAP.json 및 오픈소스 7종 심볼릭 링크
├── content_data/                  # contents/ 1:1 미러링 페이지별 텍스트 IR 및 에셋
├── contents/                      # 원서 코퍼스 PDF 및 OCR/VLM 전처리 산출물 (30종)
├── docs/                          # 전체 문서 색인(README.md), 참고 출처(references.md), docsync/
├── practice/                      # <도서명>/<장>/<절>/ 수련 과제 및 단위 테스트
├── scripts/                       # run.sh, test.sh, reset.sh, locate.sh, snippets.sh, help.sh
├── tests/                         # 스크립트 계약·안전성·아키텍처 피트니스 테스트 8종
├── tips/                          # 스니펫 레지스트리, 대시보드, 포스트 초안
├── PRACTICE_GUIDE.md              # 6단계 실습·검증 루프 가이드
├── PROJECT_STRUCTURE.md           # doctree scaffold handcrafted 디렉터리 규격
├── .doctree-track.yaml            # cpp/c/bash 언어 및 clang++ -std=c++20 검사 설정
└── .docsync.json                  # docsync v2 (learning_track) 매니페스트
```

---

## 3. 빠른 시작

```bash
./scripts/help.sh                                   # 전체 실습 명령어 치트시트 출력
./scripts/locate.sh <키워드_또는_경로>               # 원문 도서·장·절 위치 역추적
./scripts/run.sh practice/<도서명>/<장>/<절>          # 실습 코드(main.*) 컴파일 및 실행
./scripts/test.sh practice/<도서명>/<장>/<절>         # 단위 테스트(test.*) 검증
./scripts/reset.sh practice/<도서명>/<장>/<절>        # .skeleton/ 기준 초기 상태 복원
./scripts/snippets.sh                               # 핵심 스니펫 조회 및 검증
python3 -m unittest discover -s tests               # 스크립트·아키텍처 피트니스 테스트 실행
```

---

## 4. 문서 지도

| 문서 | 경로 | 내용 |
| :--- | :--- | :--- |
| **트랙 · 미러링 규격** | [`PROJECT_STRUCTURE.md`](PROJECT_STRUCTURE.md) | 6대 표준 디렉터리 역할과 `doctree scaffold handcrafted` 규격 |
| **실습 진행 안내** | [`PRACTICE_GUIDE.md`](PRACTICE_GUIDE.md) | 실행·단위 테스트·초기화·함정 점검·역추적·스니펫 6단계 명령 |
| **전체 문서 색인** | [`docs/README.md`](docs/README.md) | 루트 문서·설정·매니페스트·`docsync` 산출물 통합 색인 |
| **참고 자료 및 출처** | [`docs/references.md`](docs/references.md) | 연동 오픈소스 7종, 코퍼스 30종, 셸·Python 공학 표준 출처 |
| **문서일치 검증 리포트** | [`docs/docsync/VERIFICATION.md`](docs/docsync/VERIFICATION.md) | `docsync` v2 기계 검증 요약 리포트 |
| **트랙 언어 · 컴파일 설정** | [`.doctree-track.yaml`](.doctree-track.yaml) | 대상 언어(`cpp`, `c`, `bash`) 및 구문 검사기(`clang++ -std=c++20`) |
| **오픈소스 매니페스트** | [`.opensource/MANIFEST.json`](.opensource/MANIFEST.json) | 30종 도서별 7종 오픈소스 패키지 바인딩 상세 |
| **라이선스** | [`LICENSE`](LICENSE) | `GNU AFFERO GENERAL PUBLIC LICENSE` 버전 3 |

---

## 5. 적용 경계 및 라이선스

- **적용 경계**: 본 저장소는 [`freeride`](https://github.com/coralstay/freeride) 수련 트랙 계열에 속하며, 원본 도서 스냅샷·전사·스캐폴딩·검증 자동화는 [`doctree`](https://github.com/coralstay/doctree) 툴체인이 담당합니다. 저작권 보호와 저장소 경량화를 위해 교안·도서 원문(`contents/`), 중간 파싱 결과(`content_data/`), 부록 소스(`.book-sources/`), 생성된 실습 가이드·스켈레톤(`practice/**/README.md`, `assets/`, `.skeleton/`)은 [`.gitignore`](.gitignore)로 Git 추적에서 제외합니다.
- **라이선스**: 직접 작성한 스크립트·테스트·문서는 [`AGPL-3.0-only`](LICENSE)를 따릅니다.
