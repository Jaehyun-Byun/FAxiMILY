# (2026-12-04) @Jaehyun-Byun 답장 자동 점검이 분량, 호칭, P.S. 질문, 금지어, 그 시절 말, 아는 사람, 기억 카드를 바르게 잡는지 확인하는 테스트입니다.

import materials_loader
import reply_checks
import run_folder
from conftest import CARD, make_request
from steps import step2_decide_parent_age

GOOD = {"body": "민지야, " + "가" * 440, "ps": "너는 요즘 잠은 좀 자니?", "cited": ["m_017", "m_021"]}
MEMORIES = {"top_k": [CARD, {"id": "m_021", "age": 25, "event": "면접 날 비"}]}


def check(new_run, reply, avoid=(), prompt=None):
    """시험 가족(1970년생 김영희, 25살 자녀 → 1995년)의 실행 폴더에 답장을 넣고 점검한다. prompt를 주면 prompt.txt로 둔다."""
    run_dir = new_run()
    if prompt is not None:
        run_folder.write(run_dir, "prompt.txt", prompt)
    request = run_folder.read(run_dir, "request.json")
    run_folder.write(run_dir, "request.json", request.model_copy(update={"avoid": list(avoid)}))
    step2_decide_parent_age.run(run_dir)
    run_folder.write(run_dir, "memories.json", MEMORIES)
    run_folder.write(run_dir, "reply.json", reply)
    return reply_checks.check(run_dir)


def test_good_reply_passes(new_run):
    results = check(new_run, GOOD, avoid=["휴대폰"])
    assert all(result.ok for result in results), results
    assert reply_checks.line(results) == "○ 445자  ○ 호칭 시작  ○ P.S. 질문  ○ 금지어 없음  ○ 그 시절 말  ○ 카드 2장"


def test_each_rule_catches(new_run):
    reply = {
        "body": "엄마는 카톡이 뭔지 몰라. 카톡?",
        "ps": "밥은 먹었어.",
        "cited": ["m_017", "m_099"],
    }
    line = reply_checks.line(check(new_run, reply, avoid=["카톡", "휴대폰"]))
    assert line == (
        '× 18자 (400~600)  × "민지야"로 시작하지 않음  × P.S.가 질문이 아님  × 금지어 "카톡" 2번  '
        '× 그때 없던 말 "카톡"  × 넘기지 않은 카드 m_099'
    )


def test_card_count_follows_the_rule(new_run):
    """지시서 규칙: 기억은 2~3개. 카드를 하나도 꺼내지 않거나 너무 많이 꺼내면 걸린다."""
    assert check(new_run, {**GOOD, "cited": []})[-1].label == "카드 0장 (2~3)"
    assert check(new_run, {**GOOD, "cited": ["m_017"]})[-1].ok is False


def test_late_words_need_no_avoid_list(new_run):
    """주문서에 금지어가 없어도, 답장 시점(1995년)에 아직 없던 말은 시대 자료로 잡는다. 같은 말의 여러 이름은 한 묶음."""
    reply = {**GOOD, "body": GOOD["body"] + " 스마트폰으로 카톡이랑 단톡방 다 봤어.", "ps": "인터넷은 해 봤니?"}
    late = [result.label for result in check(new_run, reply) if result.label.startswith("그때 없던 말")]
    assert late == ['그때 없던 말 "스마트폰", "카톡", "단톡방"']  # 인터넷은 1994년부터 있었다


def test_people_not_met_yet(runs_dir):
    """김미정 23살(1997년 12월)은 이듬해 봄에 만날 태호 씨를 모른다. 24살이 되면 안다. 편지를 받는 서윤은 걸리지 않는다."""
    family = materials_loader.load_family("p01")
    for age, ok in ((23, False), (24, True)):
        run_dir = run_folder.create(make_request(family_id="p01", child_age=age), family, letter_text="엄마, 잘 지내?")
        step2_decide_parent_age.run(run_dir)
        run_folder.write(run_dir, "memories.json", {"top_k": []})
        run_folder.write(run_dir, "reply.json", {"body": "서윤아, 태호 씨랑 영화 봤어.", "ps": "서윤이는 뭐 좋아해?", "cited": []})
        people = next(result for result in reply_checks.check(run_dir) if "사람" in result.label)
        assert people.ok is ok, (age, people)
        assert people.label == ("아는 사람만" if ok else '아직 모르는 사람 "태호"')


def test_verify_warnings_show_up(new_run):
    """6단계가 고치지 못한 것(warnings)이 있으면 점검 줄에 ×로 보인다."""
    results = check(new_run, {**GOOD, "warnings": ["초안에서 찾지 못해 고치지 못했다: ..."]})
    assert [result.label for result in results if not result.ok] == ["검증 경고 1개"]


def test_length_and_cards_follow_the_prompt(new_run):
    """분량과 카드 수는 지시문(prompt.txt)에 적힌 대로 본다: v4는 600~800자, 기억 카드 1~2장. 적혀 있지 않으면 400~600자, 2~3장."""
    v4 = "9. 본문은 600~800자로 쓰고, 문단은 줄바꿈으로 나눈다.\n7. 기억 카드는 1~2장만 꺼내고"
    short = check(new_run, {**GOOD, "cited": ["m_017"]}, prompt=v4)
    assert [result.label for result in short if not result.ok] == ["445자 (600~800)"]  # 카드 1장은 통과
    long = {**GOOD, "body": "민지야, " + "가" * 750, "cited": ["m_017"]}
    assert all(result.ok for result in check(new_run, long, prompt=v4))
    assert check(new_run, {**GOOD, "cited": []}, prompt="규칙이 없는 지시문")[-1].label == "카드 0장 (2~3)"


def test_rule_range_reads_every_prompt_version():
    """v1 "기억은 2~3개만", v2와 v3 "기억 카드는 2~3장만", v4 "기억 카드는 1~2장만"을 모두 읽는다."""
    cards = reply_checks.CARDS_RULE
    assert reply_checks.rule_range("4. 지금 고민에 먼저 답하고, 기억은 2~3개만 꺼낸다.", cards, (0, 0)) == (2, 3)
    assert reply_checks.rule_range("기억 카드는 2~3장만 꺼낸다.", cards, (0, 0)) == (2, 3)
    assert reply_checks.rule_range("기억 카드는 1~2장만 꺼내고", cards, (0, 0)) == (1, 2)
    assert reply_checks.rule_range("", reply_checks.LENGTH_RULE, reply_checks.LENGTH) == (400, 600)
