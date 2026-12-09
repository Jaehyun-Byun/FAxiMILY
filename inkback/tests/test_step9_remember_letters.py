# (2026-12-09) @Jaehyun-Byun 9단계 편지 기억이 주고받은 편지를 묶음에 차례로 쌓고, 대화 카드에 번호를 매기고, 답을 들은 카드를 닫고, 한 번짜리 편지는 쌓지 않는지 확인하는 테스트입니다. 진짜 Claude는 부르지 않습니다 (가짜 Claude나 가짜 모드).

from datetime import date
from pathlib import Path

import pytest

import claude_api
import config
import data_shapes
import letter_thread
import materials_loader
import run_folder
from conftest import FAKE
from steps import step1_read_child_letter, step2_decide_parent_age, step9_remember_letters

LETTER = "영희야, 안녕. 나는 2026년의 민지야. 다음 주 화요일에 첫 면접이 있어. 요즘 회사 다니는 친구들이 부러워. 너는 스물다섯에 뭐가 제일 힘들었어?"
REPLY = "민지야, 면접 꼭 잘 봐. 나도 은행 원서를 여섯 번 떨어졌어. 면접 끝나면 어땠는지 알려 줄래? 다음 편지에 우리 동네 사진도 보낼게."


def ready_run(new_run, *, reply=REPLY, photo=None, **changes):
    """8단계까지 끝난 실행 폴더 (답장 본문과 사진 설명만 넣는다). changes는 new_run에 넘긴다 (thread, settings, sent_on)."""
    run_dir = new_run(letter_text=LETTER, **changes)
    for step in (step1_read_child_letter, step2_decide_parent_age):
        assert run_folder.run_step(step, run_dir).status == "done", step.NAME
    run_folder.write(run_dir, "reply.json", {"body": reply, "cited": []})
    run_folder.write(run_dir, "photo.json", photo or data_shapes.Photo())
    return run_dir


def notes(*cards, closed=()) -> data_shapes.TalkNotes:
    """가짜 Claude가 돌려줄 대화 카드 (누가, 종류, 글, 열림). id와 번호는 아무렇게나 줘도 9단계가 다시 매긴다."""
    return data_shapes.TalkNotes(
        cards=[data_shapes.TalkCard(id="x", n=9, who=who, kind=kind, text=text, open=is_open) for who, kind, text, is_open in cards],
        closed=list(closed),
    )


def test_rule_cards_quote_the_letters():
    """Claude 없이 규칙으로 뽑는 카드 (한 번짜리 편지와 가짜 모드): 편지 문장을 따옴표째 옮긴다.
    자녀의 사실은 다음 편지에서 이어 물을 만한 것(면접)이 먼저이고 인사말은 빠진다. 부모의 물음과 약속은 열어 둔다.
    뽑을 문장이 없으면 편지 앞부분 한 줄을 남긴다."""
    found = step9_remember_letters.notes_by_rule(LETTER, REPLY, "민지", "영희")
    assert [(card.who, card.kind, card.text, card.open) for card in found.cards] == [
        ("child", "사실", '"다음 주 화요일에 첫 면접이 있어."', False),
        ("child", "사실", '"나는 2026년의 민지야."', False),
        ("child", "질문", '"너는 스물다섯에 뭐가 제일 힘들었어?"', False),
        ("parent", "질문", '"면접 끝나면 어땠는지 알려 줄래?"', True),
        ("parent", "약속", '"다음 편지에 우리 동네 사진도 보낼게."', True),
    ]
    assert found.closed == []
    assert [card.text for card in step9_remember_letters.notes_by_rule("엄마 안녕", "응.", "민지", "영희").cards] == ['"엄마 안녕"']


def test_one_off_letter_is_not_kept(new_run, threads_dir):
    """묶음 이름이 없는 한 번짜리 편지: Claude를 부르지 않고(키가 없어도 된다) 규칙 카드만 talk.json에 남기고, 묶음에 쌓지 않는다."""
    run_dir = ready_run(new_run)
    step9_remember_letters.run(run_dir)
    talk = run_folder.read(run_dir, "talk.json")
    assert (talk.thread, talk.saved_to, talk.closed, talk.exchange.n) == ("", "", [], 1)
    assert [card.id for card in talk.exchange.cards] == ["t01_1", "t01_2", "t01_3", "t01_4", "t01_5"]
    assert (talk.exchange.letter, talk.exchange.reply, talk.exchange.parent_age) == (LETTER, REPLY, 25)
    assert not threads_dir.exists()


