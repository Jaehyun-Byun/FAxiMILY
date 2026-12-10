# (2026-12-06) 최종 답장 편지(compose 결과)를 편지지 모양의 JPG 이미지(reply.jpg)로 저장하는 모듈입니다.

"""
답장 JPG 저장

save(run_dir)           실행 폴더의 최종 답장을 reply.jpg로 저장한다
render(text)            편지 글(본문, 서명, P.S.)을 편지지 모양 PIL Image로 그린다

터미널 (이미 있는 실행 폴더를 JPG로 저장할 때, inkback 폴더에서):
  python reply_jpg.py out/runs/<실행 이름>

글꼴은 환경 변수 INKBACK_JPG_FONT로 바꿀 수 있다. 지정하지 않으면 컴퓨터에 깔린
한국어 손글씨/명조/고딕 글꼴(나눔바른펜, 나눔펜, KoPub바탕, 맑은 고딕 등)을 차례로 찾는다.
"""

import argparse
import io
import os
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import config

FILENAME = "reply.jpg"

# A4 비율 (약 150 DPI): 짧은 편지도 한 장 모양을 유지하고, 긴 편지는 세로로 자연스럽게 늘어난다
PAGE_WIDTH = 1240
MIN_PAGE_HEIGHT = 1754
MARGIN_X = 120
MARGIN_TOP = 140
MARGIN_BOTTOM = 140

FONT_SIZE = 34
LINE_HEIGHT = 54  # 줄 간격 (편지지 밑줄 간격과 맞춘다)

# 편지지 색: 화면에서 따뜻하게 보이고, 흑백 팩스로 바꿔도 글자가 또렷하다
PAPER_BG = (250, 246, 238)
BORDER_OUTER = (214, 204, 188)
BORDER_INNER = (232, 224, 210)
RULE_LINE = (228, 220, 204)
INK_COLOR = (38, 35, 31)
SIGN_COLOR = (55, 50, 44)
PS_COLOR = (58, 53, 47)

# compose()가 붙이는 서명 줄: "1990년, 스물다섯의 선영이가" 등
_SIGN_PATTERN = re.compile(r"^\d{1,4}년,\s*.+$")

# 컴퓨터에서 차례로 찾을 한국어 글꼴 (손글씨 -> 바탕/명조 -> 고딕)
_FONT_NAMES = (
    "NanumBarunpenR.ttf",
    "NanumPenScript-Regular.ttf",
    "KoPubBatangMedium.ttf",
    "HANBatang.ttf",
    "NotoSerifKR-VF.ttf",
    "NotoSerifCJKkr-Regular.otf",
    "malgun.ttf",
    "NanumGothic-Regular.ttf",
    "NotoSansKR-Regular.ttf",
    "NotoSansCJKkr-Regular.otf",
    "batang.ttc",
    "gulim.ttc",
    "AppleMyungjo.ttf",
    "AppleSDGothicNeo.ttc",
)


def save(run_dir: Path, text: str | None = None, *, filename: str = FILENAME) -> Path:
    """실행 폴더의 최종 답장 글을 JPG 이미지(기본 reply.jpg)로 저장하고 그 경로를 돌려준다."""
    if text is None:
        text = _read_composed_text(run_dir)
    if not text.strip():
        raise ValueError("JPG로 저장할 답장 내용이 비어 있다")
    image = render(text)
    out_path = Path(run_dir) / filename
    image.convert("L" if config.REPLY_COLOR != "color" else "RGB").save(out_path, format="JPEG", quality=95, subsampling=0)  # 기본 흑백 (2026-12-10)
    return out_path


