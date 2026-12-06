# (2026-11-29) @Jaehyun-Byun 7단계 손글씨 렌더: 답장을 손글씨 편지지 이미지와 팩스 파일로 만든다. 개발 5단계에서 구현하고, 그때까지는 대역이 편지 모양 글(reply.md)을 만듭니다.

"""
7. 손글씨 렌더

하는 일: 답장을 손글씨 편지지 이미지와 팩스 파일로 만든다
도구:    Pillow + 손글씨 폰트
받는 것: 실행 폴더의 family.json (부모 이름, 손글씨), persona.json (그 시절 편지지), reply.json
서명:    "1996년, 스물둘의 미정이가"처럼 그해, 그 나이, 부모 이름으로 쓴다. 지시서 v4의 부모는 편지를 쓴 사람이
         자기 자녀인 줄 모르므로 "엄마가"로 서명하지 않는다 (2026-12-05에 바꿨다. 그 전에는 "스물둘의 엄마가")
만드는 것: 실행 폴더의 letter.png (팩스로 보낼 fax_out.tiff도 함께)
대역:    손글씨 대신 편지 모양 글 reply.md (진짜 렌더를 만들면 stand_in을 지운다)

compose()는 편지의 순서(본문, 서명, P.S.)를 정한다. 대역, simulate, studio가 같이 쓰고, 진짜 렌더도 이 순서를 따른다.
"""

from pathlib import Path

import fax_tiff
import reply_jpg
import run_folder

STEP = 7
NAME = "손글씨 렌더"
DOES = "답장을 손글씨 편지지 이미지와 팩스 파일로 만든다"
TOOL = "Pillow + 손글씨 폰트"
INPUTS = ("family.json", "persona.json", "reply.json")
OUTPUT = "letter.png"
PHASE = 5  # 개발 몇 단계에서 만드는지

# 아직 없는 단계를 대신할 결과 예시 (studio의 "예시로 채우기")
EXAMPLE = None  # 이미지 결과라 예시 텍스트가 없다

# 나이를 우리말 수로 쓴다: 25 -> 스물다섯
_TENS = ("", "열", "스물", "서른", "마흔", "쉰", "예순", "일흔", "여든", "아흔")
_ONES = ("", "하나", "둘", "셋", "넷", "다섯", "여섯", "일곱", "여덟", "아홉")


def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다."""
    raise NotImplementedError("개발 5단계에서 만든다")


def stand_in(run_dir: Path) -> Path:
    """손글씨 대신 편지 모양 글을 reply.md로 쓰고 reply.jpg로 저장한다

    진짜 렌더가 없는 동안 run 대신 돈다. letter.png 대신 reply.md를 만들고, 만든 이름은 run.json에 남는다.
    같은 편지 글을 reply.jpg 이미지로도 함께 저장한다.
    """
    text = compose(run_dir)
    path = run_folder.write(run_dir, "reply.md", text + "\n")
    reply_jpg.save(run_dir, text)
    fax_tiff.save(run_dir, text)
    return path


def compose(run_dir: Path) -> str:
    """답장을 편지 모양 글로 놓는다: 본문, 서명("1990년, 스물다섯의 선영이가"), P.S."""
    family = run_folder.read(run_dir, "family.json")
    persona = run_folder.read(run_dir, "persona.json")
    reply = run_folder.read(run_dir, "reply.json")
    sign = f"{persona.year}년, {_korean_age(persona.parent_age)}의 {_signed_name(family.parent_name)}"
    text = f"{reply.body.strip()}\n\n{sign}"
    # 지시서 v4는 P.S.를 쓰지 않는다 (2026-12-05). ps가 비어 있으면 서명으로 끝난다
    return f"{text}\n\nP.S. {reply.ps.strip()}" if reply.ps.strip() else text


def _korean_age(age: int) -> str:
    """25 -> 스물다섯. 우리말 수가 없는 나이(100살 이상)는 숫자로 쓴다."""
    if not 0 < age < 100:
        return f"{age}살"
    return _TENS[age // 10] + _ONES[age % 10]


def _signed_name(full_name: str) -> str:
    """친구 편지의 서명처럼 성을 떼고 부른다: 김미정 -> 미정이가, 이수지 -> 수지가.

    세 글자 이름만 성(첫 글자)을 뗀다. 두 글자나 네 글자 이상은 성이 어디까지인지 몰라 그대로 쓴다.
    받침이 있으면 "이가"(미정이가), 없으면 "가"(수지가). 한글이 아닌 이름은 "가"만 붙인다.
    """
    name = full_name.strip()
    given = name[1:] if len(name) == 3 else name
    last = given[-1]
    has_final = "가" <= last <= "힣" and (ord(last) - ord("가")) % 28 > 0
    return given + ("이가" if has_final else "가")
