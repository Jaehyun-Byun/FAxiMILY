# (2026-12-10) @Jaehyun-Byun 편지지 고르기와 받는 사람 맞추기 시험: 엄마와 아빠에게 어울리는 편지지, 짧은 텀에는 같은 편지지를 이어 쓰고 긴 텀에는 바꾸는지, 답장 지시문(v5)이 편지 쓴 사람과 답장하는 부모의 성별에 맞춰 말의 거리를 정하는지 본다. Claude와 Gemini는 부르지 않는다.
from datetime import date

import pytest

import config
import data_shapes
import letter_paper
import materials_loader
import run_folder
from conftest import make_request
from steps import step1_read_child_letter, step2_decide_parent_age, step3_search_memories, step4_build_prompt, step8_render_handwriting
from steps import step9_remember_letters

V5 = data_shapes.Settings(reply_prompt="reply_v5.txt", effort="high", photo="never")


@pytest.mark.parametrize(("year", "key"), [(1985, "1980s_man"), (1996, "1990s_man"), (2003, "2000s_man")])
def test_fathers_get_plain_paper(year, key):
    """아빠는 같은 시대의 무늬 없는 편지지(꽃, 하트 없이), 엄마는 그대로."""
    paper = letter_paper.paper_for(year, "man")
    assert paper.key == key and paper.who == "man" and paper.era == key.split("_")[0]
    assert paper.deco not in ("flowers", "hearts")
    assert letter_paper.paper_for(year).who == "woman" and letter_paper.paper_for(year, "woman") == letter_paper.paper_for(year)


def test_sheets_follow_who():
    """papers.json의 who에 맞는 빈 편지지만 고른다. 지금 그림 4장은 꽃, 곰과 토끼 그림이라 엄마의 것이다."""
    assert letter_paper.sheets("1990s", "woman") == letter_paper.sheets("1990s")
    assert all(spec["who"] == "woman" for spec in letter_paper.sheets("1990s"))
    assert letter_paper.sheets("1990s_man", "man") == []
    father = letter_paper.on_sheet(letter_paper.paper_for(1996, "man"), seed=3)
    assert father.sheet == "" and father.name == "1990s_man"  # 아빠 그림이 없으면 코드로 그린 무늬 없는 편지지


@pytest.fixture
def three_sheets(monkeypatch):
    specs = [{"name": f"1990s_{n}", "file": f"1990s_{n}.jpg", "first": 160, "step": 60.0, "count": 20, "left": 120, "right": 1110} for n in (1, 2, 3)]
    monkeypatch.setattr(letter_paper, "sheets", lambda key, who="": specs)
    return specs


def test_keep_the_same_sheet_for_a_short_gap(three_sheets):
    paper = letter_paper.paper_for(1996)
    for seed in range(6):
        assert letter_paper.pick_sheet(paper, seed, last="1990s_2", keep=True)["name"] == "1990s_2"
        assert letter_paper.on_sheet(paper, seed, last="1990s_2", keep=True).name == "1990s_2"


def test_change_the_sheet_after_a_long_gap(three_sheets):
    paper = letter_paper.paper_for(1996)
    assert {letter_paper.pick_sheet(paper, seed, last="1990s_2")["name"] for seed in range(6)} == {"1990s_1", "1990s_3"}
    # 지난번 것이 이 시대에 없으면(시대가 바뀌었으면) 그냥 새로 고른다
    assert letter_paper.pick_sheet(paper, 0, last="1980s_1", keep=True)["name"] == "1990s_1"


@pytest.mark.parametrize(
    ("last", "day", "keep"),
    [(date(1997, 9, 9), date(1997, 9, 23), True), (date(1997, 9, 9), date(1997, 10, 24), True),
     (date(1997, 9, 9), date(1997, 10, 25), False), (None, date(1997, 9, 9), False), (date(1997, 9, 9), date(1997, 9, 1), False)],
)
def test_keeps_paper_counts_the_parents_days(last, day, keep):
    assert letter_paper.keeps_paper(last, day, 45) is keep


