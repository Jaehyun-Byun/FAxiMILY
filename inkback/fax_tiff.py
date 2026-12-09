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
    """답장을 1비트 흑백 Group 4 TIFF로 저장합니다 (1장 초과 시 여러 페이지 TIFF로 분할)."""
    if text is None:
        text = reply_jpg._read_composed_text(run_dir)
    if not text.strip():
        raise ValueError("팩스로 저장할 답장 내용이 비어 있다")

    return save_pages(run_dir, render_pages(text), filename=filename)


def save_pages(run_dir: Path, pages: list[Image.Image], *, filename: str = FILENAME) -> Path:
    """이미 그린 페이지들을 1비트 흑백 Group 4 TIFF 한 파일로 저장합니다 (8단계 손글씨 렌더가 손글씨 페이지와 사진 페이지를 넘깁니다)."""
    if not pages:
        raise ValueError("팩스로 저장할 페이지가 없다")
    out_path = Path(run_dir) / filename
    first_page, *remaining_pages = [page.convert("1") for page in pages]
    save_kwargs = {"format": "TIFF", "compression": "group4", "dpi": DPI}
    if remaining_pages:
        first_page.save(out_path, save_all=True, append_images=remaining_pages, **save_kwargs)
    else:
        first_page.save(out_path, **save_kwargs)
    return out_path


def render(text: str, *, font_path: str | Path | None = None) -> Image.Image:
    """장식 없이 순백 배경과 검정 글자만 사용해 첫 페이지를 렌더링합니다."""
    return render_pages(text, font_path=font_path)[0]


def render_pages(text: str, *, font_path: str | Path | None = None) -> list[Image.Image]:
    """장식 없이 순백 배경과 검정 글자만 사용해 팩스 페이지 목록으로 렌더링합니다.

    기본적으로는 46~30pt 중 1페이지에 들어가는 가장 큰 글자를 고르고,
    30pt로도 1페이지를 넘으면 30pt 기준 여러 페이지로 안전하게 나눕니다.
    """
    max_width = PAGE_WIDTH - MARGIN_X * 2
    usable_height = PAGE_HEIGHT - MARGIN_TOP - MARGIN_BOTTOM
    selected = None
    fallback = None
    for font_size in FONT_SIZES:
        font = reply_jpg._load_font(font_size, font_path=font_path)
        line_height = round(font_size * 1.55)
        rows = reply_jpg._layout_rows(text, font, max_width)
        fallback = (font, line_height, rows)
        if len(rows) * line_height <= usable_height:
            selected = fallback
            break

    font, line_height, rows = selected or fallback
    rows_per_page = max(1, usable_height // line_height)
    chunks: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    for row in rows:
        if not current and row[0] == "blank":
            continue
        current.append(row)
        if len(current) >= rows_per_page:
            chunks.append(current)
            current = []
    if current or not chunks:
        chunks.append(current)

    ascent = reply_jpg._font_ascent(font)
    text_offset = max(0, line_height - ascent - 10)
    return [_render_page(chunk, font, line_height, text_offset) for chunk in chunks]


def _render_page(
    rows: list[tuple[str, str]],
    font,
    line_height: int,
    text_offset: int,
) -> Image.Image:
    image = Image.new("L", (PAGE_WIDTH, PAGE_HEIGHT), 255)
    draw = ImageDraw.Draw(image)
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
