# (2026-12-04) @Jaehyun-Byun 1단계 자녀 편지 읽기: 글 편지는 그대로 옮기고, 사진 편지는 바로 세우고 줄여서 Claude에게 읽히는지 확인하는 테스트입니다.

import base64
import io

from PIL import Image

import claude_api
import materials_loader
import run_folder
from conftest import FAKE, make_family, make_request
from steps import step1_read_child_letter as step1

READING = step1.Reading(text="엄마, 나 이사했어.", unclear=["1번째 줄 '이사': '이시'일 수도 있다"])


def photo_bytes(size=(800, 600), *, fmt="JPEG", mode="RGB", color="white", **save) -> bytes:
    """시험용 사진 파일의 내용 (한 가지 색 종이)."""
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, format=fmt, **save)
    return buffer.getvalue()


def photo_run(name: str, data: bytes, settings=None):
    request = make_request(settings=settings) if settings else make_request()
    return run_folder.create(request, make_family(), fax=(name, data))


def sent_images(request) -> list[Image.Image]:
    """가짜 Claude가 받은 요청에서 사진만 꺼낸다."""
    blocks = request["messages"][0]["content"]
    return [Image.open(io.BytesIO(base64.b64decode(b["source"]["data"]))) for b in blocks if b["type"] == "image"]


def test_typed_letter_is_copied(new_run):
    run_dir = new_run(letter_text="  엄마, 안녕.\n잘 지내?  ")
    step1.run(run_dir)
    letter = run_folder.read(run_dir, "letter.json")
    assert (letter.text, letter.method) == ("엄마, 안녕.\n잘 지내?", "typed")


def test_photo_letter_is_read_by_claude(runs_dir, fake_claude):
    """사진 편지: 사진과 읽기 규칙을 보내고, 받은 글과 읽기 어려운 곳을 letter.json에 method "ocr"로 남긴다."""
    fake_claude.answer(READING)
    step1.run(run_dir := photo_run("편지.jpg", photo_bytes()))
    letter = run_folder.read(run_dir, "letter.json")
    assert (letter.text, letter.method, letter.unclear) == (READING.text, "ocr", READING.unclear)
    request = fake_claude.requests[0]
    assert request["system"] == materials_loader.prompt_text(step1.READ_RULES_FILE)  # prompting/letter_reading_prompting.txt
    assert request["system"].startswith("너는 손으로 쓴 한국어 편지를")
    assert request["output_format"] is step1.Reading
    assert [block["type"] for block in request["messages"][0]["content"]] == ["image", "text"]


def test_phone_photo_is_turned_upright_and_shrunk(runs_dir, fake_claude):
    """휴대폰 사진: 회전 정보대로 세로로 세우고, Claude가 보는 최대 크기 안으로 줄인다."""
    exif = Image.Exif()
    exif[0x0112] = 6  # 오른쪽으로 90도 돌려서 봐야 하는 사진
    fake_claude.answer(READING)
    step1.run(photo_run("편지.jpg", photo_bytes((4000, 3000), exif=exif)))
    (image,) = sent_images(fake_claude.requests[0])
    assert image.height > image.width
    assert max(image.size) <= step1.MAX_EDGE and image.width * image.height <= step1.MAX_PIXELS


def test_see_through_png_becomes_white_paper(runs_dir, fake_claude):
    fake_claude.answer(READING)
    step1.run(photo_run("편지.png", photo_bytes(fmt="PNG", mode="RGBA", color=(0, 0, 0, 0))))
    (image,) = sent_images(fake_claude.requests[0])
    assert image.convert("L").getpixel((10, 10)) > 240


def test_fax_pages_go_in_order(runs_dir, fake_claude):
    """여러 장짜리 TIFF 팩스는 장마다 사진 하나로, PDF 팩스는 문서 그대로 보낸다."""
    pages = [Image.new("1", (1728, 2200), 1), Image.new("1", (1728, 1100), 1)]
    buffer = io.BytesIO()
    pages[0].save(buffer, format="TIFF", save_all=True, append_images=pages[1:])
    fake_claude.answer(READING)
    fake_claude.answer(READING)
    step1.run(photo_run("팩스.tif", buffer.getvalue()))
    first, second = sent_images(fake_claude.requests[0])
    assert first.height > second.height
    step1.run(photo_run("팩스.pdf", b"%PDF-1.4 fake"))
    block = fake_claude.requests[1]["messages"][0]["content"][0]
    assert (block["type"], block["source"]["media_type"]) == ("document", "application/pdf")


def test_fake_mode_reads_without_claude(runs_dir):
    """가짜 모드: 키 없이도 사진 편지가 예시 글로 읽힌다 (사진은 실제로 열어 본다)."""
    result = run_folder.run_step(step1, run_dir := photo_run("편지.png", photo_bytes(fmt="PNG"), settings=FAKE))
    assert result.status == "done"
    assert run_folder.read(run_dir, "letter.json").text == step1.EXAMPLE["text"]
    assert result.calls[0]["model"] == claude_api.FAKE_MODEL


def test_unreadable_photos_say_why(runs_dir, fake_claude):
    fake_claude.answer(step1.Reading(text="  ", unclear=[]))
    blank = run_folder.run_step(step1, photo_run("편지.jpg", photo_bytes()))
    assert blank.status == "error" and "편지 글을 찾지 못했다" in blank.message
    broken = run_folder.run_step(step1, photo_run("깨진.jpg", b"not a photo"))
    assert broken.status == "error" and "사진으로 열지 못했다" in broken.message


def test_asymmetric_fax_dpi_is_normalized_to_true_aspect(runs_dir, fake_claude):
    """표준 팩스(204x98 dpi)처럼 세로가 절반 납작한 TIFF는 정배율 세로로 펴서 보낸다."""
    page = Image.new("1", (1728, 1100), 1)
    buffer = io.BytesIO()
    page.save(buffer, format="TIFF", dpi=(204, 98))
    fake_claude.answer(READING)
    step1.run(photo_run("표준팩스.tif", buffer.getvalue()))
    (image,) = sent_images(fake_claude.requests[0])
    assert image.height > image.width


def test_upside_down_fax_retries_rotated_180(runs_dir, fake_claude):
    """잉크가 있는 사진/팩스에서 1차 OCR이 비면 180도 회전해 한 번 더 읽는다."""
    img = Image.new("L", (400, 600), 255)
    img.putpixel((20, 20), 0)  # 위쪽 모서리에 잉크 표시
    buffer = io.BytesIO()
    img.save(buffer, format="TIFF", dpi=(200, 200))
    fake_claude.answer(step1.Reading(text="", unclear=[]))
    fake_claude.answer(READING)

    run_dir = photo_run("거꾸로.tif", buffer.getvalue())
    step1.run(run_dir)
    assert run_folder.read(run_dir, "letter.json").text == READING.text
    assert len(fake_claude.requests) == 2
    first_img = sent_images(fake_claude.requests[0])[0]
    second_img = sent_images(fake_claude.requests[1])[0]
    assert first_img.getpixel((20, 20)) < 100
    assert second_img.getpixel((379, 579)) < 100
