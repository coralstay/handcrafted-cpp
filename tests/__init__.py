# ---
# title: tests/__init__.py
# description: handcrafted-cpp 스크립트 품질 검증 테스트 패키지 진입점
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-12-12'
# updated_date: '2026-12-12'
# ---
# [왜] unittest 기본 탐색(python3 -B -m unittest)과 pytest 양쪽에서 tests 패키지 모듈을
#   순환 임포트 없이 일관되게 해석하고 단일 공유 하니스(script_test_harness)를 재사용하기 위해 필요하다.
#   출처: 『리팩터링 2판』 Ch.6(모듈 추출), 『소프트웨어 아키텍처 The Hard Parts』,
#   『만들면서 배우는 클린아키텍처』, 『읽기 쉬운 코드』 Ch.2, 『Code Complete 2』 Ch.5,
#   POSIX.1-2024, Google Shell Style Guide, ISO/IEC 25010:2023.
# [동작] tests 디렉토리를 표준 Python 패키지로 선언하며 런타임 부작용이 없다.
# [확인] python3 -B -m unittest, pytest -p no:cacheprovider, arch-fitness.py --strict tests,
#   source-header lint --strict scripts tests 통과.
# [한계] 패키지 마커 파일이므로 실행 로직을 포함하지 않는다.
"""Test package for handcrafted-cpp canonical shell script verification."""

# ruff: noqa: ERA001
