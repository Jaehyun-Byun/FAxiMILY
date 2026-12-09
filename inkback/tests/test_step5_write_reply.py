# (2026-12-03) @Jaehyun-Byun 5단계 답장 생성이 지시문과 설정대로 Claude를 부르고, 거절이나 잘림을 알리며, 쓴 토큰을 남기는지 API 없이 확인하는 테스트입니다.

import pytest

import claude_api
import config
import run_folder
import data_shapes
from conftest import FAKE
from steps import step5_write_reply

DRAFT = data_shapes.Draft(body="민지야, 나도 요즘 원서를 여섯 번이나 떨어졌어.", ps="너는 요즘 밥은 잘 챙겨 먹고 다니니?", cited=["m_017"])


def ready_run(new_run, **changes):
    """4단계까지 끝난 실행 폴더 (지시문은 짧은 가짜)."""
    run_dir = new_run(**changes)
    run_folder.write(run_dir, "prompt.txt", "[페르소나]\n...")
    return run_dir


def test_generate_writes_draft(new_run, fake_claude):
    run_dir = ready_run(new_run)
    fake_claude.answer(DRAFT)

    step5_write_reply.run(run_dir)

    # 지시문의 [출력 형식]에 "- ps:" 줄이 없으면 P.S.를 비운다 (지시서 v4부터 P.S.를 쓰지 않는다)
    assert run_folder.read(run_dir, "draft.json") == DRAFT.model_copy(update={"ps": ""})
    request = fake_claude.requests[0]
    assert request["system"] == "[페르소나]\n..."
    assert request["messages"] == [{"role": "user", "content": step5_write_reply.ASK}]
    assert request["output_format"] is data_shapes.Draft
    assert "temperature" not in request  # 지금 모델은 temperature를 받지 않는다


def test_photo_and_ps_follow_the_prompt(new_run, fake_claude):
    """사진 칸(photo_scene, photo_caption)은 [출력 형식]에 photo_scene 줄이 있을 때(v5에서 4단계가 사진을 골랐을 때)만 남긴다.
    P.S.도 ps 줄이 있을 때만 남긴다. 줄이 없는데 Claude가 채웠으면 비운다."""
    run_dir = ready_run(new_run)
    with_photo = DRAFT.model_copy(update={"photo_scene": "학교 앞 분식집에서 웃고 있다", "photo_caption": "머리 자른 다음 날"})
    run_folder.write(run_dir, "prompt.txt", "[출력 형식]\n- body: 본문\n- ps: 추신\n- photo_scene: 장면\n- photo_caption: 뒷면")
    fake_claude.answer(with_photo)
    step5_write_reply.run(run_dir)
    assert run_folder.read(run_dir, "draft.json") == with_photo

    run_folder.write(run_dir, "prompt.txt", "[출력 형식]\n- body: 본문")
    fake_claude.answer(with_photo)
    step5_write_reply.run(run_dir)
    assert run_folder.read(run_dir, "draft.json") == with_photo.model_copy(update={"ps": "", "photo_scene": "", "photo_caption": ""})


def test_opus_gets_the_fallback(new_run, fake_claude, monkeypatch):
    """답장 모델(Opus)은 안전 분류기가 드물게 거절하면 서버가 대체 모델로 다시 돌린다. Haiku(6단계)는 받지 않는다."""
    monkeypatch.setattr(config, "GENERATE_MODEL", "claude-opus-5-5")
    run_dir = ready_run(new_run)
    fake_claude.answer(DRAFT)
    step5_write_reply.run(run_dir)
    request = fake_claude.requests[0]
    assert (request["model"], request["betas"], request["fallbacks"]) == ("claude-opus-5-5", [claude_api.FALLBACK_BETA], "default")


def test_effort_comes_from_request(new_run, fake_claude):
    run_dir = ready_run(new_run, settings=data_shapes.Settings(reply_prompt="reply_v1.txt", effort="low"))
    fake_claude.answer(DRAFT)
    step5_write_reply.run(run_dir)
    assert fake_claude.requests[0]["output_config"] == {"effort": "low"}


def test_refusal_is_reported(new_run, fake_claude):
    run_dir = ready_run(new_run)
    fake_claude.answer(stop_reason="refusal")
    with pytest.raises(RuntimeError, match="거절"):
        step5_write_reply.run(run_dir)
    assert not (run_dir / "draft.json").exists()


def test_cut_off_answer_is_reported(new_run, fake_claude):
    run_dir = ready_run(new_run)
    fake_claude.answer(stop_reason="max_tokens")
    with pytest.raises(RuntimeError, match="잘렸다"):
        step5_write_reply.run(run_dir)


def test_needs_api_key(new_run, monkeypatch):
    run_dir = ready_run(new_run)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="API 키"):
        step5_write_reply.run(run_dir)


def test_fake_mode_needs_no_key(new_run):
    """가짜 모드면 API 키 없이 단계의 예시 답을 쓰고, run.json에 가짜로 남긴다. 지시문이 묻지 않은 P.S.와 사진 칸은 비운다."""
    run_dir = ready_run(new_run, settings=FAKE)
    assert run_folder.run_step(step5_write_reply, run_dir).status == "done"
    blank = {"ps": "", "photo_scene": "", "photo_caption": ""}
    assert run_folder.read(run_dir, "draft.json") == data_shapes.Draft(**{**step5_write_reply.EXAMPLE, **blank})
    assert run_folder.read(run_dir, "run.json").steps["5"].calls[0].model == claude_api.FAKE_MODEL


def test_tokens_go_to_run_json(new_run, fake_claude):
    """답한 모델과 토큰 수가 run.json에 남는다. 거절돼도 쓴 토큰은 남는다."""
    run_dir = ready_run(new_run)
    fake_claude.answer(DRAFT, tokens=(1200, 340))
    assert run_folder.run_step(step5_write_reply, run_dir).status == "done"
    call = run_folder.read(run_dir, "run.json").steps["5"].calls[0]
    assert (call.model, call.input_tokens, call.output_tokens) == ("claude-opus-5-5", 1200, 340)

    fake_claude.answer(stop_reason="refusal", tokens=(1200, 5))
    assert run_folder.run_step(step5_write_reply, run_dir).status == "error"
    assert run_folder.read(run_dir, "run.json").steps["5"].calls[0].output_tokens == 5
