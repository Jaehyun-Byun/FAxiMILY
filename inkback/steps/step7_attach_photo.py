# (2026-12-08) @Jaehyun-Byun 7단계 사진 부록: 답장이 사진을 같이 넣는다고 했으면(지시서 v5), 그 시절의 부모가 찍힌 필름 사진 한 장을 그려 photo.jpg로 남깁니다. 이미지 모델 키가 없으면 대역이 사진 자리를 그립니다.

"""
7. 사진 부록

하는 일: 답장에 같이 넣는 그 시절 사진 한 장을 그린다 (편지 몇 통에 한 번. 붙일지는 4단계가 정한다)
도구:    이미지 모델 (Google Gemini API, image_api.py) + 필름 사진 다듬기 (film_photo.py)
받는 것: 실행 폴더의 request.json (가짜 모드), family.json (부모 생김새, 엄마인지 아빠인지),
         persona.json (그해, 그 나이, 답장 시점), reply.json (photo_scene 사진 장면, photo_caption 사진 뒷면 글)
만드는 것: 실행 폴더의 photo.json (사진 설명). 사진을 그렸으면 photo.jpg도

순서
  1. 답장의 사진 칸(photo_scene, photo_caption)이 비었으면 사진을 붙이지 않는 답장이다.
     photo.json에 wanted false만 쓰고 끝난다 (돈이 들지 않는다)
  2. 가짜 모드거나 .env에 GEMINI_API_KEY가 없으면 대역이 돈다: 사진 자리(계절 색과 장면 글)를 필름 사진처럼 그린다
  3. 키가 있으면 이미지 모델에 장면 글(image_prompt)을 보낸다. 장면은 답장의 photo_scene, 사람은 그 나이의 부모(family.looks),
     시대는 그해 한국의 옷, 머리, 물건과 그 시절 필름 색. 날짜 도장과 흰 테두리만 넣지 말라고 한다 (둘 다 코드가 입힌다).
     간판, 상표, 로고, 노래방 화면 같은 글자는 막지 않는다 (2026-12-09에 현실감을 살리려고 "글자, 상표를 넣지 말라"는 말을 뺐다)
     .env에 INKBACK_PHOTO_REFERENCE=on이 있고 가족 폴더에 그 시절 사진(looks_25.jpg처럼 나이를 붙인 이름)이 있으면
     그 나이에 가장 가까운 사진 한 장을 함께 보내 닮게 그린다. 진짜 가족의 사진이 Google로 나가므로 동의를 받은 뒤에만 켠다
  4. 받은 그림을 인화지 비율(3:2)로 자르고 필름 느낌과 주황색 날짜 도장("'97 9 9")을 입혀 photo.jpg로 저장한다
     그림이 오지 않으면(요청이 막힘, 접속 문제) 사진 없이 넘어가고 photo.json의 made_by에 까닭을 남긴다 (편지는 멈추지 않는다)
날짜 도장은 답장 시점 며칠 전(요즘 찍은 사진)이다. 답장 시점 없이 그해 전체로 답하는 가족은 도장을 찍지 않는다.
한 장에 약 0.034달러가 든다 (image_api.py). 8단계 손글씨 렌더가 photo.jpg를 편지지 위 글 사이에 테이프로 붙이고
(사진 장면과 가장 닮은 문단 옆), 팩스에도 같은 자리에 점으로 찍는다.
"""

import hashlib
import io
from datetime import date, timedelta
from pathlib import Path

from PIL import Image

import config
import data_shapes
import film_photo
import image_api
import materials_loader
import run_folder

STEP = 7
NAME = "사진 부록"
DOES = "답장에 같이 넣는 그 시절 사진 한 장을 그린다 (편지 몇 통에 한 번)"
TOOL = "이미지 모델 (Google Gemini API) + Pillow"
INPUTS = ("request.json", "family.json", "persona.json", "reply.json")
OUTPUT = "photo.json"
PHASE = 5  # 개발 몇 단계에서 만드는지

