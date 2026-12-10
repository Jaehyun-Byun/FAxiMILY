# (2026-12-06) 최종 답장을 JPG 이미지(reply.jpg)로 저장하는 기능이 손글씨 렌더 단계(2026-12-08부터 8단계)를 해치지 않고 동작하는지 확인하는 테스트입니다.

import pytest
from PIL import Image

import data_shapes
import fax_tiff
import letter_paper
import reply_jpg
import run_engine
import run_folder
from conftest import FAKE
from steps import step1_read_child_letter, step2_decide_parent_age, step8_render_handwriting

REPLY = {
    "body": "민지야, 괜찮아.\n천천히 해.\n\n엄마도 스물다섯 살 때 그랬어. 밥은 꼭 챙겨 먹어.",
    "ps": "너는 요즘 잠은 좀 자니?",
    "cited": [],
}


def ready_run(new_run, **changes):
    """7단계까지 끝난 실행 폴더 (사진은 붙이지 않는다)."""
    run_dir = new_run(**changes)
    for step in (step1_read_child_letter, step2_decide_parent_age):
        run_folder.run_step(step, run_dir)
    run_folder.write(run_dir, "reply.json", REPLY)
    run_folder.write(run_dir, "photo.json", data_shapes.Photo())
    return run_dir


def test_step8_saves_reply_jpg_alongside_reply_md(new_run):
    """8단계는 reply.jpg(그 시절 편지지)를 돌려주면서 같은 폴더에 reply.md와 팩스 파일도 남긴다."""
    run_dir = ready_run(new_run, child_age=25)
    out = step8_render_handwriting.run(run_dir)

    assert out.name == reply_jpg.FILENAME
    assert (run_dir / "reply.md").is_file()
    jpg_path = run_dir / reply_jpg.FILENAME
    fax_path = run_dir / fax_tiff.FILENAME
    assert jpg_path.is_file()
    assert fax_path.is_file()

    with Image.open(jpg_path) as img:
        assert img.format == "JPEG"
        assert img.mode == "L"  # 팩스가 흑백으로만 뽑으므로 답장 그림도 흑백 (2026-12-10)
        assert img.width == reply_jpg.PAGE_WIDTH == letter_paper.PAGE[0]
        assert img.height >= reply_jpg.MIN_PAGE_HEIGHT
        # 배경색만 있는 빈 이미지가 아니라 실제 글자 잉크가 찍혔는지 확인한다
        extrema = img.convert("L").getextrema()
        assert extrema[0] < 120

    with Image.open(fax_path) as img:
        assert img.format == "TIFF"
        assert img.mode == "1"
        assert img.size == (fax_tiff.PAGE_WIDTH, fax_tiff.PAGE_HEIGHT)
        assert img.info["compression"] == "group4"


def test_run_engine_creates_reply_jpg(new_run):
    """엔진을 끝까지 돌리면 기존 산출물과 함께 reply.jpg가 자동으로 저장된다."""
    run_dir = new_run(settings=FAKE)
    results = run_engine.run(run_dir)

    assert all(result.status == "done" for _, result in results)
    assert (run_dir / "reply.md").is_file()
    assert (run_dir / reply_jpg.FILENAME).is_file()
    assert (run_dir / fax_tiff.FILENAME).is_file()
    assert not (run_dir / "letter.png").exists()


def test_fax_tiff_is_one_white_page_without_decorations(new_run):
    run_dir = ready_run(new_run, child_age=25)
    text = step8_render_handwriting.compose(run_dir)
    image = fax_tiff.render(text)

    assert image.mode == "1"
    assert image.size == (1728, 2292)
    assert image.getpixel((20, 20)) == 255
    assert image.getbbox() == (0, 0, 1728, 2292)


def test_fax_tiff_paginates_long_reply_instead_of_crashing(new_run):
    """30pt로도 1장을 넘는 긴 답장은 실패하지 않고 여러 페이지 흑백 Group 4 TIFF로 저장된다."""
    paragraph = "그날 밤에는 창문 밖에 비가 부슬부슬 내렸고 라디오에서는 조용한 노래가 흘러나왔다. " * 8
    text = "\n\n".join([paragraph] * 10) + "\n\n1997년, 스물여섯의 순영이가"
    run_dir = new_run()
    out = fax_tiff.save(run_dir, text)

    with Image.open(out) as img:
        assert img.format == "TIFF"
        assert img.mode == "1"
        assert img.info["compression"] == "group4"
        assert getattr(img, "n_frames", 1) >= 2


def test_long_letter_expands_height():
    """긴 편지(v4 1000자 이상)도 잘리지 않고 세로 높이가 자연스럽게 늘어난다."""
    paragraph = "그날 밤에는 창문 밖에 비가 부슬부슬 내렸고 라디오에서는 조용한 노래가 흘러나왔다. " * 6
    text = "\n\n".join([paragraph] * 7) + "\n\n1997년, 스물여섯의 순영이가"
    image = reply_jpg.render(text)

    assert image.width == reply_jpg.PAGE_WIDTH
    assert image.height > reply_jpg.MIN_PAGE_HEIGHT


def test_split_parts_with_and_without_ps():
    with_ps = "첫 문단\n\n둘째 문단\n\n1995년, 스물다섯의 영희가\n\nP.S. 밥은 먹었니?"
    body, sign, ps = reply_jpg._split_parts(with_ps)
    assert body == ["첫 문단", "둘째 문단"]
    assert sign == "1995년, 스물다섯의 영희가"
    assert ps == "P.S. 밥은 먹었니?"

    without_ps = "첫 문단\n\n1997년, 스물여섯의 순영이가"
    body2, sign2, ps2 = reply_jpg._split_parts(without_ps)
    assert body2 == ["첫 문단"]
    assert sign2 == "1997년, 스물여섯의 순영이가"
    assert ps2 == ""


def test_cli_converts_existing_run_folder(new_run, capsys):
    """이미 reply.md가 있는 실행 폴더도 reply_jpg.py 명령으로 JPG를 만들 수 있다."""
    run_dir = ready_run(new_run, child_age=25)
    run_folder.write(run_dir, "reply.md", step8_render_handwriting.compose(run_dir) + "\n")
    assert not (run_dir / reply_jpg.FILENAME).exists()

    assert reply_jpg.main([str(run_dir)]) == 0
    assert (run_dir / reply_jpg.FILENAME).is_file()
    assert reply_jpg.FILENAME in capsys.readouterr().out


def test_empty_text_raises(new_run):
    with pytest.raises(ValueError, match="비어"):
        reply_jpg.save(new_run(), "   \n")