def test_thread_keeps_letters_in_order_and_closes_answered_cards(new_run, fake_claude, threads_dir):
    """묶음이 있으면 가벼운 Claude가 카드를 뽑고, 9단계가 id와 번호를 "t01_1"처럼 다시 매겨 out/threads/<묶음>/thread.json에 쌓는다.
    다음 편지에서 Claude가 닫았다고 한 카드는, 정말 열려 있던 것만 닫는다."""
    first = ready_run(new_run, thread="t01")
    fake_claude.answer(
        notes(("child", "사실", "민지는 다음 주 화요일에 첫 면접을 본다", False), ("parent", "질문", "영희는 면접이 어땠는지 알려 달라고 했다", True))
    )
    step9_remember_letters.run(first)
    talk = run_folder.read(first, "talk.json")
    assert [(card.id, card.n) for card in talk.exchange.cards] == [("t01_1", 1), ("t01_2", 1)]
    assert Path(talk.saved_to) == threads_dir / "t01" / letter_thread.FILE
    request = fake_claude.requests[0]
    assert (request["model"], request["output_format"]) == (config.REMEMBER_MODEL, data_shapes.TalkNotes)
    assert request["system"] == materials_loader.prompt_text(step9_remember_letters.RULES_FILE)
    assert request["output_config"] == {"effort": step9_remember_letters.EFFORT}
    user = request["messages"][0]["content"]
    assert "[이름] 자녀: 민지 / 부모: 영희\n\n[앞에서 열려 있던 카드]\n없음\n" in user
    assert f"[이번 편지] 민지의 편지\n{LETTER}\n" in user and f"[이번 답장] 영희의 답장\n{REPLY}" in user

    second = ready_run(new_run, thread="t01", sent_on=date(2026, 12, 11), reply="민지야, 면접 얘기 들으니 내가 다 떨린다.")
    fake_claude.answer(notes(("child", "사실", "민지는 면접을 잘 봤다", False), closed=["t01_2", "t01_1", "t05_9"]))
    step9_remember_letters.run(second)
    assert "- t01_2 (영희의 질문) 영희는 면접이 어땠는지 알려 달라고 했다" in fake_claude.requests[1]["messages"][0]["content"]
    talk = run_folder.read(second, "talk.json")
    assert (talk.exchange.n, [card.id for card in talk.exchange.cards], talk.closed) == (2, ["t02_1"], ["t01_2"])
    history = letter_thread.load("t01")
    assert history.family_id == "t01" and [exchange.n for exchange in history.exchanges] == [1, 2]
    assert history.open_cards() == []


def test_running_again_rewrites_the_same_letter(new_run):
    """9단계를 다시 돌려도(같은 실행) 묶음에는 한 번만 남는다. 가짜 모드는 규칙 카드를 Claude의 답 대신 쓴다."""
    run_dir = ready_run(new_run, thread="t01", settings=FAKE)
    for _ in range(2):
        assert run_folder.run_step(step9_remember_letters, run_dir).status == "done"
    history = letter_thread.load("t01")
    assert [exchange.run_id for exchange in history.exchanges] == [run_dir.name]
    assert history.exchanges[0].cards[0].text == '"다음 주 화요일에 첫 면접이 있어."'
    assert run_folder.read(run_dir, "run.json").steps["9"].calls[0].model == claude_api.FAKE_MODEL


def test_letter_kept_later_gets_the_next_number(new_run):
    """두 편지가 같은 빈 묶음을 읽고 거의 함께 돌면(팩스 두 장), 나중에 쌓는 편지가 2번째가 되고 카드 id도 t02로 고친다."""
    first = ready_run(new_run, thread="t01", settings=FAKE)
    second = ready_run(new_run, thread="t01", settings=FAKE, sent_on=date(2026, 12, 5))
    for run_dir in (first, second):
        assert run_folder.run_step(step9_remember_letters, run_dir).status == "done"
    talk = run_folder.read(second, "talk.json")
    assert talk.exchange.n == 2 and {card.id[:4] for card in talk.exchange.cards} == {"t02_"}
    assert [exchange.run_id for exchange in letter_thread.load("t01").exchanges] == [first.name, second.name]


def test_enclosed_photo_is_remembered(new_run):
    """사진을 붙인 답장이면 사진 뒷면 글을 함께 남긴다 (다음 지시문이 '사진을 같이 넣었다'를 보여 주고, 사진이 두 통 잇달아 붙지 않는다).
    사진을 그리지 못한 답장(wanted false)이면 남기지 않는다."""
    photo = data_shapes.Photo(wanted=True, caption="학교 앞 분식집에서", file="photo.jpg")
    run_folder.run_step(step9_remember_letters, ready_run(new_run, thread="t01", settings=FAKE, photo=photo))
    skipped = data_shapes.Photo(caption="학교 앞", made_by="사진을 그리지 못해 붙이지 않았다: 접속 실패")
    run_folder.run_step(step9_remember_letters, ready_run(new_run, thread="t01", settings=FAKE, photo=skipped, sent_on=date(2026, 12, 6)))
    assert [exchange.photo_caption for exchange in letter_thread.load("t01").exchanges] == ["학교 앞 분식집에서", ""]


@pytest.mark.parametrize("full_name, given", [("박선영", "선영"), (" 김영희 ", "영희"), ("남궁민수", "남궁민수"), ("윤", "윤")])
def test_given_name(full_name, given):
    """카드와 Claude에게 보내는 글에는 부모를 성 뗀 이름으로 쓴다 (세 글자 이름만 뗀다)."""
    assert step9_remember_letters.given_name(full_name) == given
