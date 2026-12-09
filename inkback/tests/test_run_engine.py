# (2026-12-04) @Jaehyun-Byun 엔진의 문(run_engine.py)이 단계를 차례로 돌리고, 빈자리는 대역으로 채우고, 멈출 곳에서 멈추고, 채워 둔 결과를 지키는지 확인하는 테스트입니다.

import run_engine
import run_folder
import data_shapes
from conftest import FAKE
from steps import step5_write_reply, step3_search_memories

DRAFT = data_shapes.Draft(body="민지야, 괜찮아.", ps="밥은 먹었니?", cited=[])


def statuses(results):
    return [(step.STEP, result.status) for step, result in results]


def test_fake_run_reaches_the_end(new_run):
    """가짜 모드면 API 키 없이 9단계까지 간다. 기억 DB가 없으면 3단계는 대역이 채운다.

    6단계 근거 검증은 가짜 모드에서 "문제 없음"으로 답한 것으로 치므로 초안이 그대로 답장이 된다.
    지시서 v1은 사진을 고르지 않으므로 7단계는 사진 없이(대역 없이) 끝나고, 묶음이 없는 편지라 9단계는 쌓지 않는다.
    """
    run_dir = new_run(settings=FAKE)
    assert statuses(run_engine.run(run_dir)) == [(n, "done") for n in range(1, 10)]
    log = run_folder.read(run_dir, "run.json")
    assert [key for key, entry in log.steps.items() if entry.stand_in] == ["3"]
    assert run_folder.read(run_dir, "reply.json").body == step5_write_reply.EXAMPLE["body"]
    assert run_folder.read(run_dir, "photo.json").wanted is False
    assert run_folder.read(run_dir, "talk.json").thread == ""
    assert (run_dir / "reply.md").exists() and (run_dir / "reply.jpg").exists() and not (run_dir / "letter.png").exists()
    assert run_engine.run(run_dir) == []  # 다 있으니 다시 돌릴 것이 없다


def test_real_run_stops_without_key(new_run):
    assert statuses(run_engine.run(new_run())) == [(1, "done"), (2, "done"), (3, "done"), (4, "done"), (5, "error")]


def test_until_stops_before_the_api(new_run):
    assert statuses(run_engine.run(new_run(), until=4)) == [(1, "done"), (2, "done"), (3, "done"), (4, "done")]


def test_filled_steps_are_kept(new_run, fake_claude):
    """'예시로 채우기'로 채운 3단계는 그대로 두고 다음 단계로 간다."""
    run_dir = new_run()
    run_folder.write(run_dir, "memories.json", step3_search_memories.EXAMPLE)
    fake_claude.answer(DRAFT)
    assert statuses(run_engine.run(run_dir, until=5)) == [(1, "done"), (2, "done"), (4, "done"), (5, "done")]


def test_redo_makes_again(new_run):
    run_dir = new_run()
    run_engine.run(run_dir, until=2)
    assert statuses(run_engine.run(run_dir, until=2)) == []  # 이미 다 있어서 돌릴 것이 없다
    assert statuses(run_engine.run(run_dir, until=2, redo=2)) == [(2, "done")]


def test_command_line(new_run, capsys):
    run_dir = new_run()
    assert run_engine.main([str(run_dir), "--until", "4"]) == 0
    assert run_engine.main([str(run_dir)]) == 1  # 키가 없어 5단계에서 멈춘다
    out = capsys.readouterr().out
    assert "[2/9] Persona 판정: persona.json 생성" in out
    assert "[3/9] 기억 검색: memories.json 생성 (대역: " in out
    assert "API 키가 없다" in out
    assert "여기서 멈췄다." in out
