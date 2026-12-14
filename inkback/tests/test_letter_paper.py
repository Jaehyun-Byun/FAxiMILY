# (2026-12-09) @Jaehyun-Byun 그 시절 편지지(letter_paper.py)가 해마다 맞는 편지지를 고르고, 편지지와 팩스 페이지를 정해진 크기로 그리고, 글이 길면 장을 늘리고, 같은 편지는 늘 같은 그림이 되는지 확인하는 테스트입니다. 동봉한 사진이 편지지 위 글 사이(사진 장면과 닮은 문단 옆)에 붙고, 그 옆 줄이 짧아지고, 팩스에도 같은 자리에 찍히는지도 봅니다.

from dataclasses import replace
from datetime import date

import numpy as np
import pytest
from PIL import Image

import letter_paper

SHORT = letter_paper.Letter(body="민지야, 반가워.\n편지 잘 받았어.", sign="1990년, 스물다섯의 선영이가", date="1990. 10. 3.")


@pytest.mark.parametrize("year, key", [(1981, "1980s"), (1989, "1980s"), (1990, "1990s"), (1999, "1990s"), (2000, "2000s"), (2002, "2000s")])
def test_paper_of_that_year(year, key):
    """1990년 전은 꽃 그림 편지지, 1990년대는 줄 노트, 2000년부터는 하트 편지지."""
    assert letter_paper.paper_for(year).key == key


def test_handwritten_date():
    """1980년대 편지지는 "1985년 3월 20일", 그 뒤는 "1997. 9. 9."로 쓴다."""
    assert letter_paper.date_text(date(1985, 3, 20), letter_paper.PAPERS["1980s"]) == "1985년 3월 20일"
    assert letter_paper.date_text(date(1997, 9, 9), letter_paper.PAPERS["1990s"]) == "1997. 9. 9."


@pytest.mark.parametrize("key", list(letter_paper.PAPERS))
def test_pages_have_fixed_sizes(key):
    """편지지는 A4 150dpi(1240x1754) RGB, 팩스는 표준 팩스(1728x2292) 1비트. 짧은 편지는 한 장이다."""
    paper = letter_paper.PAPERS[key]
    assert [(page.size, page.mode) for page in letter_paper.render(SHORT, paper, seed=1)] == [(letter_paper.PAGE, "RGB")]
    assert [(page.size, page.mode) for page in letter_paper.fax_pages(SHORT, paper, seed=1)] == [(letter_paper.FAX_PAGE, "1")]


def test_long_letter_takes_more_pages_and_fax_keeps_up():
    """글이 한 장을 넘으면 장이 늘어난다. 팩스도 같은 줄바꿈이라 장 수가 같다."""
    long = letter_paper.Letter(body="\n".join(["오늘은 하루 종일 비가 와서 창밖만 보다가 네 편지를 다시 꺼내 읽었어."] * 40), sign="선영이가")
    paper = letter_paper.PAPERS["1990s"]
    pages = letter_paper.render(long, paper, seed=3)
    assert len(pages) >= 2
    assert len(letter_paper.fax_pages(long, paper, seed=3)) == len(pages)
    joined = letter_paper.stack(pages)  # reply.jpg는 여러 장을 위아래로 잇고 장 사이에 틈을 둔다
    assert joined.size == (letter_paper.PAGE[0], letter_paper.PAGE[1] * len(pages) + letter_paper.GAP * (len(pages) - 1))


def test_same_letter_same_picture():
    """글자 흔들림과 종이 얼룩은 seed로 정한다. 같은 seed면 같은 그림, 다르면 다른 그림."""
    paper = letter_paper.PAPERS["2000s"]
    first = letter_paper.render(SHORT, paper, seed=7)[0].tobytes()
    assert letter_paper.render(SHORT, paper, seed=7)[0].tobytes() == first
    assert letter_paper.render(SHORT, paper, seed=8)[0].tobytes() != first


# 사진을 붙이는 편지: 셋째 문단(분식집)이 사진 장면과 닮았다
PHOTO_BODY = "\n".join(
    [
        "민지야, 편지 잘 받았어. 정말 반가웠어.",
        "어제는 동아리방에서 친구들이랑 밤새 기타를 쳤어. " * 3,
        "학교 앞 분식집에서 떡볶이를 먹다가 네 생각이 났어. " * 3,
        "그럼 이만 줄일게. 또 쓸게.",
    ]
)
BROWN = (150, 120, 90)


def photo_letter(**changes) -> letter_paper.Letter:
    photo = letter_paper.Snapshot(Image.new("RGB", (1200, 800), BROWN), caption="학교 앞 분식집에서", scene="학교 앞 분식집에서 떡볶이를 먹는 선영")
    fields = {"body": PHOTO_BODY, "sign": "1990년, 스물다섯의 선영이가", "date": "1990. 10. 3.", "photo": photo}
    return letter_paper.Letter(**{**fields, **changes})


def per_page(paper: letter_paper.Paper) -> int:
    return (letter_paper.PAGE[1] - paper.top - paper.bottom) // paper.line


def test_photo_is_taped_beside_the_matching_paragraph():
    """사진은 편지 뒤 따로 한 장이 아니라 편지지 위에 붙는다. 사진 장면(분식집)과 닮은 셋째 문단의 첫 줄 옆, 글 칸 오른쪽 (photo_at = "side")."""
    paper = replace(letter_paper.PAPERS["1990s"], photo_at="side")
    hand = letter_paper.hand_for(paper.key)
    _, spot = letter_paper.arrange(photo_letter(), paper, hand, seed=1)
    plain = letter_paper.layout(photo_letter(photo=None), paper, hand, seed=1)
    starts = [index for index, row in enumerate(plain[0]) if row.indent > 0]  # 문단 첫 줄은 들여 쓴다
    assert (spot.page, spot.line) == (0, starts[2])
    assert spot.x + spot.card.width > letter_paper.PAGE[0] - paper.right  # 오른쪽 여백으로 조금 비어져 나간다
    assert [("".join(ch for ch, _ in row.chars)) for row in spot.caption] == ["학교 앞 분식집에서"]


