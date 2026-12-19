# (2026-12-05) @Jaehyun-Byun 6단계 근거 검증이 초안의 문제 문장만 고치고, 고치지 못한 것은 경고로 남기며, 검증 모델을 바르게 부르는지 API 없이 확인하는 테스트입니다.

import claude_api
import config
import data_shapes
import materials_loader
import run_folder
from conftest import CARD, FAKE
from steps import step2_decide_parent_age, step6_check_facts

FIRST = "민지야, 나도 요즘 원서를 여섯 번이나 떨어졌어."
MADE_UP = "은행 앞 분식집에서 혼자 울었던 것 같아."
HINDSIGHT = "지나고 보니 다 괜찮아지더라."
DRAFT = data_shapes.Draft(
    body=f"{FIRST} {MADE_UP}\n\n{HINDSIGHT} 그래도 밥은 챙겨 먹어.",
    ps="너는 요즘 밥은 잘 먹니?",
    cited=["m_017"],
)
PROMPT = "[페르소나]\n너는 1995년, 25살의 김영희이다."


def ready_run(new_run, draft=DRAFT, **changes):
    """5단계까지 끝난 실행 폴더: 시험 가족(김영희, 1995년, 스냅샷 없음), 넘긴 카드는 m_017 한 장."""
    run_dir = new_run(**changes)
    step2_decide_parent_age.run(run_dir)
    run_folder.write(run_dir, "memories.json", {"top_k": [CARD]})
    run_folder.write(run_dir, "prompt.txt", PROMPT)
    run_folder.write(run_dir, "draft.json", draft)
    return run_dir


def verdict(*problems, cited=("m_017",)) -> data_shapes.Verdict:
    keys = ("kind", "quote", "why", "fix")
    return data_shapes.Verdict(problems=[data_shapes.Problem(**dict(zip(keys, problem))) for problem in problems], cited=list(cited))


def check(new_run, fake_claude, answer, draft=DRAFT) -> data_shapes.Reply:
    run_dir = ready_run(new_run, draft=draft)
    fake_claude.answer(answer)
    step6_check_facts.run(run_dir)
    return run_folder.read(run_dir, "reply.json")


def test_fixes_only_the_quoted_sentences(new_run, fake_claude):
    """짚은 문장만 지우거나 바꾸고, 나머지 글자는 초안 그대로다. 무엇을 왜 고쳤는지 남는다."""
    reply = check(
        new_run,
        fake_claude,
        verdict(("근거 없음", MADE_UP, "카드에 없는 장소", ""), ("앞날", HINDSIGHT, "나중에서 돌아보는 말", "엄마도 지금 버티는 중이야.")),
    )
    assert reply.body == f"{FIRST}\n\n엄마도 지금 버티는 중이야. 그래도 밥은 챙겨 먹어."
    assert reply.ps == DRAFT.ps
    assert reply.removed == [MADE_UP]
    assert reply.fixes == [
        data_shapes.Fix(before=MADE_UP, after="", why="근거 없음: 카드에 없는 장소"),
        data_shapes.Fix(before=HINDSIGHT, after="엄마도 지금 버티는 중이야.", why="앞날: 나중에서 돌아보는 말"),
    ]
    assert (reply.cited, reply.warnings) == (["m_017"], [])


def test_no_problems_keeps_the_draft(new_run, fake_claude):
    reply = check(new_run, fake_claude, verdict())
    assert (reply.body, reply.ps, reply.cited) == (DRAFT.body, DRAFT.ps, DRAFT.cited)
    assert (reply.fixes, reply.removed, reply.warnings) == ([], [], [])


def test_unfound_quote_is_a_warning(new_run, fake_claude):
    """검증이 글자를 바꿔 옮긴 문장은 초안에서 찾을 수 없다. 고치지 않고 사람이 보도록 경고로 남긴다."""
    reply = check(new_run, fake_claude, verdict(("근거 없음", "분식집에서 울었어.", "카드에 없는 장소", "")))
    assert reply.body == DRAFT.body and reply.fixes == []
    assert reply.warnings == ["초안에서 찾지 못해 고치지 못했다: 분식집에서 울었어. (근거 없음: 카드에 없는 장소)"]


def test_same_quote_twice_and_no_change_are_skipped(new_run, fake_claude):
    reply = check(
        new_run,
        fake_claude,
        verdict(("근거 없음", MADE_UP, "카드에 없음", ""), ("근거 없음", MADE_UP, "카드에 없음", ""), ("앞날", HINDSIGHT, "", HINDSIGHT)),
    )
    assert [fix.before for fix in reply.fixes] == [MADE_UP]
    assert reply.warnings == []


