# (2026-12-08) @Jaehyun-Byun 답장을 그 시절 편지지에 손으로 쓴 것처럼 그리는 모듈입니다 (8단계 손글씨 렌더). 1980년대, 1990년대, 2000년대의 편지지, 펜, 글씨체를 따로 두고, 글자마다 크기, 기울기, 줄 높이, 잉크 농도를 조금씩 흔들어 사람 손글씨처럼 보이게 합니다. 2026-12-09부터 동봉한 사진은 편지 뒤에 따로 크게 붙이지 않고, 편지지 위 글 사이에 테이프로 붙입니다.

"""
그 시절 편지지에 손글씨로 쓰기

paper_for(year, who)                그해의 편지지 (PAPERS 가운데 하나). who가 "man"이면 아빠에게 어울리는 무늬 없는 편지지
pick_sheet(paper, seed, last, keep) 그린 빈 편지지 가운데 이번에 쓸 한 장 (keep이면 지난번 것을 이어 쓴다)
on_sheet(paper, seed, last, keep)   그 한 장 위에 쓰는 편지지
date_text(day, paper)               손으로 쓰는 날짜: 1980년대 "1985년 3월 20일", 그 뒤 "1997. 9. 9."
Letter(body, sign, ps, date, photo) 편지지에 쓸 것. 날짜 자리는 시대마다 다르다 (1990년대 노트는 맨 위 Date. 칸)
Snapshot(picture, caption, scene)   편지지에 붙일 사진 한 장 (Letter.photo)
render(letter, paper, seed)         편지지 여러 장 (RGB 이미지 목록, 한 장 1240x1754 = A4 150dpi). 사진은 글 사이에 붙는다
fax_pages(letter, paper, seed)      같은 줄바꿈으로 흰 종이에 검정 글씨를 쓴 팩스 페이지 (1비트, 1728x2292). 사진도 같은 자리에
arrange(letter, paper, hand, seed)  줄과 장, 그리고 사진을 붙일 자리 (layout은 줄과 장만 돌려준다)
stack(images)                       여러 장을 위아래로 이어 한 장으로 (reply.jpg)

시대마다 (PAPERS)
  1980년대  누렇게 바랜 미색 편지지, 하늘색 줄과 테두리, 귀퉁이의 꽃 그림. 파란 잉크. 단정한 편지 글씨, 날짜는 서명 위
  1990년대  연두색 줄 노트 (맨 위 No. Date. 칸, 왼쪽 붉은 세로줄). 검정 볼펜(가끔 볼펜 똥). 흘려 쓴 펜글씨
  2000년대  분홍빛 편지지 (점선 줄, 하트와 별). 파란 젤펜. 동글동글한 글씨
  아빠(who="man", 2026-12-10): 꽃, 하트, 곰과 토끼 그림이 없는 편지지
  1980년대  누런 갱지 편지지, 회색 줄. 파란 볼펜
  1990년대  흰 줄 노트 (맨 위 No. Date. 칸, 회색 세로줄, 하늘색 줄). 검정 볼펜
  2000년대  흰 리포트 용지, 회색 줄. 검정 젤펜

같은 편지지를 이어 쓰기 (2026-12-10)
  사람은 편지지 한 묶음을 사서 한동안 그것만 쓴다. 지난 답장과 이번 답장 사이(부모 쪽 날짜)가
  config.PAPER_KEEP_DAYS일 안이면 지난번 편지지를 그대로 쓰고, 그보다 길면 지난번과 다른 편지지를 고른다.
  시대가 바뀌어 지난번 편지지가 그 시대에 없으면 새로 고른다. 고른 편지지 이름은 8단계가 paper.json에 적고, 9단계가 묶음에 남긴다.

손글씨처럼 (글자 하나하나)
  크기 +-3.5%, 기울기 +-1.2도쯤, 줄 위아래로 조금씩 이어지는 흔들림, 줄마다 조금 비뚤어짐, 글자 사이 간격,
  잉크 농도(펜 누르는 힘), 가끔 쓰다 만 글자를 두 줄로 긋고 다시 쓰기(편지 한 통에 많아야 2번),
  종이 결과 얼룩, 가장자리가 바랜 색, 봉투에 넣느라 세 번 접은 자국

동봉한 사진 (Letter.photo, 2026-12-09부터)
  사진을 편지 뒤에 따로 크게 붙이지 않고, 편지지 위 글 사이에 테이프로 붙인 것처럼 그린다.
  크기:   흰 테두리를 뺀 사진 폭이 글 칸 폭의 0.44배 (인화지 비율 3:2). 1.2~3도 비뚤게, 위 두 귀퉁이에 종이테이프, 옅은 그림자
  자리:   글 칸 오른쪽 (오른쪽 여백으로 조금 비어져 나간다). 사진 옆 줄은 사진 왼쪽까지만 써서 글이 사진을 비켜 간다
  문단:   사진 장면(scene)과 겹치는 두 글자 말("노래", "면접" 같은)이 가장 많은 문단의 첫 줄 옆에 붙인다.
          문단이 셋 이상이면 첫 문단(놀람과 인사)과 끝 문단(끝인사)은 피한다. 겹치는 말 수가 같으면 가운데에 가까운 문단.
          그 장에 다 들어가지 않으면 사진을 위로 올려 장 끝에 맞춘다 (사진이 두 장에 걸치지 않는다)
  사진 밑: 사진에 대한 한 줄(caption, 답장의 photo_caption)을 같은 펜으로 적는다. 비어 있으면 적지 않는다
  서명:   오른쪽 끝에 쓰는 날짜와 서명은 사진에 걸리지 않게 사진 밑으로 내린다
  팩스:   같은 자리에 사진을 점으로 흑백을 나눠(디더링) 찍는다. 사진 장이 따로 붙지 않는다

이미지 생성 모델로 편지를 통째로 그리지 않는 까닭: 600~800자의 한국어를 한 글자도 틀리지 않고 그리지 못한다.
그래서 글자는 손글씨 글꼴로 정확히 쓰고, 사람 손 같은 흔들림과 그 시절 종이와 펜은 코드로 입힌다.
같은 seed면 늘 같은 그림이 나온다 (8단계는 실행 이름으로 seed를 정한다).

글꼴: 시대마다 정한 순서로 컴퓨터에서 찾는다. 휴먼편지체(HMFMPYUN), 휴먼아미체(HMKMAMI), HY엽서(H2PORM)는
한컴오피스를 깔면 들어오는 글꼴이라 나눠 줄 수 없어서 이 폴더에 넣지 않고 깔린 경로로만 쓴다.
나눔손글씨 펜, 나눔바른펜, 말랑말랑체는 무료 글꼴이다. INKBACK_HAND_FONT에 글꼴 파일 경로를 적으면 시대와 상관없이 그것을 쓴다.
글꼴에 없는 글자는 다음 글꼴로 쓰고, 다 없으면 reply_jpg의 글꼴 찾기로 넘어간다.

사람마다 글씨체 (2026-12-10): 답장하는 사람마다 fonts/의 나눔손글씨 다섯 가지 가운데 하나를 정해 두고, 그 사람의 편지는
늘 그 글씨체로 쓴다 (hand_of, with_hand). fonts/hands.json에 적은 사람은 그 글꼴, 적지 않은 사람은 가족 id로 하나를 고정해 고른다.
시대 글꼴(PAPERS의 fonts)은 그 글씨체에 없는 글자를 쓸 때만 쓴다.
"""

import hashlib
import io
import json
import math
import os
import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

import reply_jpg

PAGE = (1240, 1754)  # A4, 150dpi (reply_jpg.PAGE_WIDTH와 같은 폭)
FAX_PAGE = (1728, 2292)  # 표준 팩스 A4 (fax_tiff와 같다)
DESK = (222, 216, 204)  # 여러 장을 이어 붙일 때 사이의 바탕
GAP = 28
TRACK = 1.03  # 손글씨는 글자 사이가 조금 넓다
STRIKE_CHANCE = 0.012  # 낱말마다 쓰다 만 글자를 긋고 다시 쓸 확률
STRIKE_MAX = 2  # 편지 한 통에 긋고 다시 쓰는 곳의 수
FAX_THRESHOLD = 170  # 팩스로 바꿀 때 이보다 어두우면 검정
PHOTO_SHARE = 0.44  # 편지지에 붙이는 사진의 폭(흰 테두리 빼고) = 글 칸 폭의 몇 배
PHOTO_BORDER = 12  # 인화지의 흰 테두리 (px)
PHOTO_GAP = 28  # 사진과 그 옆 글 사이 (px)
PHOTO_OVERHANG = 30  # 사진이 오른쪽 여백으로 비어져 나가는 만큼 (px)
PHOTO_TOP = 8  # 사진 윗변을 그 줄의 윗선에서 얼마나 내려 붙이나 (px)
CAPTION_SCALE = 0.68  # 사진 밑 글의 글씨 크기와 줄 간격 = 본문의 몇 배 (본문과 구분되게 작게, 2026-12-10)
PHOTO_END_SHARE = 1.0  # 사진을 글 맨 아래에 붙일 때(photo_at = "end") 사진 폭 = 글 칸 폭의 몇 배. 가로로 꽉 채운다 (2026-12-10)
CAPTION_X = 70  # 사진 왼쪽 끝에서 사진 밑 글이 시작하는 곳 (px). 그 앞에 사진을 가리키는 화살표를 그린다


@dataclass(frozen=True)
class Paper:
    """편지지 한 종류: 종이, 줄, 꾸밈, 펜, 글씨체."""

    key: str
    label: str  # 화면에 보이는 이름
    fonts: tuple[str, ...]  # 찾을 글꼴 파일 이름 (앞의 것부터)
    size: int  # 글자 크기 기준 (px). "가"의 높이가 size의 0.78배가 되게 글꼴 크기를 맞춘다
    line: int  # 줄 간격 = 밑줄 간격 (px)
    left: int
    right: int
    top: int  # 첫 밑줄 위의 여백
    bottom: int
    paper: tuple[int, int, int]  # 종이 색
    rule: tuple[int, int, int]  # 줄 색
    rule_kind: str  # "line" 실선 | "dot" 점선 | "none" 줄 없음 (흰 종이, 2026-12-10)
    ink: tuple[int, int, int]  # 펜 색
    ink_alpha: int  # 잉크 진하기 (0~255)
    margin_line: tuple[int, int, int] | None = None  # 노트의 왼쪽 세로줄
    deco: str = ""  # "flowers" 꽃 그림과 테두리 | "notebook" No. Date. 칸 | "hearts" 하트와 별
    date_at: str = "end"  # "end" 서명 위 오른쪽 | "header" 맨 위 Date. 칸
    date_style: str = "dots"  # "korean" 1985년 3월 20일 | "dots" 1997. 9. 9.
    aging: float = 0.2  # 바랜 정도 (0~1)
    blobs: float = 0.0  # 글자마다 볼펜 똥이 생길 확률
    slant: float = 1.2  # 글자 기울기 흔들림 (도)
    hand: str = ""  # 답장하는 사람의 글씨체 파일 (fonts/). 있으면 시대 글꼴보다 앞에 둔다 (with_hand)
    sheet: str = ""  # Gemini가 그린 빈 편지지 그림 파일 (letter_papers/). 있으면 그 위에 쓴다 (on_sheet)
    who: str = "woman"  # 어울리는 사람 (2026-12-10): "woman" 엄마, "man" 아빠
    mottle: float = 1.0  # 얼룩덜룩한 정도 (2026-12-10): 펜 누르는 힘에 따른 잉크 농담. 낮을수록 글씨가 고르다
    hand_scale: float = 1.0  # 그 사람 글씨의 크기 비율 (HAND_SIZE, with_hand)
    photo_at: str = "end"  # 사진 자리 (2026-12-10): "end" 글이 끝난 다음 장 맨 위에 글 칸 폭을 가로로 채워 붙이고, 날짜와 서명은 그 밑에 (2026-12-11) | "side" 사진과 가장 닮은 문단 옆
    clean: bool = False  # 완전 백지 (2026-12-10): 종이 결, 얼룩, 바랜 가장자리, 접힌 자국 없이 새하얀 종이 (on_blank)

    @property
    def era(self) -> str:
        """시대 ("1990s"). key가 "1990s_man"이어도 같은 시대다."""
        return self.key.split("_")[0]

    @property
    def name(self) -> str:
        """이어 쓰기를 가리는 편지지 이름: 그린 빈 편지지면 그 파일 이름("1990s_1"), 흰 종이면 "plain", 아니면 key."""
        if self.rule_kind == "none":
            return "blank" if self.clean else "plain"
        return Path(self.sheet).stem if self.sheet else self.key


PAPERS = {
    "1980s": Paper(
        key="1980s",
        label="1980년대 편지지 (미색 종이, 하늘색 줄, 꽃 그림, 파란 잉크)",
        fonts=("HMFMPYUN.TTF", "H2PORM.TTF", "NanumBarunpenR.ttf", "NanumPenScript-Regular.ttf"),
        size=36, line=60, left=150, right=120, top=250, bottom=150,
        paper=(243, 235, 214), rule=(150, 180, 208), rule_kind="line",
        ink=(28, 44, 118), ink_alpha=238, deco="flowers", date_at="end", date_style="korean", aging=0.55, slant=1.0,
    ),
    "1990s": Paper(
        key="1990s",
        label="1990년대 줄 노트 (연두색 줄, 붉은 세로줄, Date 칸, 검정 볼펜)",
        fonts=("NanumPenScript-Regular.ttf", "HMKMAMI.TTF", "NanumBarunpenR.ttf"),
        size=40, line=56, left=178, right=90, top=214, bottom=110,
        paper=(233, 241, 226), rule=(122, 176, 136), rule_kind="line",
        ink=(22, 22, 30), ink_alpha=242, margin_line=(214, 106, 112), deco="notebook", date_at="header",
        date_style="dots", aging=0.3, blobs=0.02, slant=1.4,
    ),
    "2000s": Paper(
        key="2000s",
        label="2000년대 편지지 (분홍 점선, 하트와 별, 파란 젤펜)",
        fonts=("MalangmalangR.ttf", "NanumPenScript-Regular.ttf", "NanumBarunpenR.ttf"),
        size=35, line=58, left=140, right=130, top=232, bottom=170,
        paper=(255, 245, 247), rule=(238, 150, 180), rule_kind="dot",
        ink=(44, 62, 178), ink_alpha=232, deco="hearts", date_at="end", date_style="dots", aging=0.08, slant=1.0,
    ),
    # 아빠에게 어울리는 편지지 (2026-12-10): 꽃, 하트, 캐릭터 그림 없이 줄만 있다
    "1980s_man": Paper(
        key="1980s_man",
        label="1980년대 갱지 편지지 (누런 종이, 회색 줄, 무늬 없음, 파란 볼펜)",
        fonts=("HMFMPYUN.TTF", "H2PORM.TTF", "NanumBarunpenR.ttf", "NanumPenScript-Regular.ttf"),
        size=36, line=60, left=150, right=120, top=250, bottom=150,
        paper=(236, 226, 200), rule=(146, 146, 140), rule_kind="line",
        ink=(30, 40, 112), ink_alpha=240, deco="", date_at="end", date_style="korean", aging=0.6, slant=1.0, who="man",
    ),
    "1990s_man": Paper(
        key="1990s_man",
        label="1990년대 흰 줄 노트 (하늘색 줄, 회색 세로줄, Date 칸, 검정 볼펜)",
        fonts=("NanumPenScript-Regular.ttf", "HMKMAMI.TTF", "NanumBarunpenR.ttf"),
        size=40, line=56, left=178, right=90, top=214, bottom=110,
        paper=(242, 242, 238), rule=(140, 168, 198), rule_kind="line",
        ink=(22, 22, 30), ink_alpha=242, margin_line=(150, 150, 158), deco="notebook", date_at="header",
        # 흑백으로 뽑으면 얼룩덜룩해 보여 바램, 볼펜 똥, 잉크 농담을 줄였다 (2026-12-10)
        date_style="dots", aging=0.12, blobs=0.008, slant=1.4, mottle=0.45, who="man",
    ),
    "2000s_man": Paper(
        key="2000s_man",
        label="2000년대 리포트 용지 (흰 종이, 회색 줄, 검정 젤펜)",
        fonts=("NanumBarunpenR.ttf", "NanumPenScript-Regular.ttf"),
        size=35, line=58, left=140, right=130, top=232, bottom=170,
        paper=(250, 250, 247), rule=(168, 168, 174), rule_kind="line",
        ink=(20, 20, 28), ink_alpha=240, deco="", date_at="end", date_style="dots", aging=0.08, slant=1.0, who="man",
    ),
}


SHEET_DIR = Path(__file__).resolve().parent / "letter_papers"  # 시대별 빈 편지지 그림과 줄 자리(papers.json)
SHEET_INDENT = 14  # 편지지 줄 왼쪽 끝에서 글이 시작하는 곳 (px)

# 사람마다 글씨체 (2026-12-10): 나눔손글씨 다섯 가지 (무료 글꼴, fonts/에 둔다)
HAND_DIR = Path(__file__).resolve().parent / "fonts"
HANDS = (
    "나눔손글씨 강인한 위로.ttf",
    "나눔손글씨 대광유리.ttf",
    "나눔손글씨 맛있는체.ttf",
    "나눔손글씨 무궁화.ttf",
    "나눔손글씨 미래나무.ttf",
)
# 사람마다 글씨 크기 비율 (2026-12-10). 같은 시대 편지지에서도 글꼴마다 커 보이는 정도가 달라, 사람마다 맞춘다.
# p01 미정은 글자가 커 보여 조금 줄였다 (맛있는체일 때 맞춘 값. 2026-12-10에 대광유리로 바꿨다)
# p02 상훈은 글씨가 커서 답장이 장을 넘어 엄마와 비슷하게 한 장에 들어가도록 줄였다 (2026-12-11, 한 장에 엄마처럼 약 750~800자)
HAND_SIZE = {"p01": 0.77, "p02": 0.73}


def hand_of(person: str) -> str:
    """그 사람의 글씨체 파일 이름 (HANDS 가운데 하나). 한 사람은 늘 같은 글씨체를 쓴다.

    fonts/hands.json에 {"p01": "나눔손글씨 맛있는체.ttf"}처럼 적은 사람은 그 글꼴, 적지 않은 사람은 이름(가족 id)으로 하나를 고정해 고른다.
    """
    index = HAND_DIR / "hands.json"
    chosen = json.loads(index.read_text(encoding="utf-8")) if index.is_file() else {}
    if chosen.get(person) in HANDS:
        return chosen[person]
    return HANDS[int(hashlib.sha1(person.encode("utf-8")).hexdigest(), 16) % len(HANDS)]


def with_hand(paper: Paper, person: str) -> Paper:
    """그 사람의 글씨체로 쓰는 편지지. 글꼴 파일이 fonts/에 없으면 paper 그대로 (시대 글꼴로 쓴다)."""
    path = HAND_DIR / hand_of(person)
    if not path.is_file():
        return paper
    return replace(paper, hand=str(path), hand_scale=HAND_SIZE.get(person, 1.0))


def sheets(paper_key: str, who: str = "") -> list[dict]:
    """그 시대의 빈 편지지 그림들 (letter_papers/papers.json). 없으면 빈 목록.

    papers.json의 한 칸: {"first": 첫 줄 y, "step": 줄 간격, "count": 쓸 줄 수, "left": 줄 시작 x, "right": 줄 끝 x,
    "who": 어울리는 사람 ("woman" 엄마, "man" 아빠, 비우면 누구나)}
    (1240x1754 그림 기준. 꾸밈 그림과 겹치는 줄은 count에서 뺐다)
    paper_key는 "1990s"나 "1990s_man" 어느 쪽이든 그 시대로 읽는다. who를 주면 그 사람에게 어울리는 것만 (2026-12-10).
    """
    index = SHEET_DIR / "papers.json"
    if not index.is_file():
        return []
    era = paper_key.split("_")[0]
    table = json.loads(index.read_text(encoding="utf-8"))
    return [
        dict(spec, name=name, file=str(SHEET_DIR / f"{name}.jpg"))
        for name, spec in sorted(table.items())
        if name.startswith(era + "_") and (not who or spec.get("who", "") in ("", who))
    ]


def pick_sheet(paper: Paper, seed: int, last: str = "", keep: bool = False) -> dict | None:
    """이번에 쓸 빈 편지지 한 장 (2026-12-10). 그 시대, 그 사람(paper.who)에게 어울리는 것 가운데 고른다.

    keep이고 지난번 편지지(last)가 고를 수 있는 것 안에 있으면 그것을 이어 쓴다.
    아니면 지난번 것을 빼고(남는 게 있을 때) seed로 한 장. 고를 것이 없으면 None.
    """
    found = sheets(paper.key, paper.who)
    if not found:
        return None
    if keep and last:
        same = [spec for spec in found if spec["name"] == last]
        if same:
            return same[0]
    fresh = [spec for spec in found if spec["name"] != last] or found
    return fresh[seed % len(fresh)]


def keeps_paper(last_day: date | None, day: date | None, days: int) -> bool:
    """지난 답장(last_day)과 이번 답장(day) 사이가 days일 안이면 같은 편지지를 이어 쓴다 (부모 쪽 날짜로 센다)."""
    return last_day is not None and day is not None and 0 <= (day - last_day).days <= days


def on_sheet(paper: Paper, seed: int, last: str = "", keep: bool = False) -> Paper:
    """그린 편지지 대신 Gemini가 그린 빈 편지지 한 장을 고른다 (pick_sheet). 없으면 paper 그대로.

    줄 자리는 papers.json을 따르고, 글자 크기와 펜, 글씨체는 그 시대 그대로 둔다.
    날짜 칸이 없으므로 날짜는 끝 서명 줄에만 들어간다 (date_at="end").
    """
    spec = pick_sheet(paper, seed, last, keep)
    if spec is None:
        return paper
    step = float(spec["step"])
    top = round(spec["first"] - step)
    return replace(
        paper,
        sheet=spec["file"],
        line=step,
        top=top,
        bottom=PAGE[1] - top - spec["count"] * step,
        left=spec["left"] + SHEET_INDENT,
        right=PAGE[0] - spec["right"] + 6,
        deco="",
        margin_line=None,
        date_at="end",
    )


def on_plain(paper: Paper) -> Paper:
    """편지지 대신 줄 없는 흰 종이(A4 복사지)에 쓴다 (2026-12-10, config.PAPER = "plain").

    줄, 테두리, 그림, Date 칸이 없고, 종이는 거의 바래지 않은 흰색, 펜은 검정 젤펜이다.
    줄 간격과 여백은 손으로 쓸 때처럼 넉넉히 두고, 날짜는 끝 서명 줄에만 쓴다.
    글씨체와 글자 크기는 그대로 둔다 (한 사람은 늘 같은 글씨체. key도 그대로라 hand_for가 그 시대 글꼴을 찾는다).
    """
    return replace(
        paper,
        label="줄 없는 흰 종이 (A4 복사지, 검정 젤펜)",
        sheet="",
        line=66, left=210, right=130, top=150, bottom=130,
        paper=(249, 249, 246), rule=(0, 0, 0), rule_kind="none",
        ink=(18, 18, 24), ink_alpha=244, margin_line=None, deco="", date_at="end",
        aging=0.03, blobs=0.01,
    )


def on_blank(paper: Paper) -> Paper:
    """완전 백지 (2026-12-10, config.PAPER = "blank"). 흰 종이(on_plain)에서 종이 결, 얼룩, 바랜 가장자리,
    접힌 자국까지 모두 뺀 새하얀 종이. 보이는 것은 검정 젤펜 글씨(와 붙인 사진)뿐이다."""
    return replace(on_plain(paper), label="완전 백지 (새하얀 종이, 검정 젤펜)", paper=(255, 255, 255), aging=0.0, clean=True)


def paper_for(year: int, who: str = "woman") -> Paper:
    """그해에 흔하던 편지지. 1990년 전은 1980년대, 2000년부터는 2000년대.

    who가 "man"(아빠)이면 같은 시대의 무늬 없는 편지지 (2026-12-10).
    """
    era = "1980s" if year < 1990 else "1990s" if year < 2000 else "2000s"
    return PAPERS[f"{era}_man"] if who == "man" else PAPERS[era]


def date_text(day: date, paper: Paper) -> str:
    """손으로 쓰는 날짜."""
    if paper.date_style == "korean":
        return f"{day.year}년 {day.month}월 {day.day}일"
    return f"{day.year}. {day.month}. {day.day}."


def seed_of(text: str) -> int:
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:8], 16)


@dataclass
class Snapshot:
    """편지지에 붙일 사진 한 장 (7단계가 그린 photo.jpg). scene은 어느 문단 옆에 붙일지 고를 때만 쓴다."""

    picture: Image.Image
    caption: str = ""  # 사진 밑 줄에 적는 한 줄 (답장의 photo_caption)
    scene: str = ""  # 사진 장면 (답장의 photo_scene)


@dataclass
class Letter:
    """편지지에 쓸 것. ps는 "P.S. "까지 붙인 글이다. photo가 있으면 글 사이에 테이프로 붙인다."""

    body: str
    sign: str = ""
    ps: str = ""
    date: str = ""
    photo: Snapshot | None = None


# ---------------- 글꼴 ----------------


@dataclass
class Hand:
    """글씨체: 주 글꼴과, 주 글꼴에 없는 글자를 쓸 다음 글꼴들."""

    fonts: list[ImageFont.FreeTypeFont]
    names: list[str] = field(default_factory=list)

    def pick(self, ch: str) -> ImageFont.FreeTypeFont:
        for font in self.fonts:
            if _has_glyph(font, ch):
                return font
        return self.fonts[0]

    def advance(self, ch: str) -> float:
        if ch == " ":
            return self.fonts[0].getlength(" ") * 1.15
        return self.pick(ch).getlength(ch) * TRACK


@lru_cache(maxsize=None)
def _font_bytes(path: str) -> bytes:
    return Path(path).read_bytes()


def _open(path: Path, size: int) -> ImageFont.FreeTypeFont:
    # 한글 경로에서도 FreeType이 읽도록 바이트로 연다 (reply_jpg와 같은 방법)
    return ImageFont.truetype(io.BytesIO(_font_bytes(str(path))), size=size)


def _find(name: str) -> Path | None:
    candidate = Path(name)
    if candidate.is_file():
        return candidate
    for folder in reply_jpg._font_dirs():
        if (folder / name).is_file():
            return folder / name
    return None


def _fit(path: Path, target: float) -> int:
    """"가"의 높이가 target px이 되는 글꼴 크기. 글꼴마다 같은 크기라도 글자가 커 보이고 작아 보이는 것을 맞춘다."""
    probe = _open(path, 100)
    box = probe.getbbox("가")
    height = (box[3] - box[1]) if box else 70
    return max(12, round(100 * target / max(height, 1)))


@lru_cache(maxsize=None)
def hand_for(paper_key: str, scale: float = 1.0, hand: str = "") -> Hand:
    """글씨체. hand(그 사람의 글씨체 파일)가 맨 앞, 없으면 INKBACK_HAND_FONT, 그 뒤에 시대 글꼴."""
    paper = PAPERS[paper_key]
    names = [hand.strip() or os.getenv("INKBACK_HAND_FONT", "").strip()] + list(paper.fonts)
    fonts, found = [], []
    for name in names:
        path = _find(name) if name else None
        if path is None or str(path) in found:
            continue
        try:
            fonts.append(_open(path, _fit(path, paper.size * 0.78 * scale)))
            found.append(str(path))
        except OSError:
            continue
    fonts.append(reply_jpg._load_font(round(paper.size * scale)))  # 마지막 기댈 곳
    return Hand(fonts=fonts, names=[Path(name).name for name in found] or ["기본 글꼴"])


_MISSING = "\U000F0000"  # 사설 영역 글자: 어떤 글꼴에도 없다고 보고, 없는 글자가 어떻게 그려지는지 본다
_glyph_cache: dict[tuple[int, str], bool] = {}


def _has_glyph(font: ImageFont.FreeTypeFont, ch: str) -> bool:
    """글꼴에 그 글자가 있나. 없는 글자는 빈칸이나 네모(.notdef)로 그려지므로, 없는 글자의 그림과 같으면 없다고 본다."""
    if ch.isspace():
        return True
    key = (id(font), ch)
    if key not in _glyph_cache:
        _glyph_cache[key] = _glyph_picture(font, ch) != _glyph_picture(font, _MISSING)
    return _glyph_cache[key]


def _glyph_picture(font: ImageFont.FreeTypeFont, ch: str) -> bytes:
    size = int(font.size * 2)
    canvas = Image.new("L", (size, size), 0)
    ImageDraw.Draw(canvas).text((font.size * 0.4, font.size * 0.3), ch, font=font, fill=255)
    return canvas.tobytes()


# ---------------- 줄 나누기 ----------------


@dataclass
class Row:
    """편지지 한 줄. chars는 (글자, 그어 지운 글자인가)."""

    chars: list[tuple[str, bool]] = field(default_factory=list)
    kind: str = "body"  # body | date | sign | ps | blank
    align: str = "left"
    indent: float = 0.0


@dataclass
class Spot:
    """편지지에 붙인 사진의 자리. 그 줄들에서는 본문을 사진 왼쪽까지만 쓴다."""

    page: int  # 몇째 장 (0부터)
    line: int  # 사진 윗변이 걸리는 줄 (그 장 안에서 0부터)
    photo_lines: int  # 사진이 덮는 줄 수
    caption: list[Row]  # 사진 밑 줄에 적는 글 (한 줄에 하나)
    card: Image.Image  # 흰 테두리를 두르고 조금 돌린 사진 (RGBA, 바깥은 투명)
    x: int  # 사진 왼쪽 끝 (px)

    @property
    def lines(self) -> int:
        """사진과 사진 밑 글이 차지하는 줄 수."""
        return self.photo_lines + caption_lines(len(self.caption))

    def covers(self, index: int, per_page: int) -> bool:
        """처음부터 센 index번째 줄(0부터)이 사진 옆인가."""
        first = self.page * per_page + self.line
        return first <= index < first + self.lines


def caption_lines(count: int) -> int:
    """작은 글씨로 쓴 사진 밑 글 count줄이 본문 줄 몇 줄을 차지하나."""
    return math.ceil(count * CAPTION_SCALE)


def layout(letter: Letter, paper: Paper, hand: Hand, seed: int) -> list[list[Row]]:
    """편지를 줄로 나누고 장으로 나눈다. 문단 첫 줄은 한 글자 들여 쓴다. 사진이 있으면 그 옆 줄은 짧다 (arrange)."""
    return arrange(letter, paper, hand, seed)[0]


def arrange(letter: Letter, paper: Paper, hand: Hand, seed: int) -> tuple[list[list[Row]], Spot | None]:
    """줄과 장, 그리고 사진을 붙일 자리 (사진이 없으면 None).

    사진 옆 줄은 사진 왼쪽까지만 쓴다. 오른쪽 끝에 쓰는 날짜와 서명은 사진 밑으로 내린다.
    """
    width = PAGE[0] - paper.left - paper.right
    per_page = _per_page(paper)
    paragraphs = [part.strip() for part in re.split(r"\n+", letter.body) if part.strip()]
    end = letter.photo is not None and paper.photo_at == "end"
    spot = _spot(letter.photo, paragraphs, paper, hand, seed) if letter.photo is not None and not end else None
    narrow = spot.x - PHOTO_GAP - paper.left if spot else width

    def width_from(start: int) -> Callable[[int], float]:
        """처음부터 start번째 줄에서 시작하는 문단의 k번째 줄 폭: 사진 옆이면 사진 왼쪽까지."""
        return lambda k: narrow if spot and spot.covers(start + k, per_page) else width

    rng = random.Random(seed)
    budget = [STRIKE_MAX]
    indent = hand.advance("가") * 1.1
    rows: list[Row] = []

    def add(row: Row) -> None:
        if row.kind == "blank" and rows and len(rows) % per_page == 0:
            return  # 새 장을 빈 줄로 시작하지 않는다
        rows.append(row)

    def below_photo() -> None:
        """오른쪽 끝에 쓰는 줄(날짜, 서명)이 사진에 걸리지 않게 사진 밑으로 내리고, 사진 밑 글과는 한 줄 띄운다."""
        if spot and (spot.covers(len(rows), per_page) or spot.covers(len(rows) - 1, per_page)):
            while spot.covers(len(rows), per_page):
                rows.append(Row(kind="blank"))  # 사진 옆의 빈 줄 (장 첫 줄이어도 둔다)
            add(Row(kind="blank"))

    for paragraph in paragraphs:
        for row in _wrap(paragraph, width, hand, indent, rng, budget, width_from(len(rows))):
            add(row)
    if end:  # 글 다음 장 맨 위에 사진을 붙이고, 날짜와 서명은 그 사진 밑에 쓴다 (2026-12-11)
        spot = _end_spot(letter.photo, paper, seed, len(rows))
        while len(rows) < spot.page * per_page + spot.line + spot.lines:
            rows.append(Row(kind="blank"))  # 남은 글 장의 빈 줄과 사진, 사진 밑 글이 차지하는 줄
    if paper.date_at == "end" and letter.date:
        add(Row(kind="blank"))
        below_photo()
        add(Row(_plain(letter.date), kind="date", align="right"))
    if letter.sign:
        if not (rows and rows[-1].kind == "date"):
            add(Row(kind="blank"))
        below_photo()
        add(Row(_plain(letter.sign), kind="sign", align="right"))
    if letter.ps:
        add(Row(kind="blank"))
        for row in _wrap(letter.ps.strip(), width, hand, 0, rng, [0], width_from(len(rows))):
            add(Row(row.chars, kind="ps"))
    pages = [rows[start : start + per_page] for start in range(0, len(rows), per_page)]
    return pages or [[]], spot


def _per_page(paper: Paper) -> int:
    """한 장에 쓰는 줄 수."""
    return int((PAGE[1] - paper.top - paper.bottom) / paper.line + 1e-6)


def _spot(photo: Snapshot, paragraphs: list[str], paper: Paper, hand: Hand, seed: int) -> Spot:
    """사진을 붙일 자리: 사진 장면과 가장 닮은 문단(_anchor)의 첫 줄, 글 칸 오른쪽.

    그 문단이 처음부터 몇째 줄에서 시작하는지는 사진 없이 줄을 나눠 센다 (그 앞의 줄은 사진이 있어도 똑같이 나뉜다).
    사진이 그 장에 다 들어가지 않으면 위로 올려 장 끝에 맞춘다.
    """
    width = PAGE[0] - paper.left - paper.right
    per_page = _per_page(paper)
    card = _card(photo.picture, width * PHOTO_SHARE, random.Random(seed + 99))
    photo_lines = math.ceil((card.height + PHOTO_TOP + 2) / paper.line)  # 사진 밑 글은 사진 바로 다음 줄에
    small = hand_for(paper.key, scale=CAPTION_SCALE * paper.hand_scale, hand=paper.hand)
    text = photo.caption.strip()
    caption = _wrap(text, card.width - CAPTION_X - 10, small, 0, random.Random(seed + 5), [0]) if text else []
    caption = caption[:3]
    while caption and photo_lines + caption_lines(len(caption)) > per_page:
        caption.pop()

    rng, budget, indent = random.Random(seed), [STRIKE_MAX], hand.advance("가") * 1.1
    first = 0
    for paragraph in paragraphs[: _anchor(paragraphs, f"{photo.scene} {photo.caption}")]:
        first += len(_wrap(paragraph, width, hand, indent, rng, budget))
    page, line = divmod(first, per_page)
    line = max(0, min(line, per_page - photo_lines - caption_lines(len(caption))))
    return Spot(page=page, line=line, photo_lines=photo_lines, caption=caption, card=card, x=PAGE[0] - paper.right + PHOTO_OVERHANG - card.width)


def _end_spot(photo: Snapshot, paper: Paper, seed: int, used: int) -> Spot:
    """글 다음에 붙이는 사진 자리 (photo_at = "end"). 사진은 글 칸 폭을 가로로 채운다 (2026-12-10).

    2026-12-11부터 글과 사진은 장을 나눈다: 글이 끝난 다음 장 맨 위에 사진을 붙이고, 날짜와 서명("1999년 12월 미정이가")은 사진 밑에 쓴다.
    used는 글이 차지한 줄 수 (처음부터). 글이 없으면 첫 장에 붙인다.
    """
    width = PAGE[0] - paper.left - paper.right
    per_page = _per_page(paper)
    card = _card(photo.picture, width * PHOTO_END_SHARE, random.Random(seed + 99))
    photo_lines = math.ceil((card.height + PHOTO_TOP + 2) / paper.line)
    small = hand_for(paper.key, scale=CAPTION_SCALE * paper.hand_scale, hand=paper.hand)
    text = photo.caption.strip()
    caption = _wrap(text, card.width - CAPTION_X - 10, small, 0, random.Random(seed + 5), [0])[:2] if text else []
    page, line = -(-used // per_page), 0  # 글이 끝난 장의 다음 장
    return Spot(page=page, line=line, photo_lines=photo_lines, caption=caption, card=card, x=round(paper.left + (width - card.width) / 2))


def _anchor(paragraphs: list[str], about: str) -> int:
    """사진을 붙일 문단 (0부터): 사진 장면과 겹치는 두 글자 말("노래", "면접" 같은)이 가장 많은 문단.

    문단이 셋 이상이면 첫 문단(놀람과 인사)과 끝 문단(끝인사)은 빼서 사진이 글 사이에 오게 한다.
    겹치는 말 수가 같으면 가운데에 가까운 문단, 그것도 같으면 앞 문단. 하나도 안 겹치면 가운데 문단이 된다.
    """
    if not paragraphs:
        return 0
    candidates = range(1, len(paragraphs) - 1) if len(paragraphs) >= 3 else range(len(paragraphs))
    wanted = _pairs(about)
    middle = (len(paragraphs) - 1) / 2
    return max(candidates, key=lambda index: (len(wanted & _pairs(paragraphs[index])), -abs(index - middle), -index))


def _pairs(text: str) -> set[str]:
    """붙어 있는 한글 두 글자들: "노래방에서" -> 노래, 래방, 방에, 에서."""
    return {text[i : i + 2] for i in range(len(text) - 1) if re.fullmatch(r"[가-힣]{2}", text[i : i + 2])}


def _card(picture: Image.Image, photo_width: float, rng: random.Random) -> Image.Image:
    """인화한 사진 한 장: 3:2로 맞추고 흰 테두리를 두른 뒤 1.2~3도 비뚤게 돌린다 (RGBA, 바깥은 투명)."""
    width = round(photo_width)
    height = round(width * 2 / 3)
    card = Image.new("RGB", (width + 2 * PHOTO_BORDER, height + 2 * PHOTO_BORDER), (250, 248, 242))
    card.paste(ImageOps.fit(picture.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS), (PHOTO_BORDER, PHOTO_BORDER))
    angle = rng.choice((-1, 1)) * rng.uniform(1.2, 3.0)
    return card.convert("RGBA").rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)


def _plain(text: str) -> list[tuple[str, bool]]:
    return [(ch, False) for ch in text]


def _wrap(
    text: str,
    width: float,
    hand: Hand,
    indent: float,
    rng: random.Random,
    budget: list[int],
    width_at: Callable[[int], float] | None = None,
) -> list[Row]:
    """한 문단을 줄로 나눈다. 낱말(띄어쓰기) 단위로 나누고, 한 줄보다 긴 낱말은 글자 단위로 자른다.

    width_at(k)를 주면 문단의 k번째 줄(0부터)은 그 폭으로 쓴다 (사진 옆 줄은 짧다). 없으면 모든 줄이 width.
    """
    lines: list[Row] = []

    def limit() -> float:
        """지금 쓰는 줄의 폭."""
        return width_at(len(lines)) if width_at else width

    current: list[tuple[str, bool]] = []
    used = indent
    space = hand.advance(" ")
    for word in text.split():
        tokens = _plain(word)
        if budget[0] and len(word) >= 2 and re.fullmatch(r"[가-힣]+[,.!?]?", word) and rng.random() < STRIKE_CHANCE:
            budget[0] -= 1
            tokens = [(word[0], True), (" ", False)] + tokens  # 첫 글자를 쓰다가 긋고 낱말을 다시 쓴다
        size = sum(hand.advance(ch) for ch, _ in tokens)
        if current and used + space + size > limit():
            lines.append(Row(current, indent=indent if not lines else 0.0))
            current, used = [], 0.0
        while not current and size > limit() - (indent if not lines else 0.0):
            room = limit() - (indent if not lines else 0.0)
            piece, taken = [], 0.0
            while tokens and taken + hand.advance(tokens[0][0]) <= room:
                taken += hand.advance(tokens[0][0])
                piece.append(tokens.pop(0))
            if not piece:  # 글자 하나도 안 들어가는 좁은 폭: 한 글자씩
                piece = [tokens.pop(0)]
            lines.append(Row(piece, indent=indent if not lines else 0.0))
            size = sum(hand.advance(ch) for ch, _ in tokens)
        if not tokens:
            continue
        if current:
            current.append((" ", False))
            used += space
        current += tokens
        used += size
    if current:
        lines.append(Row(current, indent=indent if not lines else 0.0))
    return lines


