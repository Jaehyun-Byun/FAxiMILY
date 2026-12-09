# (2026-12-08) @Jaehyun-Byun 사진 부록(7단계)의 사진을 그 시절 필름 사진처럼 다듬고, 귀퉁이에 주황색 날짜 도장을 찍는 모듈입니다. 이미지 모델 키가 없을 때 그리는 사진 자리도 여기서 만듭니다.

"""
그 시절 사진처럼

finish(image, year, stamp, seed)   사진을 인화지 비율(3:2)로 자르고, 그 시절 필름 느낌(색, 바램, 입자, 가장자리 어둡게)과 날짜 도장을 입힌다
placeholder(scene, year, month, stamp, seed)  이미지 모델 없이 그리는 사진 자리 (계절 색, 흐린 빛망울, 장면 글). 돈이 들지 않는다
stamp_text(day)                    날짜 도장 글자: 1997-09-09 -> "'97 9 9" (필름 카메라의 날짜 찍기 기능)

시대마다 (LOOKS)
  1980년대  붉게 바랜 색, 검정이 떠서 뿌연 느낌, 굵은 입자, 조금 흐릿한 렌즈
  1990년대  따뜻하고 진한 필름 색 (자동 카메라와 플래시), 입자
  2000년대  초기 디지털카메라 (차가운 흰색, 입자 거의 없음, 조금 날카로움)
날짜 도장은 일곱 줄 숫자(세그먼트)로 그리고 주황 빛이 번지게 한다. 같은 seed면 같은 입자가 나온다.
"""

import textwrap
from datetime import date

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

import reply_jpg

SIZE = (1200, 800)  # 4x6인치 인화지 비율 (3:2)
STAMP_GLOW = (255, 104, 24)  # 날짜 도장의 번진 빛
STAMP_CORE = (255, 186, 92)  # 날짜 도장의 숫자

LOOKS = {
    "1980s": {"saturation": 0.74, "warm": (1.07, 0.84), "tint": (10, -3, 8), "fade": 36, "grain": 12, "soft": 1.0},
    "1990s": {"saturation": 0.95, "warm": (1.05, 0.9), "tint": (3, 1, -6), "fade": 18, "grain": 9, "soft": 0.6},
    "2000s": {"saturation": 1.04, "warm": (0.97, 1.04), "tint": (0, 1, 4), "fade": 6, "grain": 3, "soft": 0.0},
}

# 사진 자리의 계절 색: (하늘 쪽, 땅 쪽)
SEASON_COLORS = {
    "봄": ((236, 214, 222), (196, 214, 176)),
    "여름": ((186, 214, 236), (112, 160, 118)),
    "가을": ((236, 204, 160), (156, 112, 74)),
    "겨울": ((214, 222, 232), (150, 158, 172)),
    "": ((226, 216, 202), (168, 158, 146)),
}
SEASONS = {12: "겨울", 1: "겨울", 2: "겨울", 3: "봄", 4: "봄", 5: "봄", 6: "여름", 7: "여름", 8: "여름", 9: "가을", 10: "가을", 11: "가을"}

# 일곱 줄 숫자: 숫자마다 켜는 줄 (a 위, b 오른쪽 위, c 오른쪽 아래, d 아래, e 왼쪽 아래, f 왼쪽 위, g 가운데)
SEGMENTS = {
    "0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg",
    "5": "acdfg", "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg",
}


def era_of(year: int) -> str:
    return "1980s" if year < 1990 else "1990s" if year < 2000 else "2000s"


def stamp_text(day: date | None) -> str:
    """필름 카메라가 찍던 날짜: 1997-09-09 -> "'97 9 9". 날짜를 모르면 빈 글자."""
    return f"'{day.year % 100:02d} {day.month} {day.day}" if day else ""


def finish(image: Image.Image, year: int, stamp: str = "", seed: int = 0) -> Image.Image:
    """사진을 3:2로 자르고 그 시절 필름 느낌과 날짜 도장을 입힌다."""
    look = LOOKS[era_of(year)]
    picture = ImageOps.fit(image.convert("RGB"), SIZE, method=Image.Resampling.LANCZOS)
    if look["soft"]:
        picture = picture.filter(ImageFilter.GaussianBlur(look["soft"]))
    arr = np.asarray(picture).astype(np.float32)
    gray = arr.mean(axis=2, keepdims=True)
    arr = gray + (arr - gray) * look["saturation"]
    arr[..., 0] *= look["warm"][0]
    arr[..., 2] *= look["warm"][1]
    arr += np.array(look["tint"], dtype=np.float32)
    arr = look["fade"] + arr * (1 - look["fade"] / 255)  # 검정이 떠서 바랜 느낌
    height, width = arr.shape[:2]
    yy, xx = np.ogrid[0:height, 0:width]
    distance = np.sqrt(((xx - width / 2) / (width / 2)) ** 2 + ((yy - height / 2) / (height / 2)) ** 2)
    arr *= (1 - 0.28 * np.clip(distance - 0.62, 0, None) ** 1.5)[..., None]  # 가장자리가 어두운 값싼 렌즈
    if look["grain"]:
        rng = np.random.default_rng(seed)
        grain = Image.fromarray(np.clip(rng.normal(128, look["grain"] * 1.7, (height, width)), 0, 255).astype(np.uint8))
        grain = np.asarray(grain.filter(ImageFilter.GaussianBlur(0.7))).astype(np.float32) - 128
        arr += grain[..., None]
    picture = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    if era_of(year) == "2000s":
        picture = picture.filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
    return draw_stamp(picture, stamp) if stamp else picture


