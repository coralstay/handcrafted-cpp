#!/usr/bin/env bash
# ---
# title: linux_run
# description: 리눅스 트랙 C/C++17 예제와 셸 스크립트를 로컬 또는 Docker 컨테이너에서 빌드·실행
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-06'
# updated_date: '2026-11-06'
# ---
# ==============================================================================
# handcrafted-cpp Linux Track Runner
# 리눅스 시스템 프로그래밍(C/C++17) 및 셸 자동화 스크립트를 빌드/실행한다.
#
# 사용법:
#   ./scripts/linux_run.sh practice/linux/01_tlpi_system_programming/01_file_io/01_copy_file_lowlevel
#   ./scripts/linux_run.sh practice/linux/02_cli_and_shell_automation/01_pipeline_and_filters/01_pipes_stdin_stdout
#   ./scripts/linux_run.sh --docker <경로>   # Docker Linux 컨테이너 환경에서 강제 실행
# ==============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

use_docker=false
if [ "${1:-}" = "--docker" ]; then  # ---- 1
  use_docker=true
  shift
fi

if [ "$#" -lt 1 ]; then
  echo "사용법: $0 [--docker] <폴더경로 또는 파일경로> [실행시 넘길 인자...]" >&2
  exit 1
fi

target="$1"
shift || true

# practice/ 접두사 보정
if [ ! -e "$target" ] && [ -e "practice/$target" ]; then
  target="practice/$target"
fi

if [ -d "$target" ]; then
  if [ -f "$target/main.cpp" ]; then
    src="$target/main.cpp"
    mode="cpp"
  elif [ -f "$target/script.sh" ]; then
    src="$target/script.sh"
    mode="sh"
  else
    echo "실행 가능한 main.cpp 또는 script.sh 가 없습니다: $target" >&2
    exit 1
  fi
else
  src="$target"
  if [[ "$src" == *.sh ]]; then
    mode="sh"
  else
    mode="cpp"
  fi
fi

# 1. Shell Script 실행 모드
if [ "$mode" = "sh" ]; then
  echo "=== [Bash Script Execution] $src ==="
  bash "$src" "$@"
  exit 0
fi

# 2. C++17 시스템 프로그래밍 실행 모드
# Docker 강제 실행 요청이거나 리눅스 전용 헤더(<sys/epoll.h> 등)가 감지되고 Docker 데몬이 실행 중인 경우
need_linux_kernel=false
if grep -qE "sys/epoll\.h|sys/inotify\.h|sys/eventfd\.h|sys/timerfd\.h|sys/signalfd\.h" "$src" 2>/dev/null; then  # ---- 2
  need_linux_kernel=true
fi

if [ "$use_docker" = true ] || [ "$need_linux_kernel" = true ]; then
  if docker info >/dev/null 2>&1; then
    echo "=== [Docker Linux Container Run] $src ==="
    docker run --rm -v "$(pwd):/workspace" -w /workspace gcc:12 bash -c \
      "g++ -std=c++17 -O2 -Wall -Wextra -pthread '$src' -o /tmp/linux_app && /tmp/linux_app $*"  # ---- 3
    exit 0
  elif [ "$use_docker" = true ]; then
    echo "[오류] Docker 데몬이 실행 중이지 않습니다. Docker Desktop을 실행하거나 일반 모드로 실행하세요." >&2
    exit 1
  else
    echo "[안내] 리눅스 전용 커널 API가 포함되어 있으나 호스트 macOS 호환 모드로 컴파일합니다 (Docker 실행 시 순정 리눅스 커널 위에서 동작)."
  fi
fi

# 호스트 macOS 네이티브 빌드 & 실행
out_dir="$(mktemp -d)"
out="$out_dir/a.out"
trap 'rm -rf "$out_dir"' EXIT  # ---- 4

echo "=== [Native Host Run (-std=c++17)] $src ==="
./scripts/cxx_wrapper.sh g++ -std=c++17 -O1 -Wall -Wextra -Wno-unused-parameter -Wno-unused-variable -pthread "$src" -o "$out"  # ---- 5
"$out" "$@"

# ======== 노트 ========
# 1 --docker는 첫 인자일 때만 인식
#   설명: 플래그를 첫 위치에서만 떼어 내야 나머지 인자($@)가 경로와 프로그램 인자로 그대로 남는다.
# 2 리눅스 전용 헤더 감지
#   설명: epoll·inotify·eventfd·timerfd·signalfd 헤더는 macOS에 없다. 소스에서 이 헤더를 찾으면
#         Docker 리눅스 컨테이너로 돌릴 필요가 있다고 판단한다.
#   개념: 리눅스 전용 커널 API
# 3 컨테이너 안 컴파일·실행
#   설명: 저장소를 /workspace로 마운트하고 gcc:12 이미지 안에서 컴파일과 실행을 한 번에 한다.
#         &&로 이어 컴파일이 실패하면 실행하지 않는다. 호스트 쪽은 건드리지 않으므로 --rm으로 컨테이너만 버린다.
# 4 임시 폴더 정리 트랩
#   설명: 호스트 네이티브 빌드 결과(a.out)를 mktemp 폴더에 두므로 어떤 경로로 끝나든 EXIT에서 지운다.
# 5 호스트 네이티브 컴파일
#   설명: Docker가 없거나 필요 없을 때의 호환 모드다. cxx_wrapper.sh를 거쳐 snippet 태그를 무력화한다.
#   관련: scripts/cxx_wrapper.sh