def render(text: str, *, font_path: str | Path | None = None) -> Image.Image:
    """편지 글(본문, 서명, P.S.)을 편지지 모양의 RGB 이미지로 그린다."""
    font = _load_font(FONT_SIZE, font_path=font_path)
    max_width = PAGE_WIDTH - MARGIN_X * 2
    rows = _layout_rows(text, font, max_width)

    content_height = max(1, len(rows)) * LINE_HEIGHT
    page_height = max(MIN_PAGE_HEIGHT, MARGIN_TOP + content_height + MARGIN_BOTTOM)

    image = Image.new("RGB", (PAGE_WIDTH, page_height), PAPER_BG)
    draw = ImageDraw.Draw(image)
    _draw_paper(draw, page_height)

    ascent = _font_ascent(font)
    text_offset = max(0, LINE_HEIGHT - ascent - 12)

    y = MARGIN_TOP
    for kind, line in rows:
        if line:
            color = SIGN_COLOR if kind == "sign" else PS_COLOR if kind == "ps" else INK_COLOR
            if kind == "sign":
                line_width = _measure(font, line)
                x = max(MARGIN_X, PAGE_WIDTH - MARGIN_X - line_width)
            else:
                x = MARGIN_X
            draw.text((x, y + text_offset), line, font=font, fill=color)
        y += LINE_HEIGHT

    return image


def _read_composed_text(run_dir: Path) -> str:
    """reply.md가 있으면 그대로 읽고, 없으면 8단계 compose()로 편지 모양 글을 만든다."""
    reply_md = Path(run_dir) / "reply.md"
    if reply_md.is_file():
        return reply_md.read_text(encoding="utf-8")
    from steps import step8_render_handwriting

    return step8_render_handwriting.compose(Path(run_dir))


def _draw_paper(draw: ImageDraw.ImageDraw, page_height: int) -> None:
    """편지지 테두리와 줄(밑줄)을 그린다."""
    draw.rectangle((44, 44, PAGE_WIDTH - 45, page_height - 45), outline=BORDER_OUTER, width=2)
    draw.rectangle((56, 56, PAGE_WIDTH - 57, page_height - 57), outline=BORDER_INNER, width=1)

    rule_y = MARGIN_TOP + LINE_HEIGHT
    bottom_limit = page_height - MARGIN_BOTTOM + 8
    while rule_y <= bottom_limit:
        draw.line((MARGIN_X, rule_y, PAGE_WIDTH - MARGIN_X, rule_y), fill=RULE_LINE, width=1)
        rule_y += LINE_HEIGHT


def _layout_rows(text: str, font: ImageFont.ImageFont, max_width: int) -> list[tuple[str, str]]:
    """편지 글을 (종류, 한 줄) 목록으로 줄바꿈한다. 종류는 body | sign | ps | blank."""
    body_blocks, sign_block, ps_block = _split_parts(text)
    rows: list[tuple[str, str]] = []

    for index, block in enumerate(body_blocks):
        if index > 0:
            rows.append(("blank", ""))
        for raw_line in block.splitlines():
            for wrapped in _wrap_line(raw_line, font, max_width):
                rows.append(("body", wrapped))

    if sign_block:
        if rows:
            rows.append(("blank", ""))
        for raw_line in sign_block.splitlines():
            for wrapped in _wrap_line(raw_line, font, max_width):
                rows.append(("sign", wrapped))

    if ps_block:
        if rows:
            rows.append(("blank", ""))
        for raw_line in ps_block.splitlines():
            for wrapped in _wrap_line(raw_line, font, max_width):
                rows.append(("ps", wrapped))

    return rows


def _split_parts(text: str) -> tuple[list[str], str, str]:
    """편지 문단을 (본문 문단들, 서명, P.S.)로 나눈다."""
    normalized = text.replace("\r\n", "\n").strip()
    if not normalized:
        return [], "", ""
    blocks = [block.strip() for block in re.split(r"\n\s*\n", normalized) if block.strip()]
    ps_block = ""
    sign_block = ""

    if len(blocks) >= 2 and blocks[-1].startswith("P.S."):
        ps_block = blocks.pop()
    if len(blocks) >= 2 and "\n" not in blocks[-1] and _SIGN_PATTERN.fullmatch(blocks[-1]):
        sign_block = blocks.pop()

    return blocks, sign_block, ps_block


