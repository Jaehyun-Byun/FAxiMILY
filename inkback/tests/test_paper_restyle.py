# (2026-12-10) @Jaehyun-Byun Gemini 편지지(letter_papers/)와 손글씨 다듬기(paper_restyle) 시험. Gemini와 Claude는 부르지 않고 대신 답한다.
import io

from PIL import Image

import image_api
import letter_paper
import paper_restyle


def test_every_era_has_a_gemini_sheet():
    for key in ("1980s", "1990s", "2000s"):
        found = letter_paper.sheets(key)
        assert found, key
        for spec in found:
            assert spec["count"] >= 15 and 40 <= spec["step"] <= 80 and spec["left"] < spec["right"]


def test_writing_on_a_sheet_uses_its_lines():
    paper = letter_paper.on_sheet(letter_paper.paper_for(1996), seed=3)
    spec = letter_paper.sheets("1990s")[3 % len(letter_paper.sheets("1990s"))]
    assert paper.sheet.endswith(".jpg") and paper.date_at == "end"
    assert letter_paper._per_page(paper) == spec["count"]
    letter = letter_paper.Letter(body="서윤에게\n" + "가나다라마바사 아자차카타파하. " * 60, sign="1996년 10월 순영이가")
    pages, texts, spot = letter_paper.draw(letter, paper, seed=3)
    assert spot is None and len(pages) == len(texts) >= 2
    assert all(page.size == letter_paper.PAGE for page in pages)
    assert texts[0].startswith("서윤에게") and texts[-1].endswith("1996년 10월 순영이가")
    fax = letter_paper.fax_of(pages[0], None, paper)
    assert fax.mode == "1" and fax.size == letter_paper.FAX_PAGE


def test_match_ignores_spaces_and_quote_shapes():
    assert paper_restyle.match('서윤에게\n"잘 지내?"', "서윤에게 “잘지내?”") == 1.0
    assert paper_restyle.match("서윤에게 잘 지내?", "서윤에게 잘 있어?") < paper_restyle.config.RESTYLE_MIN_MATCH


def _jpeg(color):
    buffer = io.BytesIO()
    Image.new("RGB", (300, 400), color).save(buffer, format="JPEG")
    return buffer.getvalue()


def test_restyled_page_is_used_only_when_the_text_stayed(monkeypatch):
    page = Image.new("RGB", letter_paper.PAGE, "white")
    monkeypatch.setattr(image_api, "generate", lambda prompt, **kw: (_jpeg("red"), "image/jpeg"))
    reads = iter(["서윤에게 잘 지내니? 나는 잘 지내.", "전혀 다른 글자가 적혀 있다"])
    monkeypatch.setattr(paper_restyle, "read_back", lambda picture: next(reads))
    pages, report = paper_restyle.restyle_pages([page], ["서윤에게\n잘 지내니? 나는 잘 지내."], year=1996, age=25)
    assert report[0]["used"] == "restyled" and pages[0].getpixel((10, 10))[0] > 200 and pages[0].size == letter_paper.PAGE
    pages, report = paper_restyle.restyle_pages([page], ["서윤에게\n잘 지내니? 나는 잘 지내."], year=1996, age=25)
    assert report[0]["used"] == "original" and pages[0] is page


def test_gemini_failure_keeps_the_page(monkeypatch):
    def broken(prompt, **kw):
        raise image_api.ImageError("막힘")

    monkeypatch.setattr(image_api, "generate", broken)
    page = Image.new("RGB", letter_paper.PAGE, "white")
    pages, report = paper_restyle.restyle_pages([page], ["서윤에게"], year=1985, age=25)
    assert pages[0] is page and report[0]["used"] == "original" and "막힘" in report[0]["why"]


def test_no_restyle_without_key_or_in_fake_mode(monkeypatch):
    settings = paper_restyle.data_shapes.Settings()
    monkeypatch.setattr(paper_restyle.config, "RESTYLE", True)  # conftest가 끈 것을 이 시험에서만 켠다
    assert not paper_restyle.wanted(settings)  # 테스트는 GEMINI_API_KEY를 뺀다 (conftest)
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    assert paper_restyle.wanted(settings)
    assert not paper_restyle.wanted(paper_restyle.data_shapes.Settings(fake=True))


def test_later_pages_copy_page_one_and_all_fall_back_together(monkeypatch):
    """(2026-12-10) 장마다 글씨체가 바뀌지 않게: 2장은 1장의 다듬은 그림을 함께 보내고, 한 장이라도 떨어지면 모두 다듬기 전 장."""
    sent = []

    def fake(prompt, *, reference, aspect):
        sent.append(len(reference))
        return _jpeg("red"), "image/jpeg"

    monkeypatch.setattr(image_api, "generate", fake)
    pages = [Image.new("RGB", letter_paper.PAGE, "white") for _ in range(2)]
    reads = iter(["서윤에게 첫 장", "둘째 장"])
    monkeypatch.setattr(paper_restyle, "read_back", lambda picture: next(reads))
    done, report = paper_restyle.restyle_pages(pages, ["서윤에게\n첫 장", "둘째 장"], year=1996, age=25)
    assert sent == [1, 2] and [r["used"] for r in report] == ["restyled", "restyled"] and done[1] is not pages[1]
    reads = iter(["서윤에게 첫 장", "전혀 다른 글자들이 가득하다"])
    done, report = paper_restyle.restyle_pages(pages, ["서윤에게\n첫 장", "둘째 장"], year=1996, age=25)
    assert done == pages and [r["used"] for r in report] == ["original", "original"]
