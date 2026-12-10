# (2026-12-03) @Jaehyun-Byun 4단계 Prompt 조립이 지시문을 맞게 채우는지, 답장이 그 시절에서 쓰이는지 API 없이 확인하는 테스트입니다.

from datetime import date

import pytest

import config
import materials_loader
import run_folder
import data_shapes
from conftest import CARD, LETTER_TEXT, make_request
from steps import step4_build_prompt, step2_decide_parent_age, step1_read_child_letter, step3_search_memories

V2 = data_shapes.Settings(reply_prompt="reply_v2.txt", effort="high")
V3 = data_shapes.Settings(reply_prompt="reply_v3.txt", effort="high")
V4 = data_shapes.Settings(reply_prompt="reply_v4.txt", effort="high")


def prompt_for(new_run, cards=(CARD,), **changes) -> str:
    """1, 2단계를 돌리고 3단계 결과(기억 카드)를 넣은 뒤 4단계 지시문을 만든다."""
    run_dir = new_run(**changes)
    step1_read_child_letter.run(run_dir)
    step2_decide_parent_age.run(run_dir)
    run_folder.write(run_dir, "memories.json", {"top_k": list(cards)})
    step4_build_prompt.run(run_dir)
    return run_folder.read(run_dir, "prompt.txt")


def test_prompt_memory_mode(new_run):
    text = prompt_for(new_run)

    for block in ("[페르소나]", "[말투]", "[기억 카드]", "[자녀 편지]", "[규칙]", "[출력 형식]"):
        assert block in text
    assert "너는 1995년, 25살의 김영희이다." in text  # 1970년생 + 25살
    assert "신림동 자취방, 은행 취업 준비 중." in text
    assert "편지 상대: 2026년의 너의 아이 민지 (25살" in text  # 보낸 날(2026-12-04)의 해
    assert "예시) 밥은 꼭 챙겨 먹어." in text
    assert "[m_017] 25세, 은행 원서 6번 탈락, 막막함" in text
    assert LETTER_TEXT in text
    assert "그 시절의 현재형" in text
    assert "P.S.에는 민지에게 묻는 질문 하나" in text
    assert "1995년 이후에 일어날 일은 모른다" in text
    assert "{{" not in text and "{%" not in text and "\n\n\n" not in text


@pytest.mark.parametrize("prompt", ["reply_v1.txt", "reply_v2.txt", "reply_v3.txt", "reply_v4.txt"])
def test_prompt_stays_in_that_era(new_run, prompt):
    """답장은 그 시절의 부모가 그 시절에서 보낸다. 지금의 부모나 가족에게 물어보라는 말은 없어야 한다."""
    settings = data_shapes.Settings(reply_prompt=prompt, effort="high")
    for death_age in (None, 58, 20):  # 살아 계심, 기억 모드에서 돌아가심, 가정 모드
        text = prompt_for(new_run, death_age=death_age, settings=settings)
        assert "지금의 엄마" not in text
        assert "가족에게" not in text
        assert "{{" not in text and "{%" not in text and "\n\n\n" not in text


@pytest.mark.parametrize("prompt", ["reply_v1.txt", "reply_v2.txt", "reply_v3.txt", "reply_v4.txt"])
def test_prompt_if_alive_mode(new_run, prompt):
    text = prompt_for(new_run, death_age=20, settings=data_shapes.Settings(reply_prompt=prompt, effort="high"))  # 25살 > 20살
    assert "20살에 세상을 떠났다" in text
    assert "살아 있었다면" in text  # 6단계 근거 검증이 가정 모드를 알아보는 말
    assert '"(해석)"' in text


def test_prompt_without_cards(new_run):
    assert "(이번 편지에 맞는 기억 카드가 없다)" in prompt_for(new_run, cards=())


def test_prompt_without_life_at_that_age(new_run):
    text = prompt_for(new_run, child_age=30)  # 시험 가족은 23~27살의 삶만 있다
    assert "너는 2000년, 30살의 김영희이다.\n편지 상대" in text


def test_prompt_template_comes_from_request(new_run):
    run_dir = new_run(settings=data_shapes.Settings(reply_prompt="reply_v9.txt", effort="high"))
    step1_read_child_letter.run(run_dir)
    step2_decide_parent_age.run(run_dir)
    run_folder.write(run_dir, "memories.json", {"top_k": []})
    with pytest.raises(FileNotFoundError) as error:
        step4_build_prompt.run(run_dir)
    assert "prompting/reply_v9.txt이(가) 없다" in str(error.value)
    assert "있는 지시서: reply_v1.txt" in str(error.value)


