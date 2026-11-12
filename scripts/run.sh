#!/usr/bin/env bash
# ---
# title: run
# description: 실습 main.cpp 하나를 CMake 재구성 없이 직접 컴파일해 즉시 실행
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-06'
# updated_date: '2026-11-06'
# ---
# 연습 파일(main.cpp) 하나를 빠르게 컴파일 + 실행한다. (CMake 재구성 없이 즉시 실행)
# GoogleTest(test.cpp)를 빌드/실행하려면 scripts/test.sh 를 쓰세요.
#
# 사용법:
#   ./scripts/run.sh practice/stone-lecture/01_문법_STL/01_기본/01_예제로_이해하는_Cpp
#   ./scripts/run.sh practice/c-and-cpp/08_prof_cpp/01_a_crash_course_in_c_and_the_standard_library/01_example_01_helloworld
set -euo pipefail

if [ "$#" -lt 1 ]; then
  echo "사용법: $0 <폴더경로 또는 main.cpp 경로> [실행시 넘길 인자...]" >&2
  exit 1
fi

target="$1"
shift

# practice/ 접두사를 생략하고 입력해도 자동으로 찾도록 보정
if [ ! -e "$target" ] && [ -e "practice/$target" ]; then  # ---- 1
  target="practice/$target"
fi

if [ -d "$target" ]; then
  src="$target/main.cpp"
  # Also compile any helper .cpp/.c files in the folder (excluding test.cpp and files with main)
  helpers=()
  for f in "$target"/*.cpp "$target"/*.c; do
    [ -f "$f" ] || continue
    base="$(basename "$f")"
    if [ "$base" != "main.cpp" ] && [ "$base" != "test.cpp" ] && [ "$base" != "main.c" ]; then
      if ! grep -Eq 'int\s+main\s*\(' "$f" 2>/dev/null; then  # ---- 2
        helpers+=("-x" "c++" "$f")
      fi
    fi
  done
  sources=("$src" ${helpers[@]+"${helpers[@]}"})  # ---- 3
else
  src="$target"
  sources=("$target")
fi

if [ ! -f "$src" ]; then
  echo "파일을 찾을 수 없습니다: $src" >&2
  exit 1
fi

cxx_std="${CXX_STD:-c++20}"
if grep -qE "(<print>|std::println)" "$src" 2>/dev/null; then  # ---- 4
  cxx_std="c++23"
fi

out_dir="$(mktemp -d)"
out="$out_dir/a.out"

script_dir="$(cd "$(dirname "$0")" && pwd)"
"$script_dir/cxx_wrapper.sh" g++ -std="$cxx_std" -O2 -Wall -Wno-attributes "${sources[@]}" -o "$out"  # ---- 5

if [ -d "$target" ]; then
  (cd "$target" && "$out" "$@")
else
  (cd "$(dirname "$target")" && "$out" "$@")
fi

# ======== 노트 ========
# 1 practice/ 접두사 보정
#   설명: 폴더 이름만 쳐도 되도록 입력 경로가 없을 때 practice/를 붙여 다시 찾는다. 실제로 있는 경로는 건드리지 않는다.
# 2 보조 소스 판별
#   설명: 폴더에 main.cpp 외 .cpp/.c가 있으면 같이 컴파일하되, 자체 main()이 있는 파일은 제외한다.
#         main이 두 개가 되면 링크 오류가 나기 때문이다. test.cpp와 main.c도 이름으로 제외한다.
#   관련: scripts/test.sh
# 3 빈 배열 안전 확장
#   설명: ${helpers[@]+"..."} 형태는 macOS 기본 bash 3.2에서 set -u일 때 빈 배열이 unbound variable 오류를 내는 문제를 피한다.
#   개념: set -u, 빈 배열 확장
# 4 C++23 자동 선택
#   설명: 기본은 CXX_STD(없으면 c++20)지만 <print>/std::println을 쓰는 소스만 c++23으로 올린다.
# 5 컴파일러 래퍼 경유
#   설명: g++를 직접 부르지 않고 cxx_wrapper.sh를 거쳐 snippet 태그가 있어도 컴파일되게 한다. 결과는 임시 폴더의 a.out이다.
#   관련: scripts/cxx_wrapper.sh