def draw_stamp(image: Image.Image, text: str) -> Image.Image:
    """오른쪽 아래에 주황색 일곱 줄 숫자로 날짜를 찍는다. 빛이 조금 번진다."""
    width, height = image.size
    digit_h = height * 0.056
    digit_w = digit_h * 0.58
    thick = digit_h * 0.13
    gap = digit_w * 0.42
    advance = {ch: (digit_w * 0.3 if ch == "'" else digit_w * 0.55 if ch == " " else digit_w) + gap for ch in text}
    total = sum(advance[ch] for ch in text) - gap
    x = width - width * 0.07 - total
    y = height - height * 0.075 - digit_h
    mask = Image.new("L", image.size, 0)
    draw = ImageDraw.Draw(mask)
    for ch in text:
        if ch == "'":
            draw.polygon(_slanted(_vertical(x + thick, y + thick * 0.5, y + digit_h * 0.3, thick * 0.8), y + digit_h), fill=255)
        elif ch in SEGMENTS:
            for name in SEGMENTS[ch]:
                draw.polygon(_slanted(_segment(name, x, y, digit_w, digit_h, thick), y + digit_h), fill=255)
        x += advance[ch]
    glow = mask.filter(ImageFilter.GaussianBlur(thick * 1.6)).point(lambda value: int(value * 0.75))
    core = mask.filter(ImageFilter.GaussianBlur(0.8))
    image = Image.composite(Image.new("RGB", image.size, STAMP_GLOW), image, glow)
    return Image.composite(Image.new("RGB", image.size, STAMP_CORE), image, core)


def _segment(name: str, x: float, y: float, w: float, h: float, t: float) -> list[tuple[float, float]]:
    left, right = x + t / 2, x + w - t / 2
    top, middle, bottom = y + t / 2, y + h / 2, y + h - t / 2
    pad = t * 0.22  # 줄 사이 틈
    shapes = {
        "a": lambda: _horizontal(top, left + pad, right - pad, t),
        "g": lambda: _horizontal(middle, left + pad, right - pad, t),
        "d": lambda: _horizontal(bottom, left + pad, right - pad, t),
        "f": lambda: _vertical(left, top + pad, middle - pad, t),
        "b": lambda: _vertical(right, top + pad, middle - pad, t),
        "e": lambda: _vertical(left, middle + pad, bottom - pad, t),
        "c": lambda: _vertical(right, middle + pad, bottom - pad, t),
    }
    return shapes[name]()


def _horizontal(y0: float, x0: float, x1: float, t: float) -> list[tuple[float, float]]:
    half = t / 2
    return [(x0, y0), (x0 + half, y0 - half), (x1 - half, y0 - half), (x1, y0), (x1 - half, y0 + half), (x0 + half, y0 + half)]


def _vertical(x0: float, y0: float, y1: float, t: float) -> list[tuple[float, float]]:
    half = t / 2
    return [(x0, y0), (x0 + half, y0 + half), (x0 + half, y1 - half), (x0, y1), (x0 - half, y1 - half), (x0 - half, y0 + half)]


def _slanted(points: list[tuple[float, float]], base_y: float, lean: float = 0.12) -> list[tuple[float, float]]:
    """숫자를 조금 오른쪽으로 눕힌다 (그 시절 날짜 도장 글꼴)."""
    return [(px + (base_y - py) * lean, py) for px, py in points]


def placeholder(scene: str, year: int, month: int | None, stamp: str = "", seed: int = 0) -> Image.Image:
    """이미지 모델 없이 그리는 사진 자리: 계절 색 바탕에 흐린 빛망울, 가운데에 장면 글. 필름 느낌과 날짜 도장도 입힌다."""
    width, height = SIZE
    sky, ground = SEASON_COLORS[SEASONS.get(month or 0, "")]
    ramp = np.linspace(0, 1, height, dtype=np.float32)[:, None, None]
    arr = np.array(sky, np.float32) * (1 - ramp) + np.array(ground, np.float32) * ramp
    picture = Image.fromarray(np.repeat(arr, width, axis=1).astype(np.uint8))
    rng = np.random.default_rng(seed)
    bokeh = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(bokeh)
    for _ in range(16):
        cx, cy, radius = rng.uniform(0, width), rng.uniform(0, height * 0.8), rng.uniform(30, 120)
        shade = tuple(int(v) for v in rng.uniform(200, 255, 3))
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=(*shade, int(rng.uniform(40, 90))))
    picture = Image.alpha_composite(picture.convert("RGBA"), bokeh.filter(ImageFilter.GaussianBlur(18))).convert("RGB")

    card = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    font, small = reply_jpg._load_font(30), reply_jpg._load_font(22)
    lines = textwrap.wrap(scene.strip(), width=30)[:6]
    box_h = 70 + 44 * len(lines) + 40
    top = (height - box_h) / 2
    draw.rounded_rectangle((150, top, width - 150, top + box_h), radius=18, fill=(255, 255, 255, 150))
    draw.text((width / 2, top + 22), "사진 자리", font=small, fill=(90, 80, 70, 255), anchor="mt")
    for index, line in enumerate(lines):
        draw.text((width / 2, top + 64 + 44 * index), line, font=font, fill=(60, 52, 44, 255), anchor="mt")
    note = "이미지 모델 키(GEMINI_API_KEY)가 없어 장면만 적었다"
    draw.text((width / 2, top + box_h - 34), note, font=small, fill=(110, 100, 90, 255), anchor="mt")
    picture = Image.alpha_composite(picture.convert("RGBA"), card).convert("RGB")
    return finish(picture, year, stamp, seed)
