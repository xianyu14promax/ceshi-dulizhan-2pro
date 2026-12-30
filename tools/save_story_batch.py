"""下载内置图片编辑工具生成的 p18–p29 详情配图并压成统一规格（宽 1440、JPEG q84、progressive）。

用法：.venv/Scripts/python.exe tools/save_story_batch.py
"""
from __future__ import annotations

import io
import sys
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "static" / "images" / "story"

SOURCES = {
    "p18-scene": "https://aka.doubaocdn.com/s/ArBhxwz5kR",
    "p18-detail": "https://aka.doubaocdn.com/s/gKhdx64KEz",
    "p19-scene": "https://aka.doubaocdn.com/s/4CPYD4kRwo",
    "p19-detail": "https://aka.doubaocdn.com/s/mU3PVSZdTP",
    "p20-scene": "https://aka.doubaocdn.com/s/q06DXDzxxC",
    "p20-detail": "https://aka.doubaocdn.com/s/ZDG2RmZ0SI",
    "p21-scene": "https://aka.doubaocdn.com/s/BDc5EMZXHG",
    "p21-detail": "https://aka.doubaocdn.com/s/y0duHcNRaF",
    "p22-scene": "https://aka.doubaocdn.com/s/LzezOBU88w",
    "p22-detail": "https://aka.doubaocdn.com/s/xEcoyVaQCg",
    "p23-scene": "https://aka.doubaocdn.com/s/Xtmw2mQO1O",
    "p23-detail": "https://aka.doubaocdn.com/s/GuWoIYjxB9",
    "p24-scene": "https://aka.doubaocdn.com/s/Dk0Wum8fLr",
    "p24-detail": "https://aka.doubaocdn.com/s/nViAENVdua",
    "p25-scene": "https://aka.doubaocdn.com/s/4uUBUkXlki",
    "p25-detail": "https://aka.doubaocdn.com/s/tULs25wfwf",
    "p26-scene": "https://aka.doubaocdn.com/s/rjwXrUu12V",
    "p26-detail": "https://aka.doubaocdn.com/s/XgdJbncCTF",
    "p27-scene": "https://aka.doubaocdn.com/s/RNCmWjBxHD",
    "p27-detail": "https://aka.doubaocdn.com/s/sp3TzSojtd",
    "p28-scene": "https://aka.doubaocdn.com/s/SC3ifm5x6L",
    "p28-detail": "https://aka.doubaocdn.com/s/VL2GMBZToI",
    "p29-scene": "https://aka.doubaocdn.com/s/DQWvg2R65D",
    "p29-detail": "https://aka.doubaocdn.com/s/TX4ZVVVsbB",
}

TARGET_W = 1440


def save_one(name: str, url: str) -> str:
    dest = OUT_DIR / f"{name}.jpg"
    if dest.exists() and dest.stat().st_size > 40_000:
        return f"skip {name} ({dest.stat().st_size // 1024} KB)"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    if im.width != TARGET_W:
        h = round(im.height * TARGET_W / im.width)
        im = im.resize((TARGET_W, h), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=84, optimize=True, progressive=True)
    dest.write_bytes(buf.getvalue())
    return f"ok {name} {im.width}x{im.height} {len(buf.getvalue()) // 1024} KB"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    failed = []
    for name, url in SOURCES.items():
        try:
            print(save_one(name, url))
        except Exception as exc:  # noqa: BLE001
            failed.append(name)
            print(f"FAIL {name}: {exc}", file=sys.stderr)
    print(f"done: {len(SOURCES) - len(failed)}/{len(SOURCES)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())