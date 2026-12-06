# (2026-12-03) @Jaehyun-Byun 4단계 Prompt 조립이 지시문을 맞게 채우는지, 답장이 그 시절에서 쓰이는지 API 없이 확인하는 테스트입니다.

import pytest

import materials_loader
import run_folder
import data_shapes
from conftest import CARD, LETTER_TEXT, make_request
from steps import step4_build_prompt, step2_decide_parent_age, step1_read_child_letter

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
    """이순영 26살: 1997년 9월 9일, 지훈이를 낳고 엿새째. 그날까지의 뉴스만 알고, 두 달 뒤의 IMF는 모른다."""
    letter = "엄마, 나 회사에서 구조조정 얘기가 나와. 카톡으로 계속 소문이 돌아."
    text = demo_prompt("p03", 26, letter, cards=("m_044", "m_050"))
    assert "너는 1997년 9월 9일을 사는 26살의 이순영이다." in text
    assert "[그날] 1997년 9월 9일, 지훈이를 낳고 엿새째" in text
    assert "[지훈]\n며칠 전에 태어났다." in text
    assert "- 1997년 7월 15일 기아 부도유예 (기아 사태)" in text
    assert "IMF" not in text and "외환위기" not in text
    assert '- "카톡" (그때 쓰던 것: 삐삐, 전화)' in text  # 편지 속 그때 없던 말
    assert "있지만 아직 드문 것: 휴대폰 (흔히 쓰던 것: 삐삐와 공중전화)" in text
    assert "[m_044] 1997년 9월, 26살 (이번 달): 스물여섯 늦여름, 아들 지훈을 낳았다" in text
    assert "[m_050] 1997년 가을, 26살 (요즘): TV에서 기아자동차가 위기라는 뉴스가 이어졌다" in text
    assert "- 성호 씨: 남편" in text
    assert '"늦은 건 없다"' not in text  # 33살부터 쓴 말버릇


def test_v2_people_and_phrases_of_that_age(runs_dir):
    """김미정 23살(1997년 12월 28일): 이듬해 봄에 만날 태호 씨는 없고, 23살부터 쓴 말버릇은 있다. 서명은 7단계가 붙인다."""
    text = demo_prompt("p02", 23, "엄마, 첫 직장 들어갔는데 너무 힘들어. 아빠는 언제 처음 만났어?")
    assert "너는 1997년 12월 28일을 사는 23살의 김미정이다." in text
    assert "태호" not in text
    assert '말버릇 "있잖아", "웃기지?", "일단 이번 주만 넘기자"' in text
    assert "- 정 대리님: IMF 때 회사를 떠난 선배" in text  # 그날의 관계 (석 달 전에는 일을 가르쳐 준 선배)
    assert "[서연]\n아직 태어나지 않았다." in text
    assert '서연의 편지 속 "아빠"는 네가 아직 만나지 않은 사람이다.' in text  # 자기 아빠(외할아버지)와 헷갈리지 않게
    assert "1997년 11월 21일 IMF 구제금융 신청" in text
    assert "서명한다" not in text
    assert "(이번 편지에 맞는 기억 카드가 없다)" in text


def test_v2_other_parent_once_met(runs_dir):
    """24살(1998년 11월)의 김미정은 태호 씨를 남자친구로 안다. 자녀에게 "네 아빠"라고 말하는 것은 결혼한 뒤다."""
    text = demo_prompt("p02", 24, "엄마, 아빠는 언제 처음 만났어?")
    assert "아직 만나지 않은 사람이다" not in text
    assert "- 태호 씨: 남자친구" in text
    assert '"네 아빠"' not in text


def test_v2_without_snapshot(runs_dir):
    """스냅샷이 없는 가족(p01)은 그해 전체가 답장 시점이고 [그날]이 없다. 자녀가 그해 뒤에 태어나면 "태어나기 전"."""
    text = demo_prompt("p01", 25, "엄마, 요즘 취업 때문에 잠이 안 와.")
    assert "너는 1990년을 사는 25살의 박선영이다." in text
    assert "[그날]" not in text and "[곁의 사람]" not in text
    assert "[민지]\n아직 태어나지 않았다." in text
    assert "[기억 카드] 네가 겪은 일\n" in text  # 그날이 없으니 "얼마 전" 괄호도 없다
    assert "3. 너는 1990년까지 일어난 일만 안다." in text


