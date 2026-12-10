# (2026-12-04) @Jaehyun-Byun studio의 두 탭(편지 쓰기, 단계 보기)이 열리고, 편지로 답장을 받고, 단계를 끝까지 돌릴 수 있는지 브라우저 없이 확인하는 테스트입니다.

import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import materials_loader
import run_folder

STUDIO = str(Path(__file__).resolve().parents[1] / "studio_app.py")
STEP_VIEW = "studio_tabs/tab2_step_by_step.py"


def open_studio(page: str = "") -> AppTest:
    """studio를 연다. page를 주면 그 탭으로 옮긴다 (기본은 편지 쓰기)."""
    app = AppTest.from_file(STUDIO, default_timeout=30)
    app.run()
    if page:
        app.switch_page(page).run()
    assert not app.exception, app.exception
    return app


def click(app: AppTest, label: str = "", key: str = "") -> None:
    button = app.button(key=key) if key else next(b for b in app.button if b.label == label)
    button.click().run()
    assert not app.exception, app.exception


def test_write_letter_gets_a_reply(runs_dir, threads_dir):
    """편지 쓰기 탭: 키가 없으면 가짜 모드가 켜져 있고, 답장 받기를 누르면 편지 모양 답장(서명까지)과 점검이 나온다.
    '앞의 편지 이어 쓰기'가 켜져 있으면 가짜 모드의 편지는 "<가족>_가짜" 묶음에 쌓인다 (진짜 묶음과 섞이지 않게)."""
    app = open_studio()
    assert app.title[0].value == "편지 쓰기"
    assert app.toggle[0].value is True  # 가짜 모드
    assert app.toggle[1].value is True  # 앞의 편지 이어 쓰기
    app.text_area[0].input("엄마, 나 이사했어.").run()
    click(app, "답장 받기")

    run_dir = run_folder.list_runs()[0]
    request = run_folder.read(run_dir, "request.json")
    assert (request.source, request.settings.fake, request.thread) == ("studio", True, f"{request.family_id}_가짜")
    assert any(re.search(r"\d{4}년( \d{1,2}월)? \S+가", block.value) for block in app.markdown)
    assert any(block.value.startswith("점검") for block in app.markdown)
    assert (threads_dir / request.thread / "thread.json").is_file()
    assert any("1번째 편지로 쌓았다" in caption.value for caption in app.caption)

    click(app, "단계 보기에서 열기")
    assert app.title[0].value == f"실행 {run_dir.name}"


def step_badges(app: AppTest) -> list[str]:
    """진행 상황의 단계 줄 ("1. 편지 읽기  :green-background[완료]")."""
    return [block.value for block in app.markdown if re.match(r"\d\. ", block.value)]


@pytest.mark.parametrize("photo, stand_ins", [("never", [3]), ("always", [3, 7])])
def test_step_view_runs_to_the_end(runs_dir, photo, stand_ins):
    """단계 보기 탭: 맨 위 시험 편지로 실행을 만들고 끝까지 돌리면 빈자리는 대역이 채운다 (지시서 v5, 가짜 모드).
    사진을 늘 붙이면 7단계는 대역(사진 자리)이 사진을 그린다."""
    first = materials_loader.load_letter(materials_loader.list_letters()[0])
    app = open_studio(STEP_VIEW)
    next(box for box in app.selectbox if box.label == "답장 지시서").set_value("reply_v5.txt").run()
    next(box for box in app.selectbox if box.label == "그 시절 사진 붙이기").set_value(photo).run()
    click(app, "새 실행 만들기")
    run_dir = run_folder.list_runs()[0]
    request = run_folder.read(run_dir, "request.json")
    assert (request.letter_id, request.settings.photo, request.thread) == (first.letter_id, photo, "")
    assert app.title[0].value == f"실행 {run_dir.name}"

    click(app, "이어서 끝까지 실행")
    badges = step_badges(app)
    assert len(badges) == 9
    assert [n for n, badge in enumerate(badges, 1) if badge.endswith("[대역]")] == stand_ins
    assert (run_dir / "reply.md").exists() and (run_dir / "reply.jpg").exists()
    assert (run_dir / "photo.jpg").exists() == (photo == "always")


def test_typed_letter(runs_dir):
    app = open_studio(STEP_VIEW)
    app.radio[0].set_value("직접 쓰기").run()
    next(area for area in app.text_area if area.label == "편지 내용").input("엄마, 나 이사했어.").run()
    click(app, "새 실행 만들기")
    assert run_folder.read(run_folder.list_runs()[0], "letter_in.txt") == "엄마, 나 이사했어.\n"


def test_photo_needs_a_file(runs_dir):
    app = open_studio(STEP_VIEW)
    app.radio[0].set_value("사진 올리기").run()
    click(app, "새 실행 만들기")
    assert any("편지 사진을 먼저 올린다" in error.value for error in app.error)
    assert run_folder.list_runs() == []