@pytest.mark.parametrize("key", list(letter_paper.PAPERS))
def test_lines_beside_the_photo_are_short_and_sign_goes_below(key):
    """사진 옆 줄은 사진 왼쪽까지만 쓴다. 오른쪽 끝에 쓰는 날짜와 서명은 사진 밑으로 내려가고, 사진 밑 글과 한 줄 띄운다 (photo_at = "side")."""
    paper = replace(letter_paper.PAPERS[key], photo_at="side")
    hand = letter_paper.hand_for(paper.key)
    pages, spot = letter_paper.arrange(photo_letter(date=letter_paper.date_text(date(1990, 10, 3), paper)), paper, hand, seed=1)
    narrow = spot.x - letter_paper.PHOTO_GAP - paper.left
    for index, row in enumerate(pages[0]):
        if spot.covers(index, per_page(paper)):
            assert row.align == "left" and row.indent + sum(hand.advance(ch) for ch, _ in row.chars) <= narrow
        if row.kind in ("date", "sign"):
            assert index > spot.line + spot.lines


def test_photo_never_crosses_a_page():
    """사진을 붙일 문단이 장 끝 무렵에서 시작하면, 사진을 위로 올려 그 장 끝에 맞춘다 (두 장에 걸치지 않는다, photo_at = "side")."""
    paper = replace(letter_paper.PAPERS["1990s"], photo_at="side")
    hand = letter_paper.hand_for(paper.key)
    body = "\n".join(["오늘은 하루 종일 비가 와서 창밖만 보다가 네 편지를 다시 꺼내 읽었어."] * 10 + ["학교 앞 분식집에서 떡볶이를 먹었어.", "또 쓸게."])
    _, spot = letter_paper.arrange(photo_letter(body=body), paper, hand, seed=2)
    plain = [row for page in letter_paper.layout(photo_letter(body=body, photo=None), paper, hand, seed=2) for row in page]
    anchor = [index for index, row in enumerate(plain) if row.indent > 0][10]  # 분식집 문단의 첫 줄
    assert anchor + spot.lines > per_page(paper)  # 그 자리에서는 장 밖으로 나간다
    assert (spot.page, spot.line + spot.lines) == (0, per_page(paper))


def test_photo_on_paper_and_fax_without_extra_page():
    """글 옆에 사진을 붙이면(photo_at = "side") 짧은 편지는 한 장이다. 편지지에는 사진이 그대로, 팩스에는 같은 자리에 점으로 찍힌 사진이 있다."""
    paper = replace(letter_paper.PAPERS["1990s"], photo_at="side")
    letter = photo_letter()
    _, spot = letter_paper.arrange(letter, paper, letter_paper.hand_for(paper.key), seed=1)
    pages = letter_paper.render(letter, paper, seed=1)
    fax = letter_paper.fax_pages(letter, paper, seed=1)
    assert [page.size for page in pages] == [letter_paper.PAGE]
    assert [(page.size, page.mode) for page in fax] == [(letter_paper.FAX_PAGE, "1")]

    center = (spot.x + spot.card.width // 2, paper.top + spot.line * paper.line + letter_paper.PHOTO_TOP + spot.card.height // 2)
    assert all(abs(got - want) < 30 for got, want in zip(pages[0].getpixel(center), BROWN))
    scale = letter_paper.FAX_PAGE[1] / letter_paper.PAGE[1]
    left = (letter_paper.FAX_PAGE[0] - round(letter_paper.PAGE[0] * scale)) // 2
    box = [left + round((center[0] - 60) * scale), round((center[1] - 40) * scale), left + round((center[0] + 60) * scale), round((center[1] + 40) * scale)]
    white = np.asarray(fax[0].crop(box).convert("L")) > 127
    assert (~white).sum() > white.size / 2  # 갈색 사진이 검은 점으로 찍혔다


def test_each_person_keeps_one_hand():
    """(2026-12-10) 답장하는 사람마다 fonts/의 나눔손글씨 하나를 정해 늘 그 글씨체로 쓴다. hands.json에 적은 사람은 그 글꼴."""
    assert letter_paper.hand_of("p01") == "나눔손글씨 대광유리.ttf"
    assert letter_paper.hand_of("p02") == "나눔손글씨 강인한 위로.ttf"
    assert letter_paper.hand_of("r07") == letter_paper.hand_of("r07") in letter_paper.HANDS  # 적지 않은 사람도 늘 같은 하나
    assert all((letter_paper.HAND_DIR / name).is_file() for name in letter_paper.HANDS)
    for year in (1985, 1997, 2004):  # 시대가 바뀌어도 같은 사람은 같은 글씨체
        paper = letter_paper.with_hand(letter_paper.paper_for(year), "p02")
        hand = letter_paper.hand_for(paper.key, hand=paper.hand)
        assert hand.names[0] == "나눔손글씨 강인한 위로.ttf"
        small = letter_paper.hand_for(paper.key, scale=letter_paper.CAPTION_SCALE, hand=paper.hand)
        assert small.names[0] == hand.names[0]  # 사진 밑 작은 글씨도 같은 사람의 글씨