def test_ps_is_rewritten_never_deleted(new_run, fake_claude):
    """P.S. 질문은 지우지 않는다. 지우라고 하면 남기고 경고, 바꾸라고 하면 바꾼다."""
    draft = DRAFT.model_copy(update={"ps": "너는 카톡 자주 하니?"})
    kept = check(new_run, fake_claude, verdict(("시대에 없던 말", "너는 카톡 자주 하니?", "1995년에 없다", "")), draft=draft)
    assert kept.ps == "너는 카톡 자주 하니?"
    assert kept.warnings == [
        "P.S.는 지우지 않고 남겼다: 너는 카톡 자주 하니? (시대에 없던 말: 1995년에 없다)",
        '고친 뒤에도 남음: 시대에 없던 말 "카톡": 1995년에는 아직 없다 (그때 쓰던 것: 삐삐, 전화)',
    ]

    fixed = check(new_run, fake_claude, verdict(("시대에 없던 말", "카톡 자주 하니?", "1995년에 없다", "삐삐 자주 치니?")), draft=draft)
    assert (fixed.ps, fixed.warnings) == ("너는 삐삐 자주 치니?", [])


def test_address_survives(new_run, fake_claude):
    """첫 문장을 통째로 지워도 호칭("민지야")은 되살린다."""
    reply = check(new_run, fake_claude, verdict(("근거 없음", FIRST, "카드와 다른 숫자", "")))
    assert reply.body.startswith(f"민지야, {MADE_UP}")


def test_cited_is_recounted_and_limited_to_given_cards(new_run, fake_claude):
    """고친 문장이 있으면 검증이 다시 센 카드를 쓴다. 3단계가 넘기지 않은 카드는 빼고 경고한다."""
    reply = check(new_run, fake_claude, verdict(("근거 없음", MADE_UP, "", ""), cited=["m_017", "m_099", "m_017"]))
    assert reply.cited == ["m_017"]
    assert reply.fixes[0].why == "근거 없음"
    assert reply.warnings == ["넘기지 않은 카드 m_099를 cited에서 뺐다"]


def test_code_finds_problems_first(new_run, fake_claude):
    """그때 없던 말은 코드가 먼저 찾아 "이미 찾은 문제"로 보낸다. 검증 모델, 노력 정도, 답의 모양도 정해진 대로."""
    draft = DRAFT.model_copy(update={"body": DRAFT.body + " 요즘은 단톡방에서 다 정하더라."})
    reply = check(new_run, fake_claude, verdict(("시대에 없던 말", "요즘은 단톡방에서 다 정하더라.", "1995년에 없다", "")), draft=draft)
    assert reply.body == DRAFT.body and reply.warnings == []

    request = fake_claude.requests[0]
    assert request["model"] == config.VERIFY_MODEL
    assert request["system"] == materials_loader.prompt_text(step6_check_facts.RULES_FILE)  # prompting/fact_check_prompting.txt
    assert request["system"].startswith("너는 답장 검증자다.")
    assert request["output_format"] is data_shapes.Verdict
    assert request["output_config"] == {"effort": config.VERIFY_EFFORT}
    user = request["messages"][0]["content"]
    assert user.startswith("[답장 시점]\n1995년 (기억 모드)")
    assert PROMPT in user and DRAFT.ps in user
    assert user.endswith('[이미 찾은 문제] 코드가 찾았다. 반드시 고친다\n- 시대에 없던 말 "단톡방": 1995년에는 아직 없다 (그때 쓰던 것: 삐삐, 전화)')


def test_haiku_gets_no_fallback(new_run, fake_claude, monkeypatch):
    """Haiku는 서버 대체 모델을 받지 않으므로 fallbacks와 그 베타를 붙이지 않는다 (붙이면 API가 막는다)."""
    monkeypatch.setattr(config, "VERIFY_MODEL", "claude-haiku-5-5")
    check(new_run, fake_claude, verdict())
    request = fake_claude.requests[0]
    assert request["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in request and "betas" not in request


def test_fake_mode_passes_the_draft_with_warnings(new_run):
    """가짜 모드는 "문제 없음"으로 친다. 코드가 찾은 문제는 고치지 못한 채 경고로 남는다."""
    draft = DRAFT.model_copy(update={"ps": "너는 카톡 자주 하니?"})
    run_dir = ready_run(new_run, draft=draft, settings=FAKE)
    assert run_folder.run_step(step6_check_facts, run_dir).status == "done"
    reply = run_folder.read(run_dir, "reply.json")
    assert (reply.body, reply.ps, reply.fixes) == (draft.body, draft.ps, [])
    assert reply.warnings == ['고친 뒤에도 남음: 시대에 없던 말 "카톡": 1995년에는 아직 없다 (그때 쓰던 것: 삐삐, 전화)']
    assert run_folder.read(run_dir, "run.json").steps["6"].calls[0].model == claude_api.FAKE_MODEL


def test_lost_korean_opening_comes_back_on_its_own_line():
    """(2026-12-10) 첫 문장을 지우다 "서윤에게" 줄까지 지웠으면 그 한 줄을 따로 되살린다 (쉼표 없이)."""
    draft = data_shapes.Draft(body="서윤에게\n지어낸 문장. 남는 문장.", cited=[])
    verdict = data_shapes.Verdict.model_validate({"problems": [{"kind": "근거 없음", "quote": "서윤에게\n지어낸 문장. ", "why": "카드에 없다", "fix": ""}], "cited": []})
    reply = step6_check_facts.apply(draft, verdict, given=[], address="서윤에게")
    assert reply.body.startswith("서윤에게\n") and not reply.body.startswith("서윤에게,")
