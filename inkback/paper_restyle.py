# (2026-12-10) @Jaehyun-Byun 손글씨 다듬기 (가): 글꼴로 쓴 편지지 한 장을 Gemini에게 보여 주고 진짜 볼펜 손글씨처럼 다듬은 뒤, 글자가 바뀌지 않았는지 Claude로 다시 읽어 확인한다. 바뀌었으면 다듬기 전 장을 쓴다.
"""손글씨 다듬기 (8단계가 부른다).

순서 (1장을 먼저, 2장부터는 1장의 다듬은 그림을 함께 보내 같은 글씨체로. 2장부터는 동시에):
  1. 다 그린 편지지(letter_paper.draw)를 JPEG로 Gemini에게 보내 "글자는 그대로, 볼펜으로 쓴 것처럼"을 부탁한다 (약 0.034달러)
  2. 다듬은 그림을 Claude(config.VERIFY_MODEL)가 읽어 옮겨 적는다 (약 0.005달러)
  3. 옮긴 글과 원래 쓴 글을 띄어쓰기와 줄바꿈을 빼고 견준다. 같은 정도(0~1)가 config.RESTYLE_MIN_MATCH보다 낮으면
     Gemini가 글자를 바꾼 것으로 보고 다듬기 전 장을 쓴다. Gemini가 그림을 주지 않아도 다듬기 전 장을 쓴다.

한 장이라도 확인에 떨어지면 모든 장을 다듬기 전 장으로 쓴다 (장마다 글씨체가 달라지지 않게). 1장이 떨어지면 나머지는 보내지 않는다.

결과 보고(장마다): {"page": 1, "used": "restyled" | "original", "match": 0.98, "why": "..."}
8단계가 실행 폴더의 restyle.json에 적는다.
"""

import base64
import difflib
import io
import re
from concurrent.futures import ThreadPoolExecutor

from PIL import Image
from pydantic import Field

import claude_api
import config
import data_shapes
import image_api
import letter_paper

ASPECT = "3:4"  # Gemini가 주는 세로 그림. 돌려받으면 편지지 크기(1240x1754)로 되돌린다

PROMPT = (
    "This is a scanned handwritten Korean letter written in {year}. Make it look like a real photo-scan of a letter that a "
    "{age}-year-old Korean {who} actually wrote by hand with a ballpoint pen: natural pen pressure, slight ink blobs and skips, "
    "strokes that connect a little, letters that sit naturally on the printed lines, faint indentation. Keep the paper, the "
    "printed lines, the decorations and any taped photo exactly as they are, in the same place. Keep the ink color. "
    "Keep this handwriting style: the same letter shapes, slant, size and stroke thickness. Only make the strokes look like real pen. "
    "IMPORTANT: keep every Korean character, punctuation mark, line break and word exactly the same and in the same place. "
    "Do not add, remove or change any character. Do not add any new writing."
)

SAME_HAND = (
    " The second image is page 1 of the same letter, already rewritten by the same person. Write this page in exactly the same "
    "handwriting as that page: the same letter shapes, slant, size, stroke thickness, pen and ink color. Only restyle the first image."
)

READ_RULES = (
    "편지지 사진의 손글씨를 쓴 그대로 옮겨 적는다. 줄마다 줄을 바꾼다. 맞춤법을 고치지 않고, 빠진 글자를 채우지 않는다. "
    "그어서 지운 글자는 옮기지 않는다. 사진 속 사진(인화한 사진)의 글자와 편지지에 인쇄된 영어 글자는 옮기지 않는다."
)


class Reading(data_shapes.Shape):
    """다듬은 편지지를 읽은 Claude의 답."""

    text: str = Field(description="편지지에 손으로 쓴 글 전체. 쓴 그대로, 줄바꿈 유지")


def wanted(settings: data_shapes.Settings) -> bool:
    """이번 실행에서 다듬나: .env의 INKBACK_RESTYLE이 on이고, 가짜 모드가 아니고, Gemini 키가 있을 때."""
    return config.RESTYLE and not settings.fake and config.has_image_key()