# ---------------- 지시서 v2: 데모 가족의 그날 ----------------


def demo_prompt(family_id: str, child_age: int, letter: str, cards: tuple[str, ...] = (), settings=V2) -> str:
    """데모 가족으로 지시문을 만든다 (기본 v2). cards는 그 가족의 카드 id (3단계 결과 대신 넣는다)."""
    family = materials_loader.load_family(family_id)
    request = make_request(family_id=family_id, child_age=child_age, settings=settings)
    run_dir = run_folder.create(request, family, letter_text=letter)
    step1_read_child_letter.run(run_dir)
    step2_decide_parent_age.run(run_dir)
    by_id = {card.id: card for card in family.memories}
    run_folder.write(run_dir, "memories.json", {"top_k": [by_id[card_id].model_dump(mode="json") for card_id in cards]})
    step4_build_prompt.run(run_dir)
    text = run_folder.read(run_dir, "prompt.txt")
    assert "{{" not in text and "{%" not in text and "\n\n\n" not in text
    return text


def test_v2_answers_from_that_day(runs_dir):
    """이순영 26살: 1997년 9월 9일, 서윤이를 낳고 엿새째. 그날까지의 뉴스만 알고, 두 달 뒤의 IMF는 모른다."""
    letter = "엄마, 나 회사에서 구조조정 얘기가 나와. 카톡으로 계속 소문이 돌아."
    text = demo_prompt("p02", 26, letter, cards=("m_044", "m_050"))
    assert "너는 1997년 9월 9일을 사는 26살의 이순영이다." in text
    assert "[그날] 1997년 9월 9일, 서윤이를 낳고 엿새째" in text
    assert "[서윤]\n며칠 전에 태어났다." in text
    assert "- 1997년 7월 15일 기아 부도유예 (기아 사태)" in text
    assert "IMF" not in text and "외환위기" not in text
    assert '- "카톡" (그때 쓰던 것: 삐삐, 전화)' in text  # 편지 속 그때 없던 말
    assert "있지만 아직 드문 것: 휴대폰 (흔히 쓰던 것: 삐삐와 공중전화)" in text
    assert "[m_044] 1997년 9월, 26살 (이번 달): 스물여섯 늦여름, 딸 서윤을 낳았다" in text
    assert "[m_050] 1997년 가을, 26살 (요즘): TV에서 기아자동차가 위기라는 뉴스가 이어졌다" in text
    assert "- 성호 씨: 남편" in text
    assert '"늦은 건 없다"' not in text  # 33살부터 쓴 말버릇


def test_v2_people_and_phrases_of_that_age(runs_dir):
    """김미정 23살(1997년 12월 28일): 이듬해 봄에 만날 태호 씨는 없고, 23살부터 쓴 말버릇은 있다. 서명은 8단계가 붙인다."""
    text = demo_prompt("p01", 23, "엄마, 첫 직장 들어갔는데 너무 힘들어. 아빠는 언제 처음 만났어?")
    assert "너는 1997년 12월 28일을 사는 23살의 김미정이다." in text
    assert "태호" not in text
    assert '말버릇 "있잖아", "웃기지?", "일단 이번 주만 넘기자"' in text
    assert "- 정 대리님: IMF 때 회사를 떠난 선배" in text  # 그날의 관계 (석 달 전에는 일을 가르쳐 준 선배)
    assert "[서윤]\n아직 태어나지 않았다." in text
    assert '서윤의 편지 속 "아빠"는 네가 아직 만나지 않은 사람이다.' in text  # 자기 아빠(외할아버지)와 헷갈리지 않게
    assert "1997년 11월 21일 IMF 구제금융 신청" in text
    assert "서명한다" not in text
    assert "(이번 편지에 맞는 기억 카드가 없다)" in text


def test_v2_other_parent_once_met(runs_dir):
    """24살(1998년 11월)의 김미정은 태호 씨를 남자친구로 안다. 자녀에게 "네 아빠"라고 말하는 것은 결혼한 뒤다."""
    text = demo_prompt("p01", 24, "엄마, 아빠는 언제 처음 만났어?")
    assert "아직 만나지 않은 사람이다" not in text
    assert "- 태호 씨: 남자친구" in text
    assert '"네 아빠"' not in text


