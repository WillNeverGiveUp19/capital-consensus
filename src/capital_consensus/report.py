# -*- coding: utf-8 -*-
"""日报落盘：把 Markdown 写到本地 reports/ 目录。"""

from __future__ import annotations

from pathlib import Path

from . import config


def save(date: str, text: str, directory: Path | None = None,
         suffix: str = "") -> Path:
    """保存日报为 `<reports>/<date><suffix>.md`，返回文件路径。"""
    target_dir = Path(directory or config.REPORT_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / f"{date}{suffix}.md"
    path.write_text(text, encoding="utf-8")
    return path