# ---------------- 그리기 ----------------


def render(letter: Letter, paper: Paper, seed: int) -> list[Image.Image]:
    """편지지 여러 장 (RGB). 사진이 있으면 글 사이에 테이프로 붙인다."""
    hand = hand_for(paper.key, scale=paper.hand_scale, hand=paper.hand)
    pages, spot = arrange(letter, paper, hand, seed)
    return [_page(rows, paper, hand, letter, seed, number, fax=False, spot=spot) for number, rows in enumerate(pages)]


def fax_pages(letter: Letter, paper: Paper, seed: int) -> list[Image.Image]:
    """팩스 페이지 (1비트, 1728x2292). 줄바꿈과 글자 흔들림은 render와 같고, 종이와 색은 빼서 흰 종이에 검정 글씨만 남긴다.

    사진은 편지지와 같은 자리에 점으로 흑백을 나눠 찍는다 (사진 장이 따로 붙지 않는다).
    """
    hand = hand_for(paper.key, scale=paper.hand_scale, hand=paper.hand)
    pages, spot = arrange(letter, paper, hand, seed)
    out = []
    for number, rows in enumerate(pages):
        page = _to_fax(_page(rows, paper, hand, letter, seed, number, fax=True, spot=spot))
        if spot is not None and spot.page == number:
            _fax_photo(page, spot, paper)
        out.append(page)
    return out


def _page(
    rows: list[Row], paper: Paper, hand: Hand, letter: Letter, seed: int, number: int, *, fax: bool, spot: Spot | None = None
) -> Image.Image:
    """편지지 한 장. fax면 흰 바탕(L)에 검정 글씨와 옅은 점선만 (팩스의 사진은 fax_pages가 찍는다)."""
    rng = random.Random(seed * 31 + number)
    noise = np.random.default_rng(seed * 31 + number)
    if fax:
        base = Image.new("L", PAGE, 255)
    elif paper.sheet:
        base = _sheet_picture(paper.sheet).copy()
    elif paper.clean:
        base = Image.new("RGB", PAGE, paper.paper)
    else:
        base = _paper_base(paper, noise)
    if fax or not paper.sheet:
        _print_paper(base, paper, number, fax=fax, rng=random.Random(seed + 7 * number))
    here = spot if spot is not None and spot.page == number else None
    if here is not None and not fax:
        _tape_photo(base, here, paper, random.Random(seed + 77))
    ink = Image.new("L", PAGE, 0)
    if paper.date_at == "header" and letter.date and number == 0:
        label_end = PAGE[0] - paper.right - 250 + 92
        _write(ink, _plain(letter.date), label_end, paper.top - 66, paper, hand, rng)
    for index, row in enumerate(rows):
        if row.kind == "blank":
            continue
        baseline = paper.top + (index + 1) * paper.line - round(paper.line * 0.2)
        if row.align == "right":
            width = sum(hand.advance(ch) for ch, _ in row.chars)
            x = PAGE[0] - paper.right - width - rng.uniform(0, 24)
        else:
            x = paper.left + row.indent + rng.gauss(0, 1.5)
        _write(ink, row.chars, x, baseline, paper, hand, rng)
    if here is not None and here.caption:  # 사진 밑 글 (글자 흔들림은 본문과 따로 정해 본문 그림이 바뀌지 않게)
        _caption(ink, here, paper, random.Random(seed + 55))
    if fax:
        return Image.composite(Image.new("L", PAGE, 0), base, ink)
    ink = _pressure(ink, noise, paper.mottle)
    page = Image.composite(Image.new("RGB", PAGE, paper.ink), base, ink)
    if paper.sheet or paper.clean:  # 그린 편지지에는 접힌 자국이 이미 있고, 완전 백지는 접지 않은 새 종이다
        return page
    return _folds(page, noise)


@lru_cache(maxsize=8)
def _sheet_picture(path: str) -> Image.Image:
    """빈 편지지 그림 (1240x1754 RGB). 같은 그림을 여러 장에 쓰므로 한 번만 연다."""
    with Image.open(path) as image:
        return image.convert("RGB").resize(PAGE, Image.Resampling.LANCZOS)


def draw(letter: Letter, paper: Paper, seed: int) -> tuple[list[Image.Image], list[str], Spot | None]:
    """render와 같은 편지지 여러 장, 그리고 장마다 쓴 글(줄바꿈 그대로)과 사진 자리. 손글씨 다듬기(paper_restyle)가 쓴다."""
    hand = hand_for(paper.key, scale=paper.hand_scale, hand=paper.hand)
    pages, spot = arrange(letter, paper, hand, seed)
    images = [_page(rows, paper, hand, letter, seed, number, fax=False, spot=spot) for number, rows in enumerate(pages)]
    texts = []
    for number, rows in enumerate(pages):
        lines = ["".join(ch for ch, struck in row.chars if not struck) for row in rows]
        if spot is not None and spot.page == number:
            lines += ["".join(ch for ch, _ in row.chars) for row in spot.caption]
        texts.append("\n".join(lines).strip())
    return images, texts, spot


def fax_of(page: Image.Image, spot: Spot | None, paper: Paper) -> Image.Image:
    """다 그린 편지지 한 장(색 그림)을 팩스 페이지로. 옅은 종이와 줄, 꾸밈은 하얗게 날아가고 글씨만 검게 남는다.

    spot은 이 장에 붙은 사진 자리 (없으면 None). 사진은 점으로 흑백을 나눠 다시 찍는다.
    """
    out = _to_fax(page.convert("L"))
    if spot is not None:
        _fax_photo(out, spot, paper)
    return out