def test_v2_without_snapshot(runs_dir):
    """스냅샷이 없는 가족(p99)은 그해 전체가 답장 시점이고 [그날]이 없다. 자녀가 그해 뒤에 태어나면 "태어나기 전"."""
    text = demo_prompt("p99", 25, "엄마, 요즘 취업 때문에 잠이 안 와.")
    assert "너는 1990년을 사는 25살의 박선영이다." in text
    assert "[그날]" not in text and "[곁의 사람]" not in text
    assert "[민지]\n아직 태어나지 않았다." in text
    assert "[기억 카드] 네가 겪은 일\n" in text  # 그날이 없으니 "얼마 전" 괄호도 없다
    assert "3. 너는 1990년까지 일어난 일만 안다." in text


def test_v2_if_alive_mode(runs_dir):
    """박선영은 58살에 떠났다. 60살 자녀에게는 살아 있었다면 2025년을 어떻게 지냈을지 그리고, (해석)을 붙인다."""
    text = demo_prompt("p99", 60, "엄마, 나 올해 예순이 됐어.")
    assert "실제의 너는 58살에 세상을 떠났다. 이 답장은 네가 살아 있었다면 2025년을 어떻게 지냈을지 그려 보며 쓴다." in text
    assert "[민지]" not in text  # 가정 모드에서는 자녀가 어디쯤 있는지 짐작하지 않는다
    assert '추정한 문장 끝에는 "(해석)"을 붙인다' in text


# ---------------- 지시서 v3: v2 + 위로하는 법 (prompting/empathy_prompting.txt) ----------------


def split_empathy(text: str) -> tuple[str, str]:
    """v3 지시문을 [위로하는 법] 블록과 나머지로 나눈다. 블록 제목 줄로 자른다 (본문 속 "[규칙]을 따른다"와 헷갈리지 않게)."""
    start, end = text.index("[위로하는 법]\n"), text.index("\n[규칙]\n") + 1
    return text[start:end], text[:start] + text[end:]


@pytest.mark.parametrize(
    "family_id, child_age, letter, cards, when",
    [
        ("p02", 26, "엄마, 나 회사에서 구조조정 얘기가 나와.", ("m_044", "m_050"), "1997년 9월 9일"),
        ("p01", 23, "엄마, 첫 직장 들어갔는데 너무 힘들어. 아빠는 언제 처음 만났어?", (), "1997년 12월 28일"),
        ("p99", 25, "엄마, 요즘 취업 때문에 잠이 안 와.", (), "1990년"),
        ("p99", 60, "엄마, 나 올해 예순이 됐어.", (), "2025년"),  # 가정 모드
    ],
)
def test_v3_is_v2_with_empathy(runs_dir, family_id, child_age, letter, cards, when):
    """v3는 v2에 [위로하는 법]만 더한다 (자녀 편지 뒤, 규칙 앞). 위로하는 법에는 자녀 이름, 나이, 답장 시점이 채워진다."""
    v2 = demo_prompt(family_id, child_age, letter, cards)
    v3 = demo_prompt(family_id, child_age, letter, cards, settings=V3)
    empathy, rest = split_empathy(v3)
    assert rest == v2
    assert v3.index("[자녀 편지]") < v3.index("[위로하는 법]") < v3.index("\n[규칙]\n")
    child = materials_loader.load_family(family_id).child_name
    assert f"{child}처럼 {child_age}살을 지금 살고 있는 네가" in empathy
    assert f"너도 {when} 뒤의 일은 모른다." in empathy
    assert "1. 마음부터 받는다." in empathy and "8. 편지에 죽고 싶다" in empathy
    assert "#}" not in v3 and "Rogers" not in v3  # 근거 설명({# #})은 Claude에게 가지 않는다


# ---------------- 지시서 v4: 자녀인 줄 모르는 부모, 그 무렵 또래 말, 편지글로 쓰는 법, 친구 말투의 위로, 팩스 한 장 ----------------

JOB_LETTER = "엄마, 나 요즘 취업 때문에 너무 힘들어. 서류만 스무 번 넘게 떨어졌어. 엄마도 내 나이 때 이런 적 있었어?"
# 지시문이 관계를 흘리는 말. "부모님"(부모 자신의 부모)이나 "알아들었다"와 겹치지 않게 골랐다
GIVEAWAYS = ("자녀", "네 딸", "네 아들", "외할", "네 아빠", "이 답장의 마음", "태어나지 않았다", "바로 너다")


