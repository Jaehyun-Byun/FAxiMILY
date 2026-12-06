# (2026-12-04) @Jaehyun-Byun 실행 폴더 약속(만들기, 모양 검사, 단계 기록)이 지켜지는지 확인하는 테스트입니다.

from types import SimpleNamespace

import pytest

import run_folder
import data_shapes
from conftest import make_family, make_request
from steps import step4_build_prompt, step2_decide_parent_age, step1_read_child_letter, step3_search_memories


def test_request_defaults_to_p01_at_age_25() -> None:
    request = data_shapes.Request()

    assert request.family_id == "p01"
    assert request.child_age == 25


def test_create_puts_caller_files(new_run):
    run_dir = new_run()
    for name in ("request.json", "family.json", "letter_in.txt", "run.json"):
        assert (run_dir / name).exists(), name
    assert run_dir.name.endswith("_t01_v1")  # 이름만 보고 가족과 지시서 버전을 안다


def test_create_with_photo(runs_dir):
    run_dir = run_folder.create(make_request(), make_family(), fax=("편지.JPG", b"fake"))
    assert run_folder.find(run_dir, "letter_in.txt|fax_in.*").name == "fax_in.jpg"


def test_create_needs_exactly_one_letter(runs_dir):
    request, family = make_request(), make_family()
    with pytest.raises(ValueError, match="하나만"):
        run_folder.create(request, family)
    with pytest.raises(ValueError, match="하나만"):
        run_folder.create(request, family, letter_text="엄마", fax=("편지.jpg", b"fake"))
    with pytest.raises(ValueError, match="비어"):
        run_folder.create(request, family, letter_text="  \n")
    with pytest.raises(ValueError, match="파일만"):
        run_folder.create(request, family, fax=("편지.gif", b"fake"))


def test_create_checks_family(runs_dir):
    with pytest.raises(ValueError, match="가족"):
        run_folder.create(make_request(family_id="p99"), make_family(), letter_text="엄마")


def test_read_explains_wrong_shape(new_run):
    run_dir = new_run()
    (run_dir / "persona.json").write_text('{"family_id": "t01", "year": "천구백구십"}', encoding="utf-8")
    with pytest.raises(ValueError) as error:
        run_folder.read(run_dir, "persona.json")
    message = str(error.value)
    assert "persona.json의 모양이 틀렸다" in message
    assert "- year: 정수여야 한다" in message
    assert "- mode: 칸이 없다" in message


def test_write_rejects_unknown_field(new_run):
    run_dir = new_run()
    with pytest.raises(ValueError, match="txet: 모르는 칸"):
        run_folder.write(run_dir, "letter.json", {"text": "엄마", "txet": "오타"})
    assert not (run_dir / "letter.json").exists()


def test_write_explains_broken_json(new_run):
    with pytest.raises(ValueError, match="JSON 형식이 틀렸다"):
        run_folder.write(new_run(), "letter.json", '{"text": "엄마",}')


def test_read_missing_file_says_what_to_do(new_run):
    with pytest.raises(FileNotFoundError, match="앞 단계를 먼저 실행한다"):
        run_folder.read(new_run(), "persona.json")


def test_run_step_records_in_run_json(new_run):
    run_dir = new_run()
    assert run_folder.run_step(step1_read_child_letter, run_dir).status == "done"
    assert run_folder.run_step(step2_decide_parent_age, run_dir).status == "done"
    log = run_folder.read(run_dir, "run.json")
    assert [log.steps[key].status for key in ("1", "2")] == ["done", "done"]
    assert log.steps["2"].name == step2_decide_parent_age.NAME


def test_missing_input_is_reported(new_run):
    result = run_folder.run_step(step4_build_prompt, new_run())
    assert result.status == "missing_input"
    assert "letter.json" in result.message
    assert "앞 단계를 먼저 실행한다" in result.message


def test_not_built_step_is_reported(new_run):
    """대역이 없는 빈자리는 미구현으로 멈추고, 까닭이 run.json에 남는다."""

    def run(run_dir):
        raise NotImplementedError("개발 9단계에서 만든다")

    empty_seat = SimpleNamespace(STEP=9, NAME="빈자리", INPUTS=(), run=run)
    run_dir = new_run()
    result = run_folder.run_step(empty_seat, run_dir)
    assert result.status == "not_built"
    assert "개발 9단계" in result.message
    assert run_folder.read(run_dir, "run.json").steps["9"].status == "not_built"


def test_stand_in_takes_the_empty_seat(new_run):
    """아직 없는 단계는 그 파일의 대역이 대신 돌고, run.json에 대역이었다고 남는다."""
    run_dir = new_run()
    run_folder.run_step(step1_read_child_letter, run_dir)
    run_folder.run_step(step2_decide_parent_age, run_dir)
    result = run_folder.run_step(step3_search_memories, run_dir)
    assert (result.status, result.stand_in) == ("done", True)
    assert "대역:" in result.message
    entry = run_folder.read(run_dir, "run.json").steps["3"]
    assert (entry.stand_in, entry.output) == (True, "memories.json")
    assert run_folder.read(run_dir, "run.json").steps["2"].stand_in is False


def test_summary_is_one_line(new_run):
    run_dir = new_run()
    for step in (step1_read_child_letter, step2_decide_parent_age, step3_search_memories):
        run_folder.run_step(step, run_dir)
    assert run_folder.summary(run_dir).endswith("지시서 v1, 깊이 high, 대역 3")


def test_error_keeps_last_line_in_run_json(new_run):
    run_dir = new_run()
    (run_dir / "letter_in.txt").write_text("   ", encoding="utf-8")
    assert run_folder.run_step(step1_read_child_letter, run_dir).status == "error"
    assert run_folder.read(run_dir, "run.json").steps["1"].message == "ValueError: letter_in.txt가 비어 있다"