def _caption(ink: Image.Image, spot: Spot, paper: Paper, rng: random.Random) -> None:
    """사진 밑 글: 본문보다 작은 글씨로 사진 바로 밑에 쓰고, 그 왼쪽에 사진을 가리키는 손으로 그린 화살표를 긋는다."""
    small = hand_for(paper.key, scale=CAPTION_SCALE * paper.hand_scale, hand=paper.hand)
    step = paper.line * CAPTION_SCALE
    photo_bottom = _photo_top(spot, paper) + spot.card.height
    start = paper.top + (spot.line + spot.photo_lines) * paper.line
    first = None
    for k, row in enumerate(spot.caption):
        baseline = start + (k + 1) * step - round(step * 0.15)
        first = first or baseline
        _write(ink, row.chars, spot.x + CAPTION_X + rng.gauss(0, 1.2), baseline, paper, small, rng)
    # 글 첫 줄 왼쪽에서 출발해 위로 휘어 사진 아래 가장자리를 가리킨다
    height = small.fonts[0].size
    sx, sy = spot.x + CAPTION_X - 12, first - height * 0.35
    ex, ey = spot.x + 32, photo_bottom + 7
    cx, cy = ex - 6, sy + 2
    points = []
    for i in range(13):
        t = i / 12
        x = (1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t * t * ex + rng.gauss(0, 0.5)
        y = (1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t * t * ey + rng.gauss(0, 0.5)
        points.append((x, y))
    draw = ImageDraw.Draw(ink)
    alpha = paper.ink_alpha
    draw.line(points, fill=alpha, width=3, joint="curve")
    for dx, dy in ((-9 + rng.gauss(0, 1), 12 + rng.gauss(0, 1)), (9 + rng.gauss(0, 1), 11 + rng.gauss(0, 1))):
        draw.line([(ex, ey), (ex + dx, ey + dy)], fill=alpha, width=3)


def _write(ink: Image.Image, chars: list[tuple[str, bool]], x: float, baseline: float, paper: Paper, hand: Hand, rng: random.Random) -> None:
    """한 줄을 글자마다 흔들며 쓴다. 그어 지운 글자는 위에 두 줄을 긋는다."""
    drift = 0.0
    slope = rng.gauss(0, 0.0045)  # 줄이 조금 오르거나 내려간다
    start = x
    struck: list[tuple[float, float, float, int]] = []
    draw = ImageDraw.Draw(ink)
    for ch, is_struck in chars:
        if ch == " ":
            x += hand.advance(" ") * rng.uniform(0.9, 1.3)
            continue
        font = hand.pick(ch)
        drift = max(-3.5, min(3.5, drift * 0.85 + rng.gauss(0, 0.9)))
        y = baseline + drift + (x - start) * slope
        alpha = int(max(150, min(255, rng.gauss(paper.ink_alpha, 12))))
        _glyph(ink, ch, font, x + rng.gauss(0, 0.5), y, rng.gauss(0, paper.slant), 1 + rng.gauss(0, 0.035), alpha)
        advance = font.getlength(ch) * TRACK * (1 + rng.gauss(0, 0.03))
        if is_struck:
            struck.append((x, x + advance, y - font.size * 0.36, alpha))
        if paper.blobs and rng.random() < paper.blobs:
            bx, by = x + rng.uniform(0, advance * 0.4), y - rng.uniform(font.size * 0.2, font.size * 0.6)
            draw.ellipse((bx - 2.2, by - 2.2, bx + 2.2, by + 2.2), fill=255)
        x += advance
    for x0, x1, middle, alpha in struck:
        for offset in (-3.0, 3.0):
            points = [(x0 - 3 + (x1 - x0 + 6) * step / 6, middle + offset + rng.gauss(0, 1.3)) for step in range(7)]
            draw.line(points, fill=alpha, width=3, joint="curve")


def _glyph(ink: Image.Image, ch: str, font: ImageFont.FreeTypeFont, x: float, y: float, angle: float, scale: float, alpha: int) -> None:
    """글자 하나를 조금 돌리고 키우거나 줄여 잉크 층에 얹는다 (겹치는 곳은 진한 쪽)."""
    size = int(font.size * 2.2)
    origin_x, origin_y = size * 0.3, size * 0.72
    canvas = Image.new("L", (size, size), 0)
    ImageDraw.Draw(canvas).text((origin_x, origin_y), ch, font=font, fill=alpha, anchor="ls")
    if abs(scale - 1) > 0.005:
        new_size = max(4, round(size * scale))
        canvas = canvas.resize((new_size, new_size), Image.Resampling.BICUBIC)
        origin_x, origin_y = origin_x * scale, origin_y * scale
    canvas = canvas.rotate(angle, resample=Image.Resampling.BICUBIC, center=(origin_x, origin_y))
    left, top = round(x - origin_x), round(y - origin_y)
    box = (max(left, 0), max(top, 0), min(left + canvas.width, ink.width), min(top + canvas.height, ink.height))
    if box[0] >= box[2] or box[1] >= box[3]:
        return
    piece = canvas.crop((box[0] - left, box[1] - top, box[2] - left, box[3] - top))
    ink.paste(ImageChops.lighter(ink.crop(box), piece), box)


def _pressure(ink: Image.Image, noise: np.random.Generator, mottle: float = 1.0) -> Image.Image:
    """펜 누르는 힘: 넓게 옅어지고 진해지는 곳과 잉크 결. mottle이 낮을수록 고르다 (Paper.mottle)."""
    width, height = PAGE
    wide = noise.uniform(1 - 0.2 * mottle, 1.0, (height // 40 + 2, width // 40 + 2)).astype(np.float32)
    wide = np.asarray(Image.fromarray(wide).resize(PAGE, Image.Resampling.BILINEAR))
    fine = noise.uniform(1 - 0.14 * mottle, 1.0, (height, width)).astype(np.float32)
    texture = Image.fromarray(np.clip(wide * fine * 255, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.5))
    return ImageChops.multiply(ink, texture)


def _paper_base(paper: Paper, noise: np.random.Generator) -> Image.Image:
    """종이: 바탕색, 종이 결, 누런 얼룩, 바랜 가장자리."""
    width, height = PAGE
    arr = np.empty((height, width, 3), np.float32)
    arr[:] = paper.paper
    arr += noise.normal(0, 2.3, (height, width, 1)).astype(np.float32)
    blot = noise.normal(0, 1, (height // 90 + 2, width // 90 + 2)).astype(np.float32)
    blot = np.asarray(Image.fromarray(blot).resize(PAGE, Image.Resampling.BILINEAR))
    arr += blot[..., None] * np.array([-0.8, -1.4, -3.0], np.float32) * (1.2 + 4.5 * paper.aging)
    yy, xx = np.ogrid[0:height, 0:width]
    edge = np.clip(0.07 - np.minimum(np.minimum(xx, width - 1 - xx) / width, np.minimum(yy, height - 1 - yy) / height), 0, None) / 0.07
    arr -= (edge**2)[..., None] * np.array([12, 18, 36], np.float32) * (0.35 + paper.aging)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


def _print_paper(base: Image.Image, paper: Paper, number: int, *, fax: bool, rng: random.Random) -> None:
    """종이에 인쇄된 것: 줄, 노트의 세로줄과 No. Date. 칸, 꽃이나 하트 그림. 팩스는 옅은 점선 줄만."""
    width, height = PAGE
    draw = ImageDraw.Draw(base)
    per_page = _per_page(paper)
    if paper.rule_kind == "none":  # 줄 없는 흰 종이: 인쇄된 것이 없다
        return
    if fax:
        for k in range(per_page):
            y = paper.top + (k + 1) * paper.line
            for x in range(paper.left - 20, width - paper.right + 20, 14):
                draw.rectangle((x, y, x + 2, y + 1), fill=96)
        if paper.date_at == "header" and number == 0:
            _header(draw, paper, fill=96)
        return

    overlay = Image.new("RGBA", PAGE, (0, 0, 0, 0))
    over = ImageDraw.Draw(overlay)
    rule = (*paper.rule, 205)
    for k in range(per_page):
        y = paper.top + (k + 1) * paper.line
        if paper.rule_kind == "dot":
            for x in range(paper.left - 24, width - paper.right + 24, 10):
                over.ellipse((x - 1.6, y - 1.6, x + 1.6, y + 1.6), fill=rule)
        elif paper.deco == "notebook":
            over.line((0, y, width, y), fill=rule, width=2)
        else:  # 테두리 안에서만
            over.line((max(paper.left - 40, 100), y, min(width - paper.right + 40, width - 100), y), fill=rule, width=2)
    if paper.margin_line:
        x = paper.left - 26
        over.line((x, 0, x, height), fill=(*paper.margin_line, 210), width=2)
    if paper.deco == "notebook":
        over.line((0, paper.top - 30, width, paper.top - 30), fill=(*paper.rule, 230), width=3)
        if number == 0:
            _header(over, paper, fill=(*paper.rule, 255))
    elif paper.deco == "flowers":
        over.rectangle((84, 150, width - 84, height - 92), outline=(*paper.rule, 200), width=2)
        over.rectangle((92, 158, width - 92, height - 100), outline=(*paper.rule, 140), width=1)
        _flowers(over, 120, 104, 1.0, rng)
        _flowers(over, width - 200, height - 180, 0.75, rng)
    elif paper.deco == "hearts":
        _hearts(over, rng, (60, 40, width - 60, paper.top - 50), 11)
        _hearts(over, rng, (60, height - paper.bottom + 40, width - 60, height - 40), 6)
    overlay = overlay.filter(ImageFilter.GaussianBlur(0.5))  # 인쇄된 것처럼 가장자리를 조금 무르게
    base.paste(Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB"))


def _header(draw: ImageDraw.ImageDraw, paper: Paper, fill) -> None:
    """1990년대 노트 맨 위의 인쇄된 No. Date. 칸 (손으로 쓴 날짜는 _page가 Date. 뒤에 쓴다)."""
    font = reply_jpg._load_font(24)
    y = paper.top - 66
    right = PAGE[0] - paper.right
    for label, x, length in (("No.", right - 470, 150), ("Date.", right - 250, 250)):
        draw.text((x, y), label, font=font, fill=fill, anchor="ls")
        start = x + font.getlength(label) + 6
        draw.line((start, y + 6, min(start + length, right), y + 6), fill=fill, width=2)


def _ellipse(cx: float, cy: float, rx: float, ry: float, angle: float, steps: int = 24) -> list[tuple[float, float]]:
    cos, sin = math.cos(angle), math.sin(angle)
    return [
        (cx + rx * math.cos(t) * cos - ry * math.sin(t) * sin, cy + rx * math.cos(t) * sin + ry * math.sin(t) * cos)
        for t in (2 * math.pi * k / steps for k in range(steps))
    ]


def _flowers(draw: ImageDraw.ImageDraw, x: float, y: float, scale: float, rng: random.Random) -> None:
    """1980년대 편지지 귀퉁이의 꽃 그림 (줄기, 잎, 다섯 잎 꽃 세 송이)."""
    leaf, stem = (146, 184, 136, 120), (150, 176, 130, 150)
    centers = [(x + 30 * scale, y + 10 * scale), (x + 92 * scale, y - 12 * scale), (x + 140 * scale, y + 30 * scale)]
    for cx, cy in centers:
        draw.line([(x + 70 * scale, y + 90 * scale), ((x + 70 * scale + cx) / 2, (y + 90 * scale + cy) / 2 + 8), (cx, cy)], fill=stem, width=2)
    for k in range(4):
        angle = rng.uniform(0, math.pi)
        draw.polygon(_ellipse(x + (40 + 30 * k) * scale, y + (60 + 8 * k) * scale, 16 * scale, 6 * scale, angle), fill=leaf)
    for index, (cx, cy) in enumerate(centers):
        petal = (238, 168, 186, 130) if index != 1 else (206, 176, 226, 130)
        turn = rng.uniform(0, math.pi)
        for k in range(5):
            angle = turn + 2 * math.pi * k / 5
            px, py = cx + math.cos(angle) * 13 * scale, cy + math.sin(angle) * 13 * scale
            draw.polygon(_ellipse(px, py, 12 * scale, 7.5 * scale, angle), fill=petal)
        draw.ellipse((cx - 5 * scale, cy - 5 * scale, cx + 5 * scale, cy + 5 * scale), fill=(246, 214, 120, 170))


def _hearts(draw: ImageDraw.ImageDraw, rng: random.Random, area: tuple[float, float, float, float], count: int) -> None:
    """2000년대 편지지의 하트와 별."""
    colors = [(246, 152, 184, 150), (146, 196, 238, 150), (250, 212, 116, 160), (196, 168, 232, 140)]
    for _ in range(count):
        cx, cy = rng.uniform(area[0], area[2]), rng.uniform(area[1], area[3])
        size, turn, color = rng.uniform(10, 22), rng.uniform(-0.5, 0.5), rng.choice(colors)
        if rng.random() < 0.6:
            points = [(16 * math.sin(t) ** 3, -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))) for t in (2 * math.pi * k / 40 for k in range(40))]
        else:
            points = [((1.0 if k % 2 == 0 else 0.45) * 16 * math.cos(math.pi / 2 + math.pi * k / 5), -(1.0 if k % 2 == 0 else 0.45) * 16 * math.sin(math.pi / 2 + math.pi * k / 5)) for k in range(10)]
        cos, sin = math.cos(turn), math.sin(turn)
        draw.polygon([(cx + (px * cos - py * sin) * size / 16, cy + (px * sin + py * cos) * size / 16) for px, py in points], fill=color)


def _folds(page: Image.Image, noise: np.random.Generator) -> Image.Image:
    """봉투에 넣느라 세 번 접은 자국: 접힌 곳의 밝은 줄과 그림자, 가운데 칸이 조금 어둡다."""
    arr = np.asarray(page).astype(np.float32)
    height = arr.shape[0]
    first, second = int(height / 3 + noise.normal(0, 5)), int(2 * height / 3 + noise.normal(0, 5))
    arr[first:second] -= 2.5
    for y in (first, second):
        arr[y - 1 : y + 1] += 13
        for depth in range(1, 9):
            arr[y + depth] -= 8 * (1 - depth / 9)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


# ---------------- 편지지에 붙인 사진 ----------------


def _photo_top(spot: Spot, paper: Paper) -> int:
    """사진 윗변의 y: 사진이 걸리는 첫 줄의 윗선에서 조금 내려온 곳."""
    return round(paper.top + spot.line * paper.line + PHOTO_TOP)


def _tape_photo(base: Image.Image, spot: Spot, paper: Paper, rng: random.Random) -> None:
    """종이에 사진을 붙인다: 옅은 그림자, 흰 테두리 사진, 위 두 귀퉁이의 종이테이프. 글씨는 이 위에 쓴다 (_page)."""
    x, y = spot.x, _photo_top(spot, paper)
    layer = base.convert("RGBA")
    shadow = Image.new("RGBA", spot.card.size, (60, 50, 40, 0))
    shadow.putalpha(spot.card.getchannel("A").point(lambda value: int(value * 0.32)))
    layer.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6)), (x + 5, y + 7))
    layer.alpha_composite(spot.card, (x, y))
    for center_x, turn in ((x + 26, 38), (x + spot.card.width - 26, -38)):
        tape = Image.new("RGBA", (104, 32), (236, 224, 188, 170))
        tape = tape.rotate(turn + rng.uniform(-6, 6), resample=Image.Resampling.BICUBIC, expand=True)
        layer.alpha_composite(tape, (round(center_x - tape.width / 2), max(0, round(y + 14 - tape.height / 2))))
    base.paste(layer.convert("RGB"))


def stack(images: list[Image.Image]) -> Image.Image:
    """여러 장을 위아래로 이어 한 장으로 (사이는 책상 색)."""
    width = max(image.width for image in images)
    height = sum(image.height for image in images) + GAP * (len(images) - 1)
    canvas = Image.new("RGB", (width, height), DESK)
    y = 0
    for image in images:
        canvas.paste(image.convert("RGB"), ((width - image.width) // 2, y))
        y += image.height + GAP
    return canvas


# ---------------- 팩스 ----------------


def _to_fax(page: Image.Image) -> Image.Image:
    """1240x1754 흰 페이지를 팩스 해상도(1728x2292)로 키우고 흑백 두 색으로 (회색이 망점이 되지 않게)."""
    height = FAX_PAGE[1]
    width = round(PAGE[0] * height / PAGE[1])
    canvas = Image.new("L", FAX_PAGE, 255)
    canvas.paste(page.resize((width, height), Image.Resampling.LANCZOS), ((FAX_PAGE[0] - width) // 2, 0))
    return canvas.point(lambda value: 0 if value < FAX_THRESHOLD else 255, mode="1")


def _fax_photo(page: Image.Image, spot: Spot, paper: Paper) -> None:
    """팩스 페이지의 사진 자리에 사진을 점으로 흑백을 나눠(디더링) 찍는다. 흰 테두리는 흰 종이와 같아 사진만 보인다.

    _to_fax가 편지지를 키운 비율과 자리(가운데 맞춤)를 그대로 따른다.
    """
    scale = FAX_PAGE[1] / PAGE[1]
    left = (FAX_PAGE[0] - round(PAGE[0] * scale)) // 2
    size = (round(spot.card.width * scale), round(spot.card.height * scale))
    card = spot.card.resize(size, Image.Resampling.LANCZOS)
    flat = Image.alpha_composite(Image.new("RGBA", size, (255, 255, 255, 255)), card).convert("L")
    dots = ImageOps.autocontrast(flat, cutoff=1).convert("1", dither=Image.Dither.FLOYDSTEINBERG)
    mask = card.getchannel("A").point(lambda value: 255 if value > 128 else 0)
    page.paste(dots, (left + round(spot.x * scale), round(_photo_top(spot, paper) * scale)), mask)