def test_v4_letter_style_and_era_speech(runs_dir):
    """김미정 22살(1996년 11월 25일): 그 무렵 또래 말(방가방가, 머피의 법칙)이 들어가고, 1997년 말에야 신문에 오른 왕따, 정리해고는 없다.
    받은 편지 뒤에 편지글로 쓰는 법, 친구 말투의 위로, 600~800자 규칙이 차례로 온다."""
    text = demo_prompt("p01", 22, JOB_LETTER, ("m_017", "m_018"), settings=V4)
    speech = text[text.index("[그 무렵 또래 말] 1996년 11월 25일 무렵") : text.index("[기억 카드]")]
    assert '"방가방가": 반갑다는 인사' in speech and '"머피의 법칙"' in speech and '"8282": 삐삐 숫자로 빨리빨리' in speech
    assert "왕따" not in text and "정리해고" not in text and "퇴출" not in text
    order = ["[그 무렵 세상]", "[그 무렵 또래 말]", "[기억 카드]", "[받은 편지]", "[편지글로 쓰는 법]", "[위로하는 법]", "\n[규칙]\n"]
    assert [text.index(block) for block in order] == sorted(text.index(block) for block in order)
    assert '[그날]의 "이 답장을 쓰는 곳"을 쓰고' in text  # 스냅샷에 쓰는 곳이 있다
    assert "이 답장을 쓰는 곳: 자취방에서" in text
    assert "서윤처럼 22살을 사는 친구다" in text and "그런 마음이 드는 게 당연해" in text  # 상담 말투는 쓰지 말라는 예로만
    assert "본문은 600~800자로" in text and "기억 카드는 1~2장만" in text
    assert "#}" not in text and "Green" not in text and "Rogers" not in text  # 설명 줄은 Claude에게 가지 않는다


@pytest.mark.parametrize(
    "family_id, child_age, letter, cards, coincidence",
    [
        ("p01", 22, JOB_LETTER, ("m_017", "m_018"), False),  # 서윤이 태어나기 전
        ("p01", 23, "엄마, 첫 직장 들어갔는데 너무 힘들어. 아빠는 언제 처음 만났어?", (), False),
        ("p02", 26, "엄마, 나 회사에서 구조조정 얘기가 나와.", ("m_044", "m_050"), True),  # 서윤이를 낳고 엿새째
        ("p99", 60, "엄마, 나 올해 예순이 됐어.", (), False),  # 가정 모드
    ],
)
def test_v4_parent_does_not_know_the_child(runs_dir, family_id, child_age, letter, cards, coincidence):
    """v4의 부모는 편지를 쓴 사람이 자기 자녀인 줄 모른다. 지시문 어디에도 그 관계를 알려 주는 말이 없고(편지 글 자체는 빼고),
    곁의 사람 줄에 '자녀에게는 "외할머니"'가 붙지 않고, 이미 태어난 아이와 이름이 같으면 우연으로 여기게 한다."""
    text = demo_prompt(family_id, child_age, letter, cards, settings=V4)
    child = materials_loader.load_family(family_id).child_name
    outside_letter = text.replace(letter, "")
    leaked = [word for word in GIVEAWAYS if word in outside_letter]
    assert not leaked, leaked
    assert f"너는 {child}의 얼굴도 사정도 모른다." in text
    assert f"너와 {child}의 사이를 짐작하거나 암시하지 않는다." in text
    assert ("네 곁의 아이와 이름이 같은 것은 우연으로 여긴다." in text) is coincidence


def test_v4_without_snapshot(runs_dir):
    """박선영 25살(1990년): 스냅샷이 없어 [그날]과 쓰는 곳 문장이 빠진다.
    또래 말은 1987~1989년 코미디와 광고에서 퍼진 말이 날짜 순으로 오고, 1991년에 나온 "몰래카메라"는 없다."""
    text = demo_prompt("p99", 25, "엄마, 요즘 취업 때문에 잠이 안 와.", settings=V4)
    assert "[그날]" not in text
    assert "2. 지금 이 편지를 쓰는 자리를 한 번 보여 준다. 시각, 방 안의 소리" in text
    start = text.index("[그 무렵 또래 말] 1990년 무렵 또래들이 쓰던 말\n")
    speech = text[start : text.index("쓴다면 네 [말투]", start)]
    assert speech.splitlines()[1].startswith('- "반갑구만 반가워요": ')
    assert '- "따봉": 아주 좋다는 말' in speech and '- "영구 없다": ' in speech
    assert "몰래카메라" not in speech and "그래, 결심했어" not in speech


