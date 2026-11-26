# -*- coding: utf-8 -*-
# ---
# title: _init_paths
# description: content_data·doctree·저장소 루트 경로 등록 및 통합 섹션형 .txt IR 우선 로더 헬퍼
# authors: [coralstay]
# license: AGPL-3.0-only
# status: draft
# created_date: '2026-11-06'
# updated_date: '2026-11-22'
# ---
"""
scripts/_init_paths.py
content_data, doctree 및 프로젝트 루트 경로를 sys.path에 등록하고 `.txt` IR 우선 데이터 로더를 제공합니다.
"""
import importlib
import os
import sys
from pathlib import Path

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONTENT_DATA_DIR = os.path.join(REPO_ROOT, "content_data")
DOCTREE_SRC = os.path.abspath(os.path.join(REPO_ROOT, "..", "doctree", "src"))

for _p in (CONTENT_DATA_DIR, REPO_ROOT, DOCTREE_SRC):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

from doctree.pipeline.section_ir import discover_data_files, load_raw_items  # noqa: E402


def load_module_items(mod_name: str) -> list:
    """모듈 경로(`pkg.submod`)에 대응하는 `.txt` IR 우선(`.py` 폴백) 항목 리스트를 반환한다."""
    txt_path = Path(CONTENT_DATA_DIR).joinpath(*mod_name.split(".")).with_suffix(".txt")
    if txt_path.is_file():
        return load_raw_items(txt_path)
    py_path = txt_path.with_suffix(".py")
    if py_path.is_file():
        return load_raw_items(py_path)
    try:
        mod = importlib.import_module(mod_name)
    except ModuleNotFoundError:
        return []
    return list(getattr(mod, "ITEMS", []))