def restyle_pages(
    pages: list[Image.Image], texts: list[str], *, year: int, age: int, who: str = "woman"
) -> tuple[list[Image.Image], list[dict]]:
    """장마다 다듬고 확인한다. 돌려주는 것: 쓸 장들(다듬은 장 또는 다듬기 전 장)과 장마다의 보고.

    who: 쓴 사람 ("woman" 또는 "man", 2026-12-10). 글씨 모양(글꼴)은 그대로 두고 펜 느낌만 입히라고 이른다 (한 사람은 늘 같은 글씨체).
    """
    if not pages:
        return pages, []
    first, report = _one(1, pages[0], texts[0], year=year, age=age, who=who, model_page=None)
    reports = [report]
    if report["used"] == "restyled" and len(pages) > 1:
        with ThreadPoolExecutor(max_workers=len(pages) - 1) as pool:
            rest = list(
                pool.map(
                    lambda job: _one(*job, year=year, age=age, who=who, model_page=first),
                    zip(range(2, len(pages) + 1), pages[1:], texts[1:]),
                )
            )
        reports += [report for _, report in rest]
        done = [first] + [page for page, _ in rest]
    else:
        reports += [{"page": n, "used": "original", "match": 0.0, "why": "1장을 다듬지 못해 보내지 않았다"} for n in range(2, len(pages) + 1)]
        done = [first] + pages[1:]
    if any(report["used"] != "restyled" for report in reports):
        for report in reports:
            if report["used"] == "restyled":
                report["used"], report["why"] = "original", "다른 장을 다듬지 못해 글씨체를 맞추려고 다듬기 전 장을 썼다"
        return list(pages), reports
    return done, reports


def _one(
    number: int, page: Image.Image, text: str, *, year: int, age: int, who: str = "woman", model_page: Image.Image | None
) -> tuple[Image.Image, dict]:
    prompt = PROMPT.format(year=year, age=age, who=who)
    reference = [(_jpeg(page), "image/jpeg")]
    if model_page is not None:
        prompt += SAME_HAND
        reference.append((_jpeg(model_page), "image/jpeg"))
    try:
        data, _ = image_api.generate(prompt, reference=reference, aspect=ASPECT)
    except image_api.ImageError as error:
        return page, {"page": number, "used": "original", "match": 0.0, "why": f"Gemini가 그림을 주지 않았다: {error}"}
    with Image.open(io.BytesIO(data)) as picture:
        styled = picture.convert("RGB").resize(letter_paper.PAGE, Image.Resampling.LANCZOS)
    try:
        read = read_back(styled)
    except Exception as error:  # noqa: BLE001  다시 읽기가 잘리거나 실패하면 다듬은 장을 믿을 수 없으니 원래 장을 쓴다 (2026-12-10)
        return page, {"page": number, "used": "original", "match": 0.0, "why": f"다듬은 장을 다시 읽지 못했다: {type(error).__name__}"}
    score = match(text, read)
    if score < config.RESTYLE_MIN_MATCH:
        why = f"다듬으며 글자가 바뀌었다 (같은 정도 {score:.3f} < {config.RESTYLE_MIN_MATCH})"
        return page, {"page": number, "used": "original", "match": round(score, 3), "why": why}
    return styled, {"page": number, "used": "restyled", "match": round(score, 3), "why": ""}


def read_back(page: Image.Image) -> str:
    """다듬은 편지지를 Claude가 읽어 옮긴 글."""
    block = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.standard_b64encode(_jpeg(page)).decode("ascii")}}
    reading = claude_api.parse(
        model=config.VERIFY_MODEL,
        system=READ_RULES,
        user=[block, {"type": "text", "text": "이 편지지의 손글씨를 옮겨 적어 줘."}],
        output_format=Reading,
        example={"text": ""},
        max_tokens=16000,  # 4000이면 생각과 긴 편지지 글이 겹쳐 답이 잘렸다 (2026-12-10)
    )
    return reading.text


def match(expected: str, read: str) -> float:
    """두 글이 얼마나 같은가 (0~1). 띄어쓰기, 줄바꿈, 따옴표 모양은 빼고 글자만 견준다."""
    def bare(text: str) -> str:
        return re.sub(r"[\s\"'“”‘’]", "", text)

    return difflib.SequenceMatcher(None, bare(expected), bare(read), autojunk=False).ratio()


def _jpeg(page: Image.Image) -> bytes:
    buffer = io.BytesIO()
    page.convert("RGB").save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()