def test_v4_without_era_speech(runs_dir):
    """또래 말 자료가 없는 때(박선영이 살아 있었다면의 2025년)는 [그 무렵 또래 말] 블록이 통째로 빠진다."""
    text = demo_prompt("p99", 60, "엄마, 나 올해 예순이 됐어.", settings=V4)
    assert "[그 무렵 또래 말]" not in text


@pytest.mark.parametrize(
    "family_id, child_age, letter, cards",
    [
        ("p01", 22, JOB_LETTER, ("m_017", "m_018")),
        ("p02", 26, "엄마, 나 회사에서 구조조정 얘기가 나와.", ("m_044", "m_050")),
        ("p99", 60, "엄마, 나 올해 예순이 됐어.", ()),  # 가정 모드
    ],
)
def test_v4_keeps_the_v3_blocks(runs_dir, family_id, child_age, letter, cards):
    """v4는 말투, 그 무렵 세상, 기억 카드를 v3와 같은 부품으로 쓰고 [그 무렵 또래 말]만 더한다. 페르소나와 그 뒤는 v4의 부품이다."""
    v3 = demo_prompt(family_id, child_age, letter, cards, settings=V3)
    v4 = demo_prompt(family_id, child_age, letter, cards, settings=V4)
    middle3 = v3[v3.index("[말투]\n") : v3.index("[자녀 편지]\n")]
    middle4 = v4[v4.index("[말투]\n") : v4.index("[받은 편지]\n")]
    if "[그 무렵 또래 말]" in middle4:
        start = middle4.index("[그 무렵 또래 말]")
        middle4 = middle4[:start] + middle4[middle4.index("[기억 카드]") :]
    assert middle4 == middle3
    assert "1. 마음부터 받는다." not in v4 and "1. 알아들었다는 것은 설명하지 말고 반응으로 보인다." in v4


# ---------------- 지시서 v5: 주고받은 편지 기억, 그 무렵 노래와 방송, 사진 부록 ----------------

V5 = data_shapes.Settings(reply_prompt="reply_v5.txt", effort="high", photo="never")


def v5_prompt(family_id, child_age, letter, *, history=None, sent_on=date(2026, 12, 4), photo="never"):
    """데모 가족으로 v5 지시문을 만든다. history를 주면 그 묶음으로 이어 받은 편지다. (지시문, 실행 폴더)를 돌려준다.
    3단계는 기억 DB 없이 대역이 돌아 열린 대화 카드와 바로 앞 편지의 카드를 넘긴다."""
    family = materials_loader.load_family(family_id)
    settings = V5.model_copy(update={"photo": photo})
    request = make_request(family_id=family_id, child_age=child_age, settings=settings, sent_on=sent_on, thread=family_id if history else "")
    run_dir = run_folder.create(request, family, letter_text=letter, history=history)
    for step in (step1_read_child_letter, step2_decide_parent_age, step3_search_memories):
        assert run_folder.run_step(step, run_dir).status == "done", step.NAME
    step4_build_prompt.run(run_dir)
    text = run_folder.read(run_dir, "prompt.txt")
    assert "{{" not in text and "{%" not in text and "\n\n\n" not in text
    return text, run_dir


def one_exchange(family_id, child, *, as_of, parent_age, photo_caption=""):
    """한 번 주고받은 묶음: 자녀의 계획(닫힘)과 부모가 물은 것(열림) 카드가 있다. 자녀 편지는 2026-12-01에 왔다.
    카드 글은 이름 뒤에 받침에 따라 바뀌는 조사가 오지 않게 썼다 (어느 이름이 와도 맞게)."""
    exchange = data_shapes.Exchange(
        n=1,
        run_id="r1",
        sent_on=date(2026, 12, 1),
        as_of=as_of,
        parent_age=parent_age,
        letter=f"안녕, 나는 2026년의 {child}. 다음 주 화요일에 첫 발표가 있어.",
        reply="편지가 정말 왔네. 발표 잘하고 꼭 알려 줘. 요즘은 무슨 노래 들어?",
        photo_caption=photo_caption,
        cards=[
            data_shapes.TalkCard(id="t01_1", n=1, who="child", kind="사실", text=f"{child}의 첫 발표가 다음 주 화요일에 있다", open=False),
            data_shapes.TalkCard(id="t01_2", n=1, who="parent", kind="질문", text="요즘 무슨 노래를 듣는지 물었다", open=True),
        ],
    )
    return data_shapes.History(thread=family_id, family_id=family_id, exchanges=[exchange])