def test_v2_if_alive_mode(runs_dir):
    """박선영은 58살에 떠났다. 60살 자녀에게는 살아 있었다면 2025년을 어떻게 지냈을지 그리고, (해석)을 붙인다."""
    text = demo_prompt("p01", 60, "엄마, 나 올해 예순이 됐어.")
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
        ("p03", 26, "엄마, 나 회사에서 구조조정 얘기가 나와.", ("m_044", "m_050"), "1997년 9월 9일"),
        ("p02", 23, "엄마, 첫 직장 들어갔는데 너무 힘들어. 아빠는 언제 처음 만났어?", (), "1997년 12월 28일"),
        ("p01", 25, "엄마, 요즘 취업 때문에 잠이 안 와.", (), "1990년"),
        ("p01", 60, "엄마, 나 올해 예순이 됐어.", (), "2025년"),  # 가정 모드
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
    text = demo_prompt("p02", 22, JOB_LETTER, ("m_017", "m_018"), settings=V4)
    speech = text[text.index("[그 무렵 또래 말] 1996년 11월 25일 무렵") : text.index("[기억 카드]")]
    assert '"방가방가": 반갑다는 인사' in speech and '"머피의 법칙"' in speech and '"8282": 삐삐 숫자로 빨리빨리' in speech
    assert "왕따" not in text and "정리해고" not in text and "퇴출" not in text
    order = ["[그 무렵 세상]", "[그 무렵 또래 말]", "[기억 카드]", "[받은 편지]", "[편지글로 쓰는 법]", "[위로하는 법]", "\n[규칙]\n"]
    assert [text.index(block) for block in order] == sorted(text.index(block) for block in order)
    assert '[그날]의 "이 답장을 쓰는 곳"을 쓰고' in text  # 스냅샷에 쓰는 곳이 있다
    assert "이 답장을 쓰는 곳: 자취방에서" in text
    assert "서연처럼 22살을 사는 친구다" in text and "그런 마음이 드는 게 당연해" in text  # 상담 말투는 쓰지 말라는 예로만
    assert "본문은 600~800자로" in text and "기억 카드는 1~2장만" in text
    assert "#}" not in text and "Green" not in text and "Rogers" not in text  # 설명 줄은 Claude에게 가지 않는다


@pytest.mark.parametrize(
    "family_id, child_age, letter, cards, coincidence",
    [
        ("p02", 22, JOB_LETTER, ("m_017", "m_018"), False),  # 서연이 태어나기 전
        ("p02", 23, "엄마, 첫 직장 들어갔는데 너무 힘들어. 아빠는 언제 처음 만났어?", (), False),
        ("p03", 26, "엄마, 나 회사에서 구조조정 얘기가 나와.", ("m_044", "m_050"), True),  # 지훈이를 낳고 엿새째
        ("p01", 60, "엄마, 나 올해 예순이 됐어.", (), False),  # 가정 모드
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


def test_v4_without_era_speech_or_snapshot(runs_dir):
    """박선영 25살(1990년): 또래 말 자료가 없는 해라 그 블록이 통째로 빠지고, 스냅샷이 없어 쓰는 곳 문장도 빠진다."""
    text = demo_prompt("p01", 25, "엄마, 요즘 취업 때문에 잠이 안 와.", settings=V4)
    assert "[그 무렵 또래 말]" not in text and "[그날]" not in text
    assert "2. 지금 이 편지를 쓰는 자리를 한 번 보여 준다. 시각, 방 안의 소리" in text


@pytest.mark.parametrize(
    "family_id, child_age, letter, cards",
    [
        ("p02", 22, JOB_LETTER, ("m_017", "m_018")),
        ("p03", 26, "엄마, 나 회사에서 구조조정 얘기가 나와.", ("m_044", "m_050")),
        ("p01", 60, "엄마, 나 올해 예순이 됐어.", ()),  # 가정 모드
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
