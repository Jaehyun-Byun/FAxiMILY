# (2026-12-09) @Jaehyun-Byun 7단계 사진 부록이 사진을 같이 넣는다는 답장에만 그 시절 사진(photo.jpg)을 남기고, 이미지 모델 키가 없으면 대역이 사진 자리를 그리고, 그림이 막혀도 편지를 멈추지 않는지 확인하는 테스트입니다. 진짜 이미지 모델은 부르지 않습니다 (image_api.generate를 바꿔 끼운다).

import io
import re
from datetime import date
from types import SimpleNamespace

import pytest
from PIL import Image

import config
import data_shapes
import fax_tiff
import film_photo
import image_api
import materials_loader
import run_folder
from conftest import SETTINGS, make_request
from steps import step1_read_child_letter, step2_decide_parent_age, step7_attach_photo, step8_render_handwriting

SCENE = {"photo_scene": "자취방 창가에서 원서를 쓰다 말고 웃고 있다", "photo_caption": "원서 쓰다 말고. 은정이가 찍어 줌"}
STAMP = re.compile(r"^'97 (8 3[01]|9 [1-8])$")  # 답장 시점(1997년 9월 9일) 1~10일 전에 찍은 사진


@pytest.fixture
def photo_run(runs_dir, dated_family):
    """6단계까지 끝난 실행 폴더를 만드는 함수. 가족은 날짜가 있는 시험 가족 t09(최은숙 26살, 1997년 9월 9일)다.
    scene을 비우면 사진을 붙이지 않는 답장이다."""

    def make(*, scene=SCENE):
        request = make_request(family_id="t09", child_age=26, settings=SETTINGS)
        family = materials_loader.load_family("t09")
        run_dir = run_folder.create(request, family, letter_text="은숙아, 나는 2026년의 지훈이야. 요즘 회사 일이 힘들어.")
        for step in (step1_read_child_letter, step2_decide_parent_age):
            assert run_folder.run_step(step, run_dir).status == "done", step.NAME
        run_folder.write(run_dir, "reply.json", {"body": "지훈아, 반가워.", "cited": [], **scene})
        return run_dir

    return make


def fake_model(sent: list):
    """이미지 모델 대신: 받은 장면 글과 참고 사진을 sent에 적고, 정사각형 그림 한 장을 돌려준다."""

    def generate(prompt, *, reference=None, model=None):
        sent.append((prompt, reference))
        buffer = io.BytesIO()
        Image.new("RGB", (1024, 1024), (90, 120, 160)).save(buffer, format="PNG")
        return buffer.getvalue(), "image/png"

    return generate


def test_no_photo_when_the_reply_has_none(photo_run, monkeypatch):
    """사진 칸이 빈 답장(사진을 붙이지 않는 답장)이면 wanted false만 남기고 끝난다. 키가 있어도 이미지 모델을 부르지 않는다."""
    sent = []
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(image_api, "generate", fake_model(sent))
    run_dir = photo_run(scene={})
    result = run_folder.run_step(step7_attach_photo, run_dir)
    assert (result.status, result.stand_in) == ("done", False)
    assert run_folder.read(run_dir, "photo.json") == data_shapes.Photo()
    assert sent == [] and not (run_dir / step7_attach_photo.FILE).exists()


def test_stand_in_draws_a_photo_frame_without_a_key(photo_run):
    """이미지 모델 키가 없으면 대역이 사진 자리(계절 색, 장면 글, 날짜 도장)를 인화지 크기로 그린다. 돈이 들지 않는다."""
    run_dir = photo_run()
    result = run_folder.run_step(step7_attach_photo, run_dir)
    assert (result.status, result.stand_in) == ("done", True)
    photo = run_folder.read(run_dir, "photo.json")
    assert (photo.wanted, photo.file, photo.made_by, photo.caption) == (True, "photo.jpg", "대역 (사진 자리)", SCENE["photo_caption"])
    assert STAMP.match(photo.date_stamp), photo.date_stamp
    assert "taken in South Korea in September 1997" in photo.prompt and "26-year-old Korean woman" in photo.prompt
    with Image.open(run_dir / "photo.jpg") as picture:
        assert picture.size == film_photo.SIZE