def test_v5_first_letter_is_a_surprise(runs_dir):
    """처음 받은 편지(묶음이 비었다): [처음 받은 편지]로 놀라며 시작하게 하고, 지난 편지 블록과 사진 블록은 없다.
    그 무렵 노래와 방송(1위 노래, 라디오와 진행자)이 들어가고, 관계를 흘리는 말은 v4처럼 없다."""
    letter = "엄마, 첫 직장 들어갔는데 너무 힘들어. 아빠는 언제 처음 만났어?"
    text, _ = v5_prompt("p01", 23, letter)
    assert "[처음 받은 편지]" in text and "[우리가 주고받은 편지]" not in text and "[동봉할 사진]" not in text
    assert "모르는 사람에게서 편지가 왔다. 보낸 사람은 서윤(23살)이다." in text
    assert "다른 때에서 왔다고는 생각하지 않는다" in text and "편지에 적힌 해는 답장에 숫자로 적지 않는다" in text  # 부모는 미래에서 온 편지인 줄 모른다 (2026-12-10)
    assert "앞날에서 온" not in text and "시간을 거슬러" not in text
    assert "2026" not in text[: text.index("[받은 편지]")]  # 자녀 편지 앞의 지시에는 그 해 숫자가 없다
    assert "너는 서윤의 얼굴도 사정도 모른다." in text
    assert "처음 편지를 주고받는 또래에게 쓰듯 쓴다.\n" in text  # 다음 줄(고향, 성격)과 붙지 않는다
    culture = text[text.index("[그 무렵 노래와 방송] 1997년 12월 28일 무렵") : text.index("[기억 카드]")]
    assert "요즘 1위 노래:" in culture and "별이 빛나는 밤에 (MBC" in culture
    later = [song for song in materials_loader.load_era_culture() if song.kind == "노래" and date(1997, 12, 28) < song.since <= date(1998, 3, 31)]
    assert later, "그날 뒤 석 달 안에 1위를 한 노래가 자료에 있어야 이 확인이 뜻이 있다"
    assert not [song.name for song in later if f'"{song.name}"' in culture]  # 그날 뒤에 1위를 한 노래는 모른다
    assert "- photo_scene:" not in text
    leaked = [word for word in GIVEAWAYS if word in text.replace(letter, "")]
    assert not leaked, leaked


def test_v5_next_letter_remembers_the_last(runs_dir):
    """두 번째 편지: 지난 편지와 답장 글 전체, 매듭짓지 못한 대화 카드(괄호), 지난 답장에서 지난 날을 보여 준다.
    답장 시점은 자녀가 기다린 날(10일)만큼 흘러, [그날]이 스냅샷 날의 모습이라고 밝힌다. 그래도 두 달 뒤의 IMF는 모른다."""
    history = one_exchange("p02", "서윤", as_of=date(1997, 9, 9), parent_age=26)
    text, run_dir = v5_prompt("p02", 26, "순영아, 발표 잘 끝났어! 너는 요즘 뭐 해?", history=history, sent_on=date(2026, 12, 11))
    assert run_folder.read(run_dir, "persona.json").as_of == date(1997, 9, 19)
    assert "편지로 사귄 서윤(26살)에게서 2번째 편지가 왔다." in text
    assert "[그날] 1997년 9월 9일, 서윤이를 낳고 엿새째\n아래는 그날의 네 모습이다. 그날에서 10일이 지나 지금은 1997년 9월 19일이다." in text
    assert "편지를 몇 번 주고받으며 가까워지는 또래에게 쓰듯 쓴다.\n" in text
    assert "[처음 받은 편지]" not in text
    block = text[text.index("[우리가 주고받은 편지]") : text.index("[받은 편지]")]
    assert "서윤에게서 편지를 1번 받고 답장을 보냈다. 이번이 2번째 편지다. 네가 지난 답장을 쓴 것은" in block
    assert "두 번째 편지라 아직은 조금 조심스럽다." in block
    assert "[1번째 편지] 서윤의 편지 (2026년 12월 1일)\n안녕, 나는 2026년의 서윤." in block
    assert "[1번째 답장] 네 답장 (1997년 9월 9일)\n편지가 정말 왔네." in block
    assert "- 1번째 편지, 네 물음: 요즘 무슨 노래를 듣는지 물었다 (아직 답을 듣지 못했다)" in block
    assert "- 1번째 편지, 서윤: 서윤의 첫 발표가 다음 주 화요일에 있다\n" in block  # 닫힌 카드에는 괄호가 없다
    assert "IMF" not in text and "외환위기" not in text


