"""Inkback 답장을 빠르고 선명하게 전송할 팩스 전용 TIFF로 렌더링합니다."""

from pathlib import Path

from PIL import Image, ImageDraw

import reply_jpg

FILENAME = "fax_out.tiff"

# 표준 팩스 A4 폭(204 dpi)과 세로 해상도(196 dpi)에 맞춘 한 페이지.
PAGE_WIDTH = 1728
PAGE_HEIGHT = 2292
DPI = (204, 196)
MARGIN_X = 150
MARGIN_TOP = 130
MARGIN_BOTTOM = 130
FONT_SIZES = (46, 42, 38, 34, 30)


def save(run_dir: Path, text: str | None = None, *, filename: str = FILENAME) -> Path:
    """답장을 1비트 흑백 Group 4 TIFF로 저장합니다."""
    if text is None:
        text = reply_jpg._read_composed_text(run_dir)
    if not text.strip():
        raise ValueError("팩스로 저장할 답장 내용이 비어 있다")

    image = render(text)
    out_path = Path(run_dir) / filename
    image.save(out_path, format="TIFF", compression="group4", dpi=DPI)
    return out_path


def render(text: str, *, font_path: str | Path | None = None) -> Image.Image:
    """장식 없이 순백 배경과 검정 글자만 사용해 한 페이지로 렌더링합니다."""
    max_width = PAGE_WIDTH - MARGIN_X * 2
    selected = None
    for font_size in FONT_SIZES:
        font = reply_jpg._load_font(font_size, font_path=font_path)
        line_height = round(font_size * 1.55)
        rows = reply_jpg._layout_rows(text, font, max_width)
        if len(rows) * line_height <= PAGE_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM:
            selected = (font, line_height, rows)
            break
    if selected is None:
        raise ValueError("답장이 팩스 한 페이지에 들어가지 않습니다. 답변 분량을 줄여 주세요.")

    font, line_height, rows = selected
    image = Image.new("L", (PAGE_WIDTH, PAGE_HEIGHT), 255)
    draw = ImageDraw.Draw(image)
    ascent = reply_jpg._font_ascent(font)
    text_offset = max(0, line_height - ascent - 10)

    y = MARGIN_TOP
    for kind, line in rows:
        if line:
            if kind == "sign":
                width = reply_jpg._measure(font, line)
                x = max(MARGIN_X, PAGE_WIDTH - MARGIN_X - width)
            else:
                x = MARGIN_X
            draw.text((x, y + text_offset), line, font=font, fill=0)
        y += line_height

    # 회색 안티앨리어싱을 제거해 팩스가 망점으로 바꾸지 않게 합니다.
    return image.point(lambda value: 0 if value < 180 else 255, mode="1")
