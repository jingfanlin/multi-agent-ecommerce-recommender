"""把真实运行输出渲染成终端风格的 PNG,用于 README 展示。

开发辅助脚本,不属于运行时依赖。需要额外安装 Pillow:
    pip install Pillow

用法:
    python docs/make_screenshots.py
"""

import io
import subprocess
import sys
import unicodedata
from contextlib import redirect_stdout
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

OUT_DIR = Path(__file__).parent / "screenshots"

# 与 docs/index.html 深色主题同一套配色
BG = (14, 23, 39)
CHROME = (22, 34, 58)
FG = (231, 236, 245)
MUTED = (132, 151, 181)
GOLD = (217, 164, 78)
RED = (232, 119, 106)
GREEN = (98, 184, 150)
BLUE = (138, 168, 204)

FONT_PATH = r"C:\Windows\Fonts\simsun.ttc"
FONT_INDEX = 1  # NSimSun:等宽,Latin 半角 / CJK 全角,适合渲染终端
FONT_SIZE = 17
LINE_H = 26
PAD_X = 26
PAD_TOP = 52
PAD_BOTTOM = 22
DOT_COLORS = [(255, 95, 86), (255, 189, 46), (39, 201, 63)]


def load_font(size: int = FONT_SIZE) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONT_PATH, size, index=FONT_INDEX)
    except OSError:
        return ImageFont.load_default()


def line_color(line: str) -> tuple[int, int, int]:
    """按内容给行上色,模拟终端高亮。"""
    stripped = line.strip()
    if stripped.startswith("=" * 10):
        return (43, 59, 89)
    if stripped.startswith("【"):
        return GOLD
    if "[  high]" in line or "[错误]" in line:
        return RED
    if stripped.startswith("[提示]"):
        return BLUE
    if "passed" in line or stripped.startswith("已生成"):
        return GREEN
    if stripped.startswith("理由:") or stripped.startswith("- "):
        return MUTED
    return FG


def render(lines: list[str], out_path: Path, title: str) -> None:
    font = load_font()
    title_font = load_font(15)

    probe = Image.new("RGB", (10, 10))
    draw = ImageDraw.Draw(probe)
    width = 0
    for line in lines:
        w = draw.textlength(line, font=font)
        width = max(width, w)
    width = int(width) + PAD_X * 2
    height = PAD_TOP + LINE_H * len(lines) + PAD_BOTTOM

    img = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(img)

    # 窗口标题栏
    draw.rectangle([0, 0, width, 36], fill=CHROME)
    for i, color in enumerate(DOT_COLORS):
        cx = 18 + i * 18
        draw.ellipse([cx - 5, 13, cx + 5, 23], fill=color)
    tw = draw.textlength(title, font=title_font)
    draw.text(((width - tw) / 2, 10), title, font=title_font, fill=MUTED)

    y = PAD_TOP
    for line in lines:
        draw.text((PAD_X, y), line, font=font, fill=line_color(line))
        y += LINE_H

    img.save(out_path)
    print(f"已生成 {out_path.name}  ({width}x{height})")


def capture_run(argv: list[str]) -> list[str]:
    """在进程内跑一次 CLI,捕获终端渲染结果,避免管道编码问题。"""
    import main as cli

    buf = io.StringIO()
    old_argv = sys.argv
    sys.argv = ["main.py", *argv]
    try:
        with redirect_stdout(buf):
            cli.main()
    finally:
        sys.argv = old_argv
    return buf.getvalue().splitlines()


def capture_pytest() -> list[str]:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "tests/", "-q", "--no-header"],
        cwd=BASE_DIR,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    lines = [ln.rstrip() for ln in result.stdout.splitlines() if ln.strip()]
    return ["$ pytest tests/ -q", ""] + lines


def _char_width(ch: str) -> int:
    """NSimSun 下 CJK 与全角标点占两列,ASCII 占一列。"""
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def wrap(lines: list[str], max_cols: int = 96) -> list[str]:
    """按显示列宽折行,续行保持悬挂缩进,避免图片过宽。"""
    wrapped: list[str] = []
    for line in lines:
        if sum(_char_width(c) for c in line) <= max_cols:
            wrapped.append(line)
            continue

        indent = " " * (len(line) - len(line.lstrip()) + 2)
        budget = max_cols
        current = ""
        width = 0
        for ch in line:
            w = _char_width(ch)
            if width + w > budget:
                wrapped.append(current)
                current = indent + ch
                width = len(indent) + w
                budget = max_cols
            else:
                current += ch
                width += w
        if current.strip():
            wrapped.append(current)
    return wrapped


def trim(lines: list[str], limit: int) -> list[str]:
    """超长输出截断,避免图片过高。"""
    if len(lines) <= limit:
        return lines
    return lines[:limit] + ["", f"  ... 省略 {len(lines) - limit} 行"]


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    jobs = [
        (
            "consumer.png",
            "main.py --mode consumer --user-id U001",
            ["--mode", "consumer", "--user-id", "U001", "--no-save"],
            34,
        ),
        (
            "operator.png",
            "main.py --mode operator",
            ["--mode", "operator", "--no-save"],
            52,
        ),
    ]

    for filename, title, argv, limit in jobs:
        lines = trim(wrap(capture_run(argv)), limit)
        render(lines, OUT_DIR / filename, title)

    render(capture_pytest(), OUT_DIR / "tests.png", "pytest tests/ -q")


if __name__ == "__main__":
    main()
