# (2026-11-29) @Jaehyun-Byun 1단계 자녀 편지 읽기: 들어온 편지를 글자로 옮깁니다. 글 편지는 그대로 옮기고, 손글씨 사진 편지는 Claude가 읽어 옮깁니다.

"""
1. 자녀 편지 읽기

하는 일: 들어온 편지를 글자로 옮긴다
도구:    글 편지는 그대로 옮기고, 사진 편지는 Claude 비전으로 읽는다
받는 것: 실행 폴더의 letter_in.txt 또는 fax_in.* (둘 다 있으면 letter_in.txt)
만드는 것: 실행 폴더의 letter.json

사진 편지를 읽는 순서
  1. 사진을 연다. 휴대폰 사진은 찍은 방향대로 바로 세운다 (사진에 든 회전 정보)
  2. Claude가 한 번에 보는 크기(긴 변 2576픽셀, 375만 화소)보다 크면 줄인다. 팩스 PDF는 그대로 보낸다
  3. 사진과 읽기 규칙(prompting/letter_reading_prompting.txt)을 Claude에게 보낸다
  4. Claude는 쓴 그대로 옮긴 글(text)과 읽기 어려웠던 곳(unclear)을 정해 둔 모양(Reading)으로 돌려준다
  5. letter.json에 method "ocr"로 남긴다
"""

import base64
import io
import re
from pathlib import Path

from PIL import Image, ImageOps, ImageSequence, UnidentifiedImageError
from pydantic import Field

import claude_api
import config
import data_shapes
import materials_loader
import run_folder

STEP = 1
NAME = "자녀 편지 읽기"
DOES = "들어온 편지를 글자로 옮긴다"
TOOL = "글 편지는 그대로, 사진 편지는 Claude 비전"
INPUTS = ("letter_in.txt|fax_in.*",)
OUTPUT = "letter.json"
PHASE = 4  # 사진 편지 읽기 (개발 4단계를 앞당겨 2026-12-04에 만들었다)

MAX_EDGE = 2576  # Claude가 사진을 보는 최대 크기: 긴 변 2576픽셀
MAX_PIXELS = 3_750_000  # 그리고 375만 화소. 더 크면 어차피 서버가 줄이므로 미리 줄여 보낸다
READ_EFFORT = "medium"  # 문맥 교정 프롬프트 + 이름 힌트를 쓰되 속도를 위해 medium 유지

# 결과 예시 (studio의 "예시로 채우기", 가짜 모드에서 사진을 읽은 셈 치는 답). Sample_input_letters/s05_사진.jpg를 읽은 모양이다
EXAMPLE = {
    "text": (
        "엄마에게,\n\n"
        "엄마, 나 요즘 취업 때문에 잠이 안 와.\n"
        "원서를 몇 번이나 떨어졌는지 몰라.\n"
        "친구들은 다 붙는 것 같은데 나만 제자리야.\n"
        "엄마도 스물다섯 살 때 이랬어?\n\n"
        "2026년 11월, 민지가"
    ),
    "method": "ocr",
    "unclear": [],
}

# 사진을 읽는 Claude에게 주는 규칙(system). 글은 prompting/ 안의 파일에 있고, 읽을 때마다 새로 읽는다 (고치면 바로 쓴다)
READ_RULES_FILE = "letter_reading_prompting.txt"

ASK = "자녀가 부모에게 쓴 손글씨 편지다. 사진이 여러 장이면 순서대로 이어서, 규칙대로 옮겨 적는다."


def _ask_with_family_hints() -> str:
    """등록된 가족(부모·자녀) 이름 후보를 OCR 프롬프트에 참고로 붙여 호칭·서명 오인식을 줄인다."""
    parents: list[str] = []
    children: list[str] = []
    for fid in materials_loader.list_families():
        try:
            fam = materials_loader.load_family(fid)
        except (OSError, ValueError):
            continue
        given = materials_loader.given_name(fam.parent_name)
        label = f"{fam.parent_name}({given})" if given != fam.parent_name else fam.parent_name
        if label not in parents:
            parents.append(label)
        if fam.child_name and fam.child_name not in children:
            children.append(fam.child_name)
    if not parents and not children:
        return ASK
    hints = []
    if parents:
        hints.append(f"받는 부모 이름 후보: {', '.join(parents)}")
    if children:
        hints.append(f"보내는 자녀 이름 후보: {', '.join(children)}")
    return (
        f"{ASK}\n"
        f"[참고 이름 후보 (손글씨가 흘려 써져 비슷하게 보일 때만 참고)] {' / '.join(hints)}"
    )


def _needs_flip_retry(text: str, unclear: list[str]) -> bool:
    """빈 결과이거나 [?] 표식이 많거나 거꾸로 스캔된 징후가 있으면 180도 뒤집어 재인식한다."""
    if not text:
        return True
    unknown_count = text.count("[?]")
    korean_count = len(re.findall(r"[가-힣]", text))
    if unknown_count >= 3:
        return True
    if unknown_count >= 1 and korean_count < 15:
        return True
    unclear_joined = " ".join(unclear)
    if any(token in unclear_joined for token in ("거꾸로", "뒤집", "180", "역방향", "회전")):
        return True
    return False


def _read_quality(text: str) -> tuple[int, int]:
    """[?] 개수가 적고 한글 글자 수가 많은 읽기 결과를 더 좋은 결과로 본다."""
    return (-text.count("[?]"), len(re.findall(r"[가-힣]", text)))


class Reading(data_shapes.Shape):
    """사진을 읽은 Claude가 돌려주는 모양. 이 모양을 벗어난 답은 API가 막는다."""

    text: str = Field(description="편지 글 전체. 쓴 그대로, 줄바꿈 유지. 편지가 없으면 빈 글자")
    unclear: list[str] = Field(description="읽기 어려웠던 곳. 없으면 빈 목록")