FILE = "photo.jpg"  # 그린 사진

# 결과 예시 (studio의 "예시로 채우기"). 사진 파일은 없어서 file이 비어 있다
EXAMPLE = {
    "wanted": True,
    "caption": "1990년 가을, 자취방에서. 원서 쓰다 말고 은정이가 찍어 줌",
    "date_stamp": "'90 10 3",
    "prompt": "(예시) A real, candid photograph taken in South Korea in October 1990 ...",
    "file": "",
    "made_by": "예시",
}

WHO = {"엄마": "woman", "아빠": "man"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
# 시대마다 사진 느낌 (이미지 모델에게 말하는 글). film_photo.LOOKS가 받은 그림에 같은 느낌을 한 번 더 입힌다
ERA_LOOK = {
    "1980s": "a 1980s color snapshot from a cheap 35mm compact camera: faded warm colors with a slight magenta cast, soft focus, harsh on-camera flash",
    "1990s": "a 1990s 35mm point-and-shoot film snapshot: warm saturated color negative film, visible grain, direct flash, slightly soft focus",
    "2000s": "an early-2000s snapshot from a 2 to 3 megapixel consumer digital camera: slightly overexposed flash, cool white balance, low dynamic range",
}
REFERENCE_SUFFIXES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다."""
    request = run_folder.read(run_dir, "request.json")
    family = run_folder.read(run_dir, "family.json")
    persona = run_folder.read(run_dir, "persona.json")
    reply = run_folder.read(run_dir, "reply.json")
    if not wanted(reply):
        return run_folder.write(run_dir, OUTPUT, data_shapes.Photo())
    if request.settings.fake or not config.has_image_key():
        raise NotImplementedError("가짜 모드이거나 이미지 모델 키(GEMINI_API_KEY)가 없어 사진을 그리지 않는다")

    reference = reference_photo(family.family_id, persona.parent_age) if config.PHOTO_REFERENCE else None
    prompt = image_prompt(family, persona, reply, with_reference=reference is not None)
    try:
        data, _ = image_api.generate(prompt, reference=(reference[0], reference[1]) if reference else None)
    except image_api.ImageError as error:
        # 그림이 막혔거나 접속이 안 되면 사진 없이 편지를 보낸다 (사진 하나 때문에 답장 전체를 멈추지 않는다)
        skipped = data_shapes.Photo(prompt=prompt, made_by=f"사진을 그리지 못해 붙이지 않았다: {error}")
        return run_folder.write(run_dir, OUTPUT, skipped)
    seed = seed_of(reply.photo_scene)
    stamp = film_photo.stamp_text(photo_day(persona, seed))
    film_photo.finish(Image.open(io.BytesIO(data)), persona.year, stamp, seed).save(run_dir / FILE, quality=92)
    made_by = config.IMAGE_MODEL + (f", 참고 사진 {reference[2]}" if reference else "")
    photo = data_shapes.Photo(
        wanted=True, caption=reply.photo_caption.strip(), date_stamp=stamp, prompt=prompt, file=FILE, made_by=made_by
    )
    return run_folder.write(run_dir, OUTPUT, photo)


def stand_in(run_dir: Path) -> Path:
    """사진 대신 사진 자리(계절 색, 장면 글, 날짜 도장)를 필름 사진처럼 그린다

    가짜 모드이거나 이미지 모델 키가 없을 때 run 대신 돈다. 돈이 들지 않는다.
    """
    family = run_folder.read(run_dir, "family.json")
    persona = run_folder.read(run_dir, "persona.json")
    reply = run_folder.read(run_dir, "reply.json")
    seed = seed_of(reply.photo_scene)
    day = photo_day(persona, seed)
    stamp = film_photo.stamp_text(day)
    scene = reply.photo_scene.strip() or reply.photo_caption.strip()
    film_photo.placeholder(scene, persona.year, day.month if day else None, stamp, seed).save(run_dir / FILE, quality=92)
    photo = data_shapes.Photo(
        wanted=True,
        caption=reply.photo_caption.strip(),
        date_stamp=stamp,
        prompt=image_prompt(family, persona, reply),
        file=FILE,
        made_by="대역 (사진 자리)",
    )
    return run_folder.write(run_dir, OUTPUT, photo)


def wanted(reply: data_shapes.Reply) -> bool:
    """답장이 사진을 같이 넣는다고 했나 (사진 칸이 채워졌나)."""
    return bool(reply.photo_scene.strip() or reply.photo_caption.strip())


def image_prompt(
    family: data_shapes.Family, persona: data_shapes.Persona, reply: data_shapes.Reply, *, with_reference: bool = False
) -> str:
    """이미지 모델에 보내는 글. 장면(한국어)은 답장의 것을 그대로 넣고, 시대와 사진 느낌은 영어로 적는다."""
    day = persona.as_of
    when = f"{MONTHS[day.month - 1]} {day.year}" if day else str(persona.year)
    who = WHO.get(family.relation, "person")
    person = f"The main person is a {persona.parent_age}-year-old Korean {who}"
    if family.looks.strip():
        person += f". What they look like (Korean): {family.looks.strip()}"
    lines = [
        f"A real, candid photograph taken in South Korea in {when}, scanned from an old photo print.",
        f"Scene (Korean): {reply.photo_scene.strip() or reply.photo_caption.strip()}",
        person + ".",
        f"Clothing, hairstyle, makeup, objects, cars, signs and buildings are all ordinary for South Korea in {persona.year}. "
        "Nothing from later years: no smartphones, no flat screens, no modern cars.",
        f"Look: {ERA_LOOK[film_photo.era_of(persona.year)]}.",
        "An everyday moment that a friend or family member snapped, not a studio portrait. Natural pose and framing.",
        "No date stamp and no photo border: they are added afterwards.",
    ]
    if with_reference:
        lines.append(
            f"Use the attached photo loosely as a facial resemblance and overall style reference for this person at age {persona.parent_age}. "
            "Do NOT copy the reference photo's clothing, pose, lighting, or background—compose a completely new, natural candid scene matching the description above."
        )
    return "\n".join(lines)


def reference_photo(family_id: str, parent_age: int) -> tuple[bytes, str, str] | None:
    """가족 폴더의 그 시절 부모 사진 가운데 그 나이에 가장 가까운 것: (바이트, 형식, 파일 이름). 없으면 None.

    이름은 looks_25.jpg처럼 나이를 붙인다 (looks.jpg는 나이를 모르는 사진). 같은 거리면 어린 쪽(그때까지 찍힌 사진)을 고른다.
    """
    try:
        folder = materials_loader.family_folder(family_id)
    except FileNotFoundError:
        return None
    found = []
    for path in folder.glob("looks*"):
        mime = REFERENCE_SUFFIXES.get(path.suffix.lower())
        if not mime or not path.is_file():
            continue
        age_text = path.stem.removeprefix("looks").strip("_- ")
        age = int(age_text) if age_text.isdigit() else None
        distance = abs(age - parent_age) if age is not None else 999
        found.append((distance, age if age is not None else 999, path, mime))
    if not found:
        return None
    _, _, path, mime = min(found, key=lambda item: (item[0], item[1]))
    return path.read_bytes(), mime, path.name


def photo_day(persona: data_shapes.Persona, seed: int) -> date | None:
    """사진을 찍은 날: 답장 시점 1~10일 전 (그해 1월 1일보다 앞서지 않는다). 답장 시점이 없으면 None."""
    if persona.as_of is None:
        return None
    return max(persona.as_of - timedelta(days=1 + seed % 10), date(persona.as_of.year, 1, 1))


def seed_of(text: str) -> int:
    """같은 장면이면 같은 입자와 같은 날짜가 나오게 하는 수."""
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)