def test_v5_older_letters_shrink_to_one_line(runs_dir):
    """지난 편지가 FULL_LETTERS(2)번보다 많으면 오래된 것은 '그때 뽑은 카드' 한 줄로 줄인다. 편지가 오갈수록 더 친해진다."""
    history = one_exchange("p01", "서윤", as_of=date(1997, 12, 28), parent_age=23)
    first = history.exchanges[0]
    history.exchanges += [first.model_copy(update={"n": n, "run_id": f"r{n}", "cards": []}) for n in (2, 3)]
    text, _ = v5_prompt("p01", 23, "미정아, 또 썼어.", history=history, sent_on=date(2026, 12, 4))
    block = text[text.index("[우리가 주고받은 편지]") : text.index("[받은 편지]")]
    one_line = "[1번째 편지와 답장] 서윤의 편지 (2026년 12월 1일), 네 답장 (1997년 12월 28일): "
    assert one_line + "서윤의 첫 발표가 다음 주 화요일에 있다 / 요즘 무슨 노래를 듣는지 물었다\n" in block
    assert "[1번째 편지] 서윤의 편지" not in block
    assert "[2번째 편지] 서윤의 편지" in block and "[3번째 답장] 네 답장" in block
    assert "이번이 4번째 편지다." in block and "편지가 몇 번 오가며 꽤 편해졌다." in block


def test_v5_photo_block_when_wanted(runs_dir):
    """사진을 붙이는 답장이면 [동봉할 사진]과 [출력 형식]의 photo_scene, photo_caption 줄이 들어간다."""
    text, _ = v5_prompt("p01", 23, "미정아, 안녕.", photo="always")
    assert "[동봉할 사진]\n이번 답장에는 며칠 전에 찍은 네 사진 한 장을 같이 넣는다." in text
    assert "- photo_scene:" in text and "- photo_caption:" in text
    assert text.index("[동봉할 사진]") < text.index("\n[규칙]\n")


@pytest.mark.parametrize("mode, wanted", [("always", True), ("never", False)])
def test_photo_wanted_follows_settings(mode, wanted):
    request = make_request(settings=V5.model_copy(update={"photo": mode}), thread="t01")
    assert step4_build_prompt.photo_wanted(request, data_shapes.History(), "편지") is wanted


def test_photo_auto_is_steady_and_never_twice_in_a_row(monkeypatch):
    """auto는 편지 몇 통(PHOTO_EVERY)에 한 번꼴이다. 주사위 대신 묶음, 편지 번호, 편지 앞부분으로 정해서 다시 돌려도 답이 같고,
    지난 답장에 사진을 붙였으면 이번에는 붙이지 않는다."""
    request = make_request(settings=V5.model_copy(update={"photo": "auto"}), thread="t01")
    letters = [f"{n}번째로 쓰는 편지야. 요즘 어떻게 지내?" for n in range(60)]
    picks = [step4_build_prompt.photo_wanted(request, data_shapes.History(), letter) for letter in letters]
    assert picks == [step4_build_prompt.photo_wanted(request, data_shapes.History(), letter) for letter in letters]
    assert 8 <= sum(picks) <= 32  # 60통에 대략 20번 (3통에 한 번)
    monkeypatch.setattr(config, "PHOTO_EVERY", 1)  # 늘 붙일 차례여도
    with_photo = one_exchange("t01", "민지", as_of=None, parent_age=25, photo_caption="학교 앞에서")
    assert step4_build_prompt.photo_wanted(request, data_shapes.History(), "편지") is True
    assert step4_build_prompt.photo_wanted(request, with_photo, "편지") is False
