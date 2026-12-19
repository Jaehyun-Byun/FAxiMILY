# (2026-12-04) @Jaehyun-Byun 8단계 손글씨 렌더(2026-12-08에 7단계에서 옮겼다)가 답장을 편지 순서(본문, 서명, P.S.)로 놓고, 서명에 그해와 그 나이와 이름을 쓰고, 그 시절 편지지 그림(reply.jpg)과 팩스 파일을 만드는지 확인하는 테스트입니다.

import numpy as np
import pytest
from PIL import Image, ImageSequence

import data_shapes
import fax_tiff
import letter_paper
import reply_jpg
import run_folder
from steps import step1_read_child_letter, step2_decide_parent_age, step8_render_handwriting

REPLY = {"body": "민지야, 괜찮아.\n천천히 해.", "ps": "너는 요즘 잠은 좀 자니?", "cited": []}
PHOTO = {"wanted": True, "caption": "학교 앞 분식집에서", "date_stamp": "'95 5 2", "file": "photo.jpg", "made_by": "시험"}


def ready_run(new_run, *, photo=None, **changes):
    """7단계까지 끝난 실행 폴더 (답장은 짧은 가짜, 사진은 photo를 주면 붙인다)."""
    run_dir = new_run(**changes)
    for step in (step1_read_child_letter, step2_decide_parent_age):
        run_folder.run_step(step, run_dir)
    run_folder.write(run_dir, "reply.json", REPLY)
    run_folder.write(run_dir, "photo.json", photo or data_shapes.Photo())
    return run_dir


def fax_pages(run_dir):
    with Image.open(run_dir / fax_tiff.FILENAME) as fax:
        assert fax.info["compression"] == "group4"
        return [page.copy() for page in ImageSequence.Iterator(fax)]


def test_letter_order_and_signature(new_run):
    """시험 가족은 1970년생 김영희. 자녀가 25살이면 1995년의 스물다섯 영희가 쓴다. 자녀인 줄 모르므로 "엄마가"로 서명하지 않는다."""
    text = step8_render_handwriting.compose(ready_run(new_run, child_age=25))
    assert text == "민지야, 괜찮아.\n천천히 해.\n\n1995년 영희가\n\nP.S. 너는 요즘 잠은 좀 자니?"


@pytest.mark.parametrize(
    "full_name, signed",
    [("김미정", "미정이가"), ("박선영", "선영이가"), ("이수지", "수지가"), ("김영희", "영희가"), ("남궁민수", "남궁민수가"), ("윤", "윤이가")],
)
def test_signature_uses_given_name(full_name, signed):
    """세 글자 이름은 성을 떼고, 받침이 있으면 "이가", 없으면 "가"."""
    assert step8_render_handwriting._signed_name(full_name) == signed


def test_run_writes_letter_picture_and_fax(new_run):
    """reply.md(편지 모양 글), reply.jpg(그 시절 편지지), fax_out.tiff(팩스 흑백)를 만든다. 60살 자녀면 2030년의 예순 영희가 쓴다."""
    run_dir = ready_run(new_run, child_age=60, relation="어머님")
    out = step8_render_handwriting.run(run_dir)

    assert out.name == reply_jpg.FILENAME
    text = (run_dir / "reply.md").read_text(encoding="utf-8")
    assert "2030년 영희가" in text and "어머님" not in text
    with Image.open(out) as picture:
        assert (picture.format, picture.mode) == ("JPEG", "L")  # 흑백 (2026-12-10, config.REPLY_COLOR)
        assert picture.size == letter_paper.PAGE  # 짧은 답장은 편지지 한 장
        assert picture.convert("L").getextrema()[0] < 120  # 빈 종이가 아니라 글씨가 찍혔다
    pages = fax_pages(run_dir)
    assert [(page.size, page.mode) for page in pages] == [(letter_paper.FAX_PAGE, "1")]
    assert not (run_dir / "letter.png").exists()


def test_photo_is_taped_on_the_letter(new_run):
    """7단계가 사진을 그렸으면 편지지에 테이프로 붙인다. 2026-12-11부터 첫 장은 편지글, 둘째 장 맨 위에 사진을 글 칸 폭으로 붙이고
    날짜와 서명은 그 밑에 쓴다. 짧은 답장이어도 편지지 두 장, 팩스도 두 장이다."""
    run_dir = ready_run(new_run, photo=PHOTO)
    Image.new("RGB", (1200, 800), (150, 120, 90)).save(run_dir / "photo.jpg")
    step8_render_handwriting.run(run_dir)

    with Image.open(run_dir / reply_jpg.FILENAME) as picture:
        assert picture.size == (letter_paper.PAGE[0], letter_paper.PAGE[1] * 2 + letter_paper.GAP)
        pixels = np.asarray(picture).astype(int)
    first, second = pixels[: letter_paper.PAGE[1]], pixels[letter_paper.PAGE[1] + letter_paper.GAP :]
    brown = lambda part: (np.abs(part - 125) < 20).sum()  # 갈색 사진 (150, 120, 90)은 흑백으로 밝기 125쯤
    assert brown(first) < 5_000 and brown(second) > 200_000  # 사진은 둘째 장에 글 칸 폭으로 크게
    assert [page.size for page in fax_pages(run_dir)] == [letter_paper.FAX_PAGE] * 2


def test_example_photo_without_file_is_skipped(new_run):
    """'예시로 채우기'의 photo.json은 사진 파일이 없다. 그때는 사진 없이 편지만 그린다."""
    run_dir = ready_run(new_run, photo={**PHOTO, "file": ""})
    step8_render_handwriting.run(run_dir)
    assert len(fax_pages(run_dir)) == 1


def test_same_run_draws_the_same_letter(new_run):
    """글자 흔들림은 실행 이름으로 정한다. 같은 실행을 다시 그리면 같은 그림이 나온다."""
    run_dir = ready_run(new_run)
    step8_render_handwriting.run(run_dir)
    first = (run_dir / reply_jpg.FILENAME).read_bytes()
    step8_render_handwriting.run(run_dir)
    assert (run_dir / reply_jpg.FILENAME).read_bytes() == first