def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다."""
    typed = run_dir / "letter_in.txt"
    if typed.exists():
        text = typed.read_text(encoding="utf-8").strip()
        if not text:
            raise ValueError("letter_in.txt가 비어 있다")
        return run_folder.write(run_dir, OUTPUT, {"text": text, "method": "typed"})
    reading = read_photo(run_folder.find(run_dir, "fax_in.*"))
    letter = data_shapes.Letter(text=reading.text, method="ocr", unclear=reading.unclear)
    return run_folder.write(run_dir, OUTPUT, letter)


def read_photo(path: Path) -> Reading:
    """사진 편지를 Claude에게 보여 주고, 쓴 그대로 옮긴 글과 읽기 어려웠던 곳을 받는다.

    글씨가 있는 이미지/팩스에서 첫 시도가 빈 글자이면 180도 거꾸로 스캔된 경우를 대비해 한 번 더 읽는다.
    """
    system_rules = materials_loader.prompt_text(READ_RULES_FILE)
    ask_text = _ask_with_family_hints()
    reading = claude_api.parse(
        model=config.GENERATE_MODEL,
        system=system_rules,
        user=[*photo_blocks(path), {"type": "text", "text": ask_text}],
        output_format=Reading,
        example={"text": EXAMPLE["text"], "unclear": EXAMPLE["unclear"]},
        effort=READ_EFFORT,
    )
    text = reading.text.strip()
    if _needs_flip_retry(text, reading.unclear) and path.suffix.lower() != ".pdf" and _has_visible_content(path):
        flipped = claude_api.parse(
            model=config.GENERATE_MODEL,
            system=system_rules,
            user=[*photo_blocks(path, rotate=180), {"type": "text", "text": ask_text}],
            output_format=Reading,
            example={"text": EXAMPLE["text"], "unclear": EXAMPLE["unclear"]},
            effort=READ_EFFORT,
        )
        flipped_text = flipped.text.strip()
        if flipped_text and (not text or _read_quality(flipped_text) > _read_quality(text)):
            reading = flipped
            text = flipped_text
    if not text:
        raise ValueError(f"{path.name}에서 편지 글을 찾지 못했다 (빈 종이, 너무 흐린 사진, 편지가 아닌 사진)")
    return Reading(text=text, unclear=reading.unclear)


def photo_blocks(path: Path, *, rotate: int = 0) -> list[dict]:
    """편지 파일을 Claude에게 보낼 내용 묶음으로 바꾼다. PDF는 그대로, 사진은 장마다 바로 세우고 줄여서."""
    if path.suffix.lower() == ".pdf":
        return [_block("document", "application/pdf", path.read_bytes())]
    try:
        with Image.open(path) as image:
            default_dpi = image.info.get("dpi")
            # 여러 장짜리 TIFF 팩스는 장마다 사진 하나
            return [
                _block("image", "image/jpeg", _jpeg(page, default_dpi=default_dpi, rotate=rotate))
                for page in ImageSequence.Iterator(image)
            ]
    except UnidentifiedImageError:
        raise ValueError(f"{path.name}을(를) 사진으로 열지 못했다 (파일이 깨졌거나 사진이 아니다)") from None


def _has_visible_content(path: Path) -> bool:
    """완전 단색 빈 종이가 아니라 글씨나 그림 등 명암 변화가 있는 이미지인지 확인한다."""
    try:
        with Image.open(path) as image:
            for page in ImageSequence.Iterator(image):
                lo, hi = page.convert("L").getextrema()
                if hi - lo > 10:
                    return True
    except (OSError, UnidentifiedImageError):
        return False
    return False


def _jpeg(page: Image.Image, *, default_dpi=None, rotate: int = 0) -> bytes:
    """바로 세우고, 비대칭 팩스 DPI(204x98)를 정배율로 펴고, 투명한 곳은 흰 종이로 채워 JPEG로 바꾼다."""
    raw_dpi = page.info.get("dpi") or default_dpi
    page = ImageOps.exif_transpose(page)
    if page.mode in ("1", "L"):
        page = page.convert("L")  # 흑백 팩스는 흑백 그대로
    else:
        rgba = page.convert("RGBA")
        page = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba).convert("RGB")
    if raw_dpi:
        try:
            dpi_x, dpi_y = float(raw_dpi[0] or 0), float(raw_dpi[1] or 0)
            if dpi_x > 0 and dpi_y > 0 and abs(dpi_x - dpi_y) / max(dpi_x, dpi_y) > 0.15:
                if dpi_x > dpi_y:
                    page = page.resize((page.width, max(1, round(page.height * (dpi_x / dpi_y)))), Image.Resampling.LANCZOS)
                else:
                    page = page.resize((max(1, round(page.width * (dpi_y / dpi_x))), page.height), Image.Resampling.LANCZOS)
        except (TypeError, ValueError, IndexError):
            pass
    if rotate:
        page = page.rotate(rotate, expand=True)
    scale = min(1.0, MAX_EDGE / max(page.size), (MAX_PIXELS / (page.width * page.height)) ** 0.5)
    if scale < 1:
        page = page.resize((int(page.width * scale), int(page.height * scale)), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    page.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


def _block(kind: str, media_type: str, data: bytes) -> dict:
    """Claude에게 보낼 사진(image)이나 문서(document) 묶음 하나."""
    encoded = base64.standard_b64encode(data).decode("ascii")
    return {"type": kind, "source": {"type": "base64", "media_type": media_type, "data": encoded}}