def test_image_model_picture_becomes_a_film_print(photo_run, monkeypatch):
    """키가 있으면 장면 글을 이미지 모델에 보내고, 받은 그림을 인화지 비율(3:2)로 잘라 필름 느낌과 날짜 도장을 입힌다.
    장면 글에는 답장의 장면, 그 나이의 부모, 그해의 옷과 물건, 그 시절 사진 느낌이 들어간다. 날짜 도장과 테두리는 코드가 입히므로 그리지 말라고 하고, 글자는 막지 않는다."""
    sent = []
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "PHOTO_REFERENCE", False)
    monkeypatch.setattr(image_api, "generate", fake_model(sent))
    run_dir = photo_run()
    result = run_folder.run_step(step7_attach_photo, run_dir)
    assert (result.status, result.stand_in) == ("done", False)
    photo = run_folder.read(run_dir, "photo.json")
    assert (photo.wanted, photo.file, photo.made_by) == (True, "photo.jpg", config.IMAGE_MODEL)
    assert STAMP.match(photo.date_stamp), photo.date_stamp
    [(prompt, reference)] = sent
    assert reference is None and prompt == photo.prompt
    assert f"Scene (Korean): {SCENE['photo_scene']}" in prompt
    assert "ordinary for South Korea in 1997" in prompt and step7_attach_photo.ERA_LOOK["1990s"] in prompt
    assert "No date stamp and no photo border" in prompt
    assert "No text" not in prompt and "logo" not in prompt
    with Image.open(run_dir / "photo.jpg") as picture:
        assert picture.size == film_photo.SIZE  # 정사각형 그림이 와도 3:2로 자른다


def test_blocked_picture_does_not_stop_the_letter(photo_run, monkeypatch):
    """그림이 막히거나 접속이 안 되면 사진 없이 넘어가고 까닭만 남긴다. 8단계는 편지만 그린다 (팩스 한 장)."""

    def blocked(prompt, *, reference=None, model=None):
        raise image_api.ImageError("요청이 막혔다 (SAFETY). 장면 글을 바꿔 다시 시도한다")

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(image_api, "generate", blocked)
    run_dir = photo_run()
    assert run_folder.run_step(step7_attach_photo, run_dir).status == "done"
    photo = run_folder.read(run_dir, "photo.json")
    assert photo.wanted is False and photo.made_by.startswith("사진을 그리지 못해 붙이지 않았다: 요청이 막혔다 (SAFETY)")
    assert not (run_dir / "photo.jpg").exists()
    step8_render_handwriting.run(run_dir)
    with Image.open(run_dir / fax_tiff.FILENAME) as fax:
        assert fax.n_frames == 1


def test_reference_photo_is_the_nearest_age(dated_family):
    """가족 폴더의 그 시절 사진(looks_25.jpg처럼 나이를 붙인 이름) 가운데 그 나이에 가장 가까운 것을 고른다.
    같은 거리면 어린 쪽(그때까지 찍힌 사진)이고, jpg, jpeg, png만 받는다. 없는 가족이나 사진이 없으면 None."""
    assert step7_attach_photo.reference_photo("t09", 26) is None
    for name in ("looks.jpg", "looks_22.jpg", "looks_24.jpeg", "looks_26.gif", "looks_28.jpg", "looks_30.png"):
        (dated_family / name).write_bytes(name.encode())
    assert step7_attach_photo.reference_photo("t09", 26) == (b"looks_24.jpeg", "image/jpeg", "looks_24.jpeg")
    assert step7_attach_photo.reference_photo("t09", 29)[2] == "looks_28.jpg"
    assert step7_attach_photo.reference_photo("t09", 40)[1:] == ("image/png", "looks_30.png")
    assert step7_attach_photo.reference_photo("p99", 26) is None


def test_reference_photo_goes_out_only_when_turned_on(photo_run, dated_family, monkeypatch):
    """.env의 INKBACK_PHOTO_REFERENCE=on일 때만 그 시절 사진을 함께 보내 닮게 그린다 (진짜 가족 사진은 동의를 받은 뒤에만 켠다)."""
    sent = []
    (dated_family / "looks_25.jpg").write_bytes(b"jpeg bytes")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(image_api, "generate", fake_model(sent))
    monkeypatch.setattr(config, "PHOTO_REFERENCE", False)
    run_folder.run_step(step7_attach_photo, photo_run())
    monkeypatch.setattr(config, "PHOTO_REFERENCE", True)
    run_dir = photo_run()
    run_folder.run_step(step7_attach_photo, run_dir)
    assert [reference for _, reference in sent] == [None, (b"jpeg bytes", "image/jpeg")]
    assert "attached photo" not in sent[0][0] and "The attached photo shows this same person" in sent[1][0]
    assert run_folder.read(run_dir, "photo.json").made_by == f"{config.IMAGE_MODEL}, 참고 사진 looks_25.jpg"


@pytest.mark.parametrize(
    "as_of, seed, day",
    [(date(1997, 9, 9), 0, date(1997, 9, 8)), (date(1997, 9, 9), 19, date(1997, 8, 30)), (date(1997, 1, 3), 9, date(1997, 1, 1)), (None, 5, None)],
)
def test_photo_day_is_a_few_days_before(as_of, seed, day):
    """사진을 찍은 날은 답장 시점 1~10일 전이고, 그해 1월 1일보다 앞서지 않는다. 답장 시점이 없으면(그해 전체) 날짜가 없다."""
    assert step7_attach_photo.photo_day(SimpleNamespace(as_of=as_of), seed) == day