def _wrap_line(line: str, font: ImageFont.ImageFont, max_width: int) -> list[str]:
    """한 줄을 max_width 픽셀 안에 맞게 줄바꿈한다. 어절 단위로 나누고, 너무 긴 단어는 글자 단위로 나눈다."""
    stripped = line.rstrip()
    if not stripped:
        return [""]
    if _measure(font, stripped) <= max_width:
        return [stripped]

    wrapped: list[str] = []
    current = ""
    for word in stripped.split(" "):
        if not current:
            candidate = word
        else:
            candidate = f"{current} {word}"

        if _measure(font, candidate) <= max_width:
            current = candidate
            continue

        if current:
            wrapped.append(current)
            current = ""

        if _measure(font, word) <= max_width:
            current = word
        else:
            # 공백 없는 긴 문자열은 글자 단위로 자른다
            chunk = ""
            for ch in word:
                if chunk and _measure(font, chunk + ch) > max_width:
                    wrapped.append(chunk)
                    chunk = ch
                else:
                    chunk += ch
            current = chunk

    if current:
        wrapped.append(current)
    return wrapped or [""]


def _measure(font: ImageFont.ImageFont, text: str) -> float:
    """문자열의 가로 폭(픽셀)을 잰다."""
    if not text:
        return 0.0
    if hasattr(font, "getlength"):
        return float(font.getlength(text))
    bbox = font.getbbox(text)
    return float(bbox[2] - bbox[0])


def _font_ascent(font: ImageFont.ImageFont) -> int:
    """글꼴의 위쪽 높이(픽셀)를 돌려준다."""
    if hasattr(font, "getmetrics"):
        ascent, _ = font.getmetrics()
        return int(ascent)
    return FONT_SIZE


def _load_font(size: int, *, font_path: str | Path | None = None) -> ImageFont.ImageFont:
    """지정한 글꼴이나 시스템 한국어 글꼴을 연다. 찾지 못하면 Pillow 기본 글꼴로 폴백한다."""
    candidates: list[Path] = []
    if font_path:
        candidates.append(Path(font_path))
    env_font = os.getenv("INKBACK_JPG_FONT", "").strip()
    if env_font:
        candidates.append(Path(env_font))

    for directory in _font_dirs():
        for name in _FONT_NAMES:
            candidates.append(directory / name)

    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            # Windows 한글 경로에서도 FreeType이 안전하게 읽도록 바이트 버퍼로 연다
            return ImageFont.truetype(io.BytesIO(candidate.read_bytes()), size=size)
        except OSError:
            continue
    return ImageFont.load_default()


def _font_dirs() -> list[Path]:
    """OS별 글꼴 폴더 후보 목록."""
    dirs: list[Path] = []
    windir = os.getenv("WINDIR", r"C:\Windows")
    local_app = os.getenv("LOCALAPPDATA", "")
    for raw in (
        Path(windir) / "Fonts",
        Path(local_app) / "Microsoft" / "Windows" / "Fonts" if local_app else None,
        Path("/System/Library/Fonts"),
        Path("/Library/Fonts"),
        Path.home() / "Library" / "Fonts",
        Path("/usr/share/fonts/truetype/nanum"),
        Path("/usr/share/fonts/opentype/noto"),
        Path("/usr/share/fonts/truetype/noto"),
    ):
        if raw is not None and raw.is_dir():
            dirs.append(raw)
    return dirs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="실행 폴더의 최종 답장을 reply.jpg 이미지로 저장한다")
    parser.add_argument("run_dir", type=Path, help="실행 폴더 경로 (예: out/runs/<실행 이름>)")
    parser.add_argument("--out", default=FILENAME, help=f"저장할 파일 이름 (기본: {FILENAME})")
    args = parser.parse_args(argv)
    if not args.run_dir.is_dir():
        parser.error(f"실행 폴더 {args.run_dir}이(가) 없다")
    out_path = save(args.run_dir, filename=args.out)
    print(f"저장: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
