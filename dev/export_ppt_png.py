# -*- coding: utf-8 -*-
"""把 pptx 导出为逐页 PNG，便于检查排版（仅用于自检，不交付）"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import win32com.client

BASE = Path(__file__).resolve().parent.parent
PPTX = BASE / "食安慧眼-答辩PPT.pptx"
OUT = Path(tempfile.gettempdir()) / "ppt_preview"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app = win32com.client.Dispatch("PowerPoint.Application")
    pres = app.Presentations.Open(str(PPTX), WithWindow=False)
    for i, slide in enumerate(pres.Slides, 1):
        slide.Export(str(OUT / f"s{i:02d}.png"), "PNG", 1600, 900)
    pres.Close()
    app.Quit()
    print("导出", len(list(OUT.glob("s*.png"))), "页 ->", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