def history_with(paper: str, as_of: date) -> data_shapes.History:
    exchange = data_shapes.Exchange(n=1, run_id="r1", sent_on=date(2026, 12, 1), as_of=as_of, parent_age=25, letter="안녕", reply="반가워", paper=paper)
    return data_shapes.History(thread="p02", family_id="p02", exchanges=[exchange])


def test_step8_reads_the_last_paper_from_the_thread(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PAPER_KEEP_DAYS", 45)
    assert step8_render_handwriting.last_paper(tmp_path, date(1996, 11, 1)) == ("", False)
    (tmp_path / "history.json").write_text(history_with("1990s_man", date(1996, 10, 20)).model_dump_json(), encoding="utf-8")
    assert step8_render_handwriting.last_paper(tmp_path, date(1996, 11, 1)) == ("1990s_man", True)
    assert step8_render_handwriting.last_paper(tmp_path, date(1997, 3, 1)) == ("1990s_man", False)


def test_step9_remembers_the_paper(tmp_path):
    assert step9_remember_letters.paper_used(tmp_path) == ""
    (tmp_path / "paper.json").write_text('{"paper": "1990s_2"}', encoding="utf-8")
    assert step9_remember_letters.paper_used(tmp_path) == "1990s_2"


def v5_text(family_id: str, child_age: int, letter: str) -> str:
    family = materials_loader.load_family(family_id)
    request = make_request(family_id=family_id, child_age=child_age, settings=V5)
    run_dir = run_folder.create(request, family, letter_text=letter)
    for step in (step1_read_child_letter, step2_decide_parent_age, step3_search_memories):
        assert run_folder.run_step(step, run_dir).status == "done", step.NAME
    step4_build_prompt.run(run_dir)
    text = run_folder.read(run_dir, "prompt.txt")
    assert "{{" not in text and "{%" not in text and "\n\n\n" not in text
    return text


def test_father_writes_to_a_young_woman_with_care(runs_dir):
    """아빠(오상훈)가 같은 나이 여자 서윤에게: 예의를 지키고, 호감이나 외모 이야기를 막는다."""
    text = v5_text("p02", 25, "상훈이에게\n안녕, 나는 서윤이야. 요즘 회사 일이 너무 힘들어.")
    assert "[받는 사람에게 맞추기]\n편지를 쓴 서윤: 같은 나이의 여자. 답장하는 너: 남자." in text
    assert "같은 나이 이성에게 쓰는 편지다. 처음 편지를 받은 이성이니" in text
    assert "호감, 연애 감정, 만나자는 말, 외모나 몸에 대한 말은 쓰지 않는다." in text
    assert "든든하게 한마디 한다" in text and "동성 친구" not in text


def test_mother_writes_to_a_young_woman_like_a_friend(runs_dir):
    text = v5_text("p01", 25, "미정이에게\n안녕, 나는 서윤이야.")
    assert "편지를 쓴 서윤: 같은 나이의 여자. 답장하는 너: 여자." in text
    assert "같은 나이 동성 친구에게 쓰는 편지다." in text and "여자 친구끼리 수다 떨듯" in text
    assert "이성에게" not in text


def test_writer_gender_can_be_set(runs_dir, monkeypatch):
    """config.WRITER_GENDER가 있으면 데이터(딸)보다 앞선다: 남자 서윤에게 쓰는 아빠는 동성 친구처럼."""
    monkeypatch.setattr(config, "WRITER_GENDER", "남자")
    text = v5_text("p02", 25, "상훈이에게\n안녕, 나는 서윤이야.")
    assert "편지를 쓴 서윤: 같은 나이의 남자. 답장하는 너: 남자." in text and "남자 친구끼리처럼" in text


def test_plain_paper_has_nothing_printed():
    """흰 종이(config.PAPER = "plain", 2026-12-10): 줄과 그림 없이 쓰고, 날짜는 끝 서명 줄에만. 글씨체는 그대로."""
    for who in ("woman", "man"):
        paper = letter_paper.on_plain(letter_paper.with_hand(letter_paper.paper_for(1996, who), "p02"))
        assert paper.rule_kind == "none" and paper.deco == "" and paper.margin_line is None and paper.sheet == ""
        assert paper.date_at == "end" and paper.name == "plain" and paper.hand.endswith(letter_paper.hand_of("p02"))
        letter = letter_paper.Letter(body="서윤에게\n" + "가나다라마바사 아자차카타파하. " * 40, sign="1996년 10월 상훈이가")
        pages, texts, _ = letter_paper.draw(letter, paper, seed=1)
        assert pages and texts[-1].endswith("1996년 10월 상훈이가")


def test_blank_paper_is_pure_white():
    """완전 백지(config.PAPER = "blank"): 글씨가 없는 곳은 모두 새하얗다 (종이 결, 얼룩, 접힌 자국 없음)."""
    paper = letter_paper.on_blank(letter_paper.with_hand(letter_paper.paper_for(1999), "p01"))
    assert paper.clean and paper.name == "blank" and paper.rule_kind == "none"
    pages, _, _ = letter_paper.draw(letter_paper.Letter(body="서윤에게\n안녕.", sign="1999년 12월 미정이가"), paper, seed=1)
    corner = pages[0].crop((0, 0, 100, 100)).getextrema()
    assert all(low == high == 255 for low, high in corner)


def test_reply_picture_is_gray_unless_color_is_asked(tmp_path, monkeypatch):
    """팩스가 흑백으로만 뽑으므로 reply.jpg는 흑백이 기본이다. INKBACK_REPLY_COLOR=color면 색 그대로 (2026-12-10)."""
    import reply_jpg
    from PIL import Image

    monkeypatch.setattr(config, "REPLY_COLOR", "gray")
    with Image.open(reply_jpg.save(tmp_path, "서윤에게\n안녕.")) as picture:
        assert picture.mode == "L"
    monkeypatch.setattr(config, "REPLY_COLOR", "color")
    with Image.open(reply_jpg.save(tmp_path, "서윤에게\n안녕.")) as picture:
        assert picture.mode == "RGB"


def test_mothers_hand_is_a_little_smaller():
    """미정(p01)의 글씨는 조금 작게 (HAND_SIZE, 2026-12-10). 상훈(p02)도 2026-12-11부터 엄마만큼 작게."""
    mother = letter_paper.with_hand(letter_paper.paper_for(1999), "p01")
    father = letter_paper.with_hand(letter_paper.paper_for(1996, "man"), "p02")
    assert mother.hand_scale < 1.0 and father.hand_scale < 1.0
    big = letter_paper.hand_for(mother.key, hand=mother.hand)
    small = letter_paper.hand_for(mother.key, scale=mother.hand_scale, hand=mother.hand)
    assert small.advance("가") < big.advance("가")




def test_photo_on_its_own_page_with_sign_below():
    """첫 장(들)은 편지글, 그다음 장 맨 위에 사진을 글 칸 폭으로 가로로 꽉 채워 붙이고, 날짜와 서명은 사진 밑에 쓴다 (2026-12-11)."""
    from PIL import Image
    import letter_paper as lp

    for paper in (lp.on_blank(lp.with_hand(lp.paper_for(1999, "woman"), "p01")), lp.on_blank(lp.with_hand(lp.paper_for(1996, "man"), "p02"))):
        assert paper.photo_at == "end"
        snap = lp.Snapshot(Image.new("RGB", (900, 600), (120, 120, 120)), caption="사진 밑 글", scene="골목")
        letter = lp.Letter(body="가나다라 마바사 " * 20, sign="1999년 12월 미정이가", photo=snap)
        hand = lp.hand_for(paper.key, scale=paper.hand_scale, hand=paper.hand)
        pages, spot = lp.arrange(letter, paper, hand, 7)
        per = lp._per_page(paper)
        assert len(pages) == 2 and (spot.page, spot.line) == (1, 0)
        assert all(row.kind in ("body", "blank") for row in pages[0])  # 첫 장은 편지글만
        sign = [i for i, row in enumerate(pages[1]) if row.kind == "sign"]
        assert sign and sign[0] >= spot.lines  # 서명은 사진과 사진 밑 글 아래
        assert spot.card.width >= (lp.PAGE[0] - paper.left - paper.right) * 0.95  # 가로로 꽉
