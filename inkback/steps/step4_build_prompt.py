# (2026-11-29) @Jaehyun-Byun 4단계 Prompt 조립: 페르소나, 그날의 모습, 말투, 그 무렵 세상, 기억, 편지를 한 장의 지시문으로 묶는다. 개발 1단계에서 구현했고, 지시서 v2에 맞춰 그날의 재료를, v5에 맞춰 지난 편지와 사진 부록을 더했습니다.

"""
4. Prompt 조립

하는 일: 페르소나, 그날의 모습, 말투, 그 무렵 세상, 기억, 편지를 한 장의 지시문으로 묶는다
도구:    Jinja2 템플릿 (prompting/ 안의 지시서. 실행마다 request.json의 settings.reply_prompt로 고른다)
받는 것: 실행 폴더의 request.json, family.json, history.json(지난 편지), letter.json, persona.json, memories.json
         (그리고 모든 가족이 같이 쓰는 Data_era/의 시대 사건, 시대 말, 노래와 방송)
만드는 것: 실행 폴더의 prompt.txt

지시서에 넘기는 값. 지시서는 쓰는 값만 골라 쓴다 (reply_v1은 (v2) 표시가 없는 값만, reply_v2와 reply_v3는 (v4), (v5) 표시가 없는 값만,
reply_v4는 (v5) 표시가 없는 값만, reply_v5는 모두).
reply_v3, v4는 한 장짜리가 아니라 부품(persona_prompting.txt 등)을 {% include %}로 이어 붙이고, 부품도 같은 값을 쓴다.
  1 페르소나     name, relation, year, parent_age, mode, death_age, life, child, child_age, now_year
                 (v2) when 답장 시점 글자, hometown, education, looks, traits 그 나이의 성격,
                      snapshot 그날의 모습, child_stage, child_now, stage_attitude 자녀가 어디쯤 있나,
                      other_parent 아직 만나지 않은 자녀의 다른 부모("아빠"), people 그날 아는 사람
                 (v4) people_plain 그날 아는 사람에서 '자녀에게는 "외할머니"'를 뺀 것 (v4의 부모는 편지를 쓴 사람이 자녀인 줄 모른다)
                 (v5) letter_no 이번이 몇 번째 편지인가 (1이면 처음 받은 편지), snapshot_when 스냅샷 날짜 글자,
                      moved_days 편지가 오가며 답장 시점이 스냅샷 날에서 흐른 날수 (2단계 continue_thread)
  2 말투         address, endings, habit, notes, samples / (v2) phrases 그 나이의 말버릇, style, serious_about
  3 그 무렵 세상  (v2) news 1년 사이의 뉴스, common_things, rare_things, late_words 편지 속 그때 없던 말
                 (v4) era_speech 그 무렵 또래가 쓰던 말 (Data_era/era_speech.json, 5년 사이)
                 (v5) culture 그 무렵 노래(가요 순위 1위), 라디오와 진행자, 텔레비전, 영화, 유행한 물건 (era_songs.json, era_culture.json)
  4 기억 카드     cards 한 줄 요약 / (v2) cards_full 날짜, 얼마 전, 장면, 함께한 사람까지
  5 자녀 편지     letter
  6 주고받은 편지 (v5) past_letters 지난 편지 (최근 2번은 편지와 답장 글 전체, 그 앞은 한 줄),
                      talk 3단계가 고른 대화 카드 한 줄씩 (열린 것은 "(아직 답하지 않았다)" 같은 표시),
                      closeness 주고받은 횟수에 따른 친한 정도, since_last 지난 답장에서 흐른 때
  7 사진 부록     (v5) photo 이번 답장에 그 시절 사진을 붙이나 (photo_wanted. 켜지면 [출력 형식]에 사진 칸이 붙는다)
  8 받는 사람    (v5) child_gender 편지를 쓴 사람의 성별 (writer_gender: config.WRITER_GENDER, 없으면 child_relation), my_gender 답장하는 부모의 성별 (2026-12-10)
그 나이의 스냅샷이 없는 가족(p99처럼)은 v2의 그날 칸이 비고, 답장 시점은 그해 전체("1990년")가 된다.
"""

import hashlib
from datetime import date
from pathlib import Path

import answer_moment
import config
import materials_loader
import run_folder
import data_shapes

STEP = 4
NAME = "Prompt 조립"
DOES = "페르소나, 그날의 모습, 말투, 그 무렵 세상, 기억, 편지를 한 장의 지시문으로 묶는다"
TOOL = "Jinja2 템플릿"
INPUTS = ("request.json", "family.json", "history.json", "letter.json", "persona.json", "memories.json")
OUTPUT = "prompt.txt"
PHASE = 1  # 개발 몇 단계에서 만드는지

GENDER_OF = {"엄마": "여자", "아빠": "남자", "딸": "여자", "아들": "남자"}  # 부르는 말로 아는 성별 (v5 [받는 사람에게 맞추기])
OTHER_PARENT = {"엄마": "아빠", "아빠": "엄마"}  # 답장을 쓰는 부모가 엄마면, 자녀의 다른 부모는 아빠

# 주고받은 편지 (v5)
FULL_LETTERS = 2  # 지난 편지 가운데 글 전체를 보여 주는 수 (최근 것부터). 그 앞의 편지는 한 줄로 줄인다
OLD_CARDS = 3  # 한 줄로 줄인 편지에 붙이는 그때의 대화 카드 수
TALK_LABEL = {"질문": "물음", "약속": "약속", "부탁": "부탁", "마음": "마음", "사실": ""}  # 대화 카드 줄의 머리말
# 열린 카드(아직 매듭짓지 못한 것)에 붙이는 표시: (누가 쓴 말, 종류) -> 괄호 안 글
OPEN_MARK = {
    ("child", "질문"): "아직 답하지 않았다",
    ("parent", "질문"): "아직 답을 듣지 못했다",
    ("child", "약속"): "아직 지켰다는 말을 듣지 못했다",
    ("parent", "약속"): "아직 지키지 않았다",
    ("child", "부탁"): "아직 들어주지 못했다",
    ("parent", "부탁"): "아직 답을 듣지 못했다",
}

# 아직 없는 단계를 대신할 결과 예시 (studio의 "예시로 채우기"). 진짜 지시문의 앞부분만 줄였다
EXAMPLE = """[페르소나]
너는 1990년, 25살의 박선영이다.
신림동 자취방, 은행 취업 준비 중.
편지 상대: 2026년의 너의 아이 민지 (25살, 지금의 너와 같은 나이). 너를 "엄마"라고 부른다.

[말투]
호칭 "민지야"
어미 ~했지, ~거든, ~그래

[기억 카드]
[m_017] 25세, 은행 원서 6번 탈락, 막막함

[자녀 편지]
엄마, 나 요즘 취업 때문에 잠이 안 와.
"""


def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다."""
    request = run_folder.read(run_dir, "request.json")
    family = run_folder.read(run_dir, "family.json")
    letter = run_folder.read(run_dir, "letter.json")
    persona = run_folder.read(run_dir, "persona.json")
    memories = run_folder.read(run_dir, "memories.json")
    voice = family.voice
    day = answer_moment.cutoff(persona)  # 이날까지 일어난 일만 안다
    snapshot = family.snapshot_at(persona.parent_age) if persona.as_of else None
    stage, child_now = _child_stage(family, persona, snapshot)
    common, rare = answer_moment.things(day)
    history = run_folder.read(run_dir, "history.json").known_at(as_of=persona.as_of, parent_age=persona.parent_age)
    letter_no = len(history.exchanges) + 1 + request.known  # known: 기록 밖에서 이미 주고받은 편지 수 (2026-12-11)
    moved_days = (persona.as_of - snapshot.as_of).days if snapshot and persona.as_of > snapshot.as_of else 0

    text = materials_loader.prompt_template(request.settings.reply_prompt).render(
        # 1 페르소나
        name=family.parent_name,
        relation=family.relation,
        year=persona.year,
        parent_age=persona.parent_age,
        mode=persona.mode,
        death_age=family.death_age,
        life=_life_at(family.life, persona.parent_age),
        child=persona.child_name,
        child_age=persona.child_age,
        now_year=request.sent_on.year,
        when=answer_moment.when(persona),
        letter_no=letter_no,
        snapshot_when=answer_moment.date_text(snapshot.as_of) if snapshot else "",
        moved_days=moved_days,
        hometown=family.hometown,
        education=family.education,
        looks=family.looks,
        traits=[trait.text for trait in family.traits if trait.known_at(persona.parent_age)],
        snapshot=snapshot,
        child_stage=stage,
        child_now=child_now,
        stage_attitude=voice.by_stage.get(stage, "") if stage else "",
        other_parent=_other_parent_not_met(family, day),
        people=_people_lines(family, day, persona.child_name),
        people_plain=_people_lines(family, day, persona.child_name, to_child=False),
        # 2 말투
        address=voice.address,
        endings=voice.endings,
        habit=voice.habit,
        notes=voice.notes,
        samples=voice.samples,
        phrases=_phrases(voice, persona.parent_age),
        style=voice.style,
        serious_about=voice.serious_about,
        # 3 그 무렵 세상 (답장 시점까지만)
        news=[f"{answer_moment.date_text(event.occurred_on, event.date_precision)} {event.title}" for event in answer_moment.news(day)],
        common_things=[term.term for term in common],
        rare_things=[_with_instead(term.term, answer_moment.instead_at(term, day), "흔히 쓰던 것") for term in rare],
        late_words=[_with_instead(late.quoted(), late.instead, "그때 쓰던 것") for late in answer_moment.late_words(letter.text, day)],
        era_speech=[_speech_line(item) for item in answer_moment.speech(day)],
        culture=_culture_lines(answer_moment.culture(day), day),
        # 4 기억 카드
        cards=[_card_line(card) for card in memories.top_k],
        cards_full=[_card_full(card, persona.as_of, family) for card in memories.top_k],
        # 5 자녀 편지 (읽은 글자 그대로)
        letter=letter.text.strip(),
        # 6 주고받은 편지 (v5. 처음 받은 편지면 비어 있다)
        past_letters=_past_letters(history, persona.child_name),
        talk=[_talk_line(card, persona.child_name) for card in memories.talk],
        closeness=_closeness(letter_no),
        since_last=_since_last(history, persona, request.sent_on),
        # 7 사진 부록 (v5)
        photo=photo_wanted(request, history, letter.text),
        # 8 받는 사람에게 맞추기 (v5, 2026-12-10): 편지를 쓴 사람과 답장하는 부모의 성별
        child_gender=writer_gender(family),
        my_gender=GENDER_OF.get(family.relation, ""),
    )
    return run_folder.write(run_dir, OUTPUT, text)


def _life_at(life: list[data_shapes.LifeStage], age: int) -> data_shapes.LifeStage | None:
    """그 나이에 해당하는 시기(사는 곳, 하던 일)를 찾는다."""
    return next((stage for stage in life if stage.age_from <= age <= stage.age_to), None)


def _card_line(card: data_shapes.Card) -> str:
    """기억 카드 한 장을 "[m_017] 25세, 은행 원서 6번 탈락, 막막함" 한 줄로 만든다. 감정이 비면 건너뛴다 (v1)."""
    parts = [f"{card.age}세", card.event] + ([card.feeling] if card.feeling else [])
    return f"[{card.id}] " + ", ".join(parts)


def _card_full(card: data_shapes.Card, as_of: date | None, family: data_shapes.Family) -> str:
    """기억 카드 한 장을 날짜와 장면까지 한 줄로 (v2).

    "[m_050] 1997년 가을, 26살 (요즘): TV에서 기아자동차가 위기라는 뉴스가 이어졌다 / 함께: 서윤이"
    날짜는 아는 만큼만 읽고(정밀도), 괄호에는 답장 시점에서 얼마 전인지 쓴다. 날짜가 없는 카드는 나이만.
    """
    head = f"{card.age}살"
    if card.occurred_on:
        head = f"{answer_moment.date_text(card.occurred_on, card.date_precision)}, {head}"
        when = answer_moment.ago(card.occurred_on, card.date_precision, as_of) if as_of else ""
        head += f" ({when})" if when else ""
    story = card.event.rstrip(". ")
    if card.detail:
        story += ". " + card.detail
    parts = [story]
    if card.feeling:
        parts.append(f"그때 마음: {card.feeling}")
    called = {person.id: person.called or person.name for person in family.people}
    names = [called[person_id] for person_id in card.people if person_id in called]
    if names:
        parts.append(f"함께: {', '.join(names)}")
    return f"[{card.id}] {head}: " + " / ".join(parts)


def _child_stage(
    family: data_shapes.Family, persona: data_shapes.Persona, snapshot: data_shapes.Snapshot | None
) -> tuple[str | None, str]:
    """답장 시점에 자녀가 어디쯤 있나: (단계, 그때의 자녀 모습).

    스냅샷이 있으면 그대로 쓴다. 없으면 자녀 생일로 확실한 것만: 자녀가 태어난 해가 그해보다 뒤면 "태어나기 전".
    """
    if snapshot:
        return snapshot.child_stage, snapshot.child_now
    born = family.child_birth_date
    if born and persona.mode == "기억" and born.year > persona.year:
        return "태어나기 전", ""
    return None, ""


def _people_lines(family: data_shapes.Family, day: date, child: str, to_child: bool = True) -> list[str]:
    """그날 아는 사람 한 줄씩: '성호 씨: 남편. 네 살 많고 대학을 나왔다. 서윤에게는 "네 아빠"'.

    맨 앞은 부모가 그 사람을 부르는 말, 관계는 그날의 것(남자친구였다가 남편)이고,
    끝은 그때 자녀에게 그 사람을 말하는 말이다 (to_child=False면 뺀다. 자녀인 줄 모르는 v4). 아직 만나지 않은 사람과, 편지를 쓴 자녀는 넣지 않는다.
    """
    lines = []
    for person in family.people:
        role = person.role_on(day)
        if role is None or person.name == family.child_name:
            continue
        who = person.called or person.name
        about = [text for text in (role.role, person.about) if text and text != who]
        if to_child and role.to_child:
            about.append(f'{child}에게는 "{role.to_child}"')
        lines.append(f"{who}: {'. '.join(about)}" if about else who)
    return lines


def _other_parent_not_met(family: data_shapes.Family, day: date) -> str:
    """자녀의 다른 부모(엄마가 쓰면 "아빠")를 그날 아직 만나지 않았으면 그 호칭. 이미 만났거나 people.json에 없으면 빈 글자.

    people.json에서 자녀에게 "네 아빠"인 사람을 찾는다. 김미정 23살(1997년 12월)은 이듬해 봄에 만날 태호 씨를 모른다.
    자녀가 편지에 "아빠"라고 쓰면, 그 시절의 엄마는 자기 아빠(자녀의 외할아버지)와 헷갈리지 않고 모르는 사람으로 대한다.
    """
    other = OTHER_PARENT.get(family.relation, "")
    for person in family.people:
        to_child = [person.to_child] + [role.to_child for role in person.roles]
        if other and any(text.endswith(other) for text in to_child if text):
            return "" if person.known_on(day) else other
    return ""


def _phrases(voice: data_shapes.Voice, age: int) -> str:
    """그 나이에 쓰던 말버릇: '"있잖아", "웃기지?"'. 그 나이 뒤에 생긴 말버릇은 뺀다. phrases가 없으면 habit."""
    known = [phrase.text for phrase in voice.phrases if phrase.known_at(age)]
    if known:
        return ", ".join(f'"{text}"' for text in known)
    return f'"{voice.habit}"' if voice.habit else ""


def _speech_line(item: data_shapes.EraSpeech) -> str:
    """또래 말 한 줄: '"방가방가": 반갑다는 인사 (PC통신을 하던 젊은 사람들, 첫인사를 장난스럽게 할 때)'."""
    about = ", ".join(text for text in (item.who, item.how) if text)
    return f'"{item.text}": {item.means}' + (f" ({about})" if about else "")


def _culture_lines(found: answer_moment.Culture, day: date) -> dict[str, list[str]]:
    """그날의 노래와 방송을 지시문 한 줄씩으로 (v5). 그날 뒤에 알게 될 것(1위 몇 주, 끝나는 날)은 쓰지 않는다.

    songs   '김건모 "잘못된 만남" (5일 전 처음 1위)'
    radio   '별이 빛나는 밤에 (MBC 라디오 밤 10시, 진행 이문세)'
    tv      '모래시계 (SBS, 방송 중)', '질투 (MBC, 청춘 드라마, 2개월 전에 끝남)', '영심이 (KBS 2TV, 텔레비전 만화영화, 3주 전 첫 방송)'
    films   '접속 (한석규, 전도연, PC통신으로 만나는 두 사람의 이야기, 3주 전 개봉)'
    things  '마이마이 (삼성전자, 테이프를 넣어 듣는 휴대용 카세트 플레이어)'
    """

    def ago(item: data_shapes.EraCulture) -> str:
        return answer_moment.ago(item.since, item.since_precision, day)

    def tv_line(item: data_shapes.EraCulture) -> str:
        if item.until and item.until < day:
            state = f"{answer_moment.ago(item.until, 'day', day)}에 끝남"
        elif item.kind == "만화" and item.until is None:
            state = f"{ago(item)} 첫 방송"
        else:
            state = "방송 중"
        return f"{item.name} (" + ", ".join(text for text in (item.by, item.detail, state) if text) + ")"

    return {
        "songs": [f'{item.by} "{item.name}" ({ago(item)} 처음 1위)' for item in found.songs],
        "radio": [f"{item.name} (" + ", ".join(text for text in (item.detail, f"진행 {item.by}" if item.by else "") if text) + ")" for item in found.radio],
        "tv": [tv_line(item) for item in found.tv],
        "films": [f"{item.name} (" + ", ".join(text for text in (item.by, item.detail, f"{ago(item)} 개봉") if text) + ")" for item in found.films],
        "things": [item.name + (f" ({', '.join(text for text in (item.by, item.detail) if text)})" if item.by or item.detail else "") for item in found.things],
    }


def writer_gender(family: data_shapes.Family) -> str:
    """편지를 쓴 사람(자녀)의 성별: "여자", "남자", 모르면 빈 글자 (v5, 2026-12-10).

    config.WRITER_GENDER가 있으면 그것, 없으면 가족 데이터의 child_relation(딸이면 여자, 아들이면 남자).
    """
    if config.WRITER_GENDER in ("여자", "남자"):
        return config.WRITER_GENDER
    return GENDER_OF.get(family.child_relation, "")


def photo_wanted(request: data_shapes.Request, history: data_shapes.History, letter_text: str) -> bool:
    """이번 답장에 그 시절 사진을 붙이나 (v5). 주문서의 settings.photo를 따른다.

    always면 늘, never면 붙이지 않는다. auto면 편지 몇 통(config.PHOTO_EVERY)에 한 번꼴로 붙이되, 두 통 잇달아 붙이지는 않는다.
    auto의 "한 번꼴"은 주사위 대신 묶음 이름, 편지 번호, 편지 앞부분으로 정한다. 그래서 같은 편지로 다시 돌려도 답이 같다.
    """
    if request.settings.photo != "auto":
        return request.settings.photo == "always"
    if history.exchanges and history.exchanges[-1].photo_caption:
        return False  # 지난 답장에 사진을 붙였다
    seed = f"{request.thread}:{len(history.exchanges) + 1}:{letter_text.strip()[:50]}"
    return int(hashlib.sha256(seed.encode("utf-8")).hexdigest(), 16) % max(config.PHOTO_EVERY, 1) == 0


def _past_letters(history: data_shapes.History, child: str) -> list[str]:
    """지난 편지 (v5). 최근 FULL_LETTERS번은 편지와 답장 글 전체, 그 앞은 한 줄(그때 뽑은 대화 카드 몇 장).

    '[2번째 편지] 지은의 편지 (2026년 12월 8일)' 다음 줄부터 글, 이어서 '[2번째 답장] 네 답장 (1995년 3월 27일)'.
    이름 뒤에 받침에 따라 바뀌는 조사를 붙이지 않으려고 "지은의 편지"처럼 쓴다.
    """
    items = []
    full_from = len(history.exchanges) - FULL_LETTERS
    for index, exchange in enumerate(history.exchanges):
        sent = answer_moment.date_text(exchange.sent_on)
        answered = f" ({answer_moment.date_text(exchange.as_of)})" if exchange.as_of else ""
        if index < full_from:
            gist = " / ".join(card.text for card in exchange.cards[:OLD_CARDS]) or exchange.letter.strip().split("\n")[0][:60]
            items.append(f"[{exchange.n}번째 편지와 답장] {child}의 편지 ({sent}), 네 답장{answered}: {gist}")
            continue
        photo = f'\n(답장에 네 사진 한 장을 같이 넣었다. 사진 뒷면: "{exchange.photo_caption}")' if exchange.photo_caption else ""
        items.append(
            f"[{exchange.n}번째 편지] {child}의 편지 ({sent})\n{exchange.letter.strip()}\n\n"
            f"[{exchange.n}번째 답장] 네 답장{answered}\n{exchange.reply.strip()}{photo}"
        )
    return items


def _talk_line(card: data_shapes.FoundTalk, child: str) -> str:
    """대화 카드 한 줄 (v5): '1번째 편지, 지은의 물음: 1995년에는 뭐 하고 놀아? (아직 답하지 않았다)'."""
    label = TALK_LABEL.get(card.kind, "")
    if card.who == "child":
        who = f"{child}의 {label}" if label else child
    else:
        who = f"네 {label}" if label else "너"
    mark = OPEN_MARK.get((card.who, card.kind), "") if card.open else ""
    return f"{card.n}번째 편지, {who}: {card.text}" + (f" ({mark})" if mark else "")


def _closeness(letter_no: int) -> str:
    """편지를 몇 번 주고받았나에 따른 친한 정도 (v5). 처음 받은 편지면 빈 글자 ([처음 받은 편지]가 대신한다)."""
    if letter_no <= 1:
        return ""
    if letter_no == 2:
        return "두 번째 편지라 아직은 조금 조심스럽다. 그래도 다시 온 편지가 반갑고, 지난번보다 한결 편하게 쓴다. 지난번에 궁금했던 것을 하나 묻는다."
    if letter_no <= 4:
        return "편지가 몇 번 오가며 꽤 편해졌다. 말투가 한결 가까워지고, 가벼운 장난도 섞고, 지난번에 못 한 이야기도 조금 꺼낸다."
    if letter_no <= 7:
        return "이제 편지로 친해진 친구다. 농담도 하고, 답장을 기다린 마음도 숨기지 않고, 다른 데서는 잘 하지 않는 속 이야기도 털어놓는다."
    return "오래 편지를 주고받은 단짝 같은 사이다. 서로의 버릇과 사정을 알고, 굳이 설명하지 않아도 통하는 이야기를 한다."


def _since_last(history: data_shapes.History, persona: data_shapes.Persona, sent_on: date) -> str:
    """지난 답장에서 얼마나 지났나 (v5): '네가 지난 답장을 쓴 것은 6일 전이다.' 처음 받은 편지면 빈 글자.

    답장 시점(as_of)이 있으면 그 시절의 날짜로, 없으면(그해 전체로 답하는 가족) 자녀가 편지를 보낸 날짜로 센다.
    """
    if not history.exchanges:
        return ""
    last = history.exchanges[-1]
    if persona.as_of and last.as_of:
        if persona.as_of <= last.as_of:
            return "지난 답장을 쓴 그날 또 편지가 왔다."
        return f"네가 지난 답장을 쓴 것은 {answer_moment.ago(last.as_of, 'day', persona.as_of)}이다."
    days = (sent_on - last.sent_on).days
    return f"지난 편지가 오고 {days}일 만에 다시 편지가 왔다." if days > 0 else "지난 편지가 온 그날 또 편지가 왔다."


def _with_instead(name: str, instead: list[str], label: str) -> str:
    """'"카톡" (그때 쓰던 것: 삐삐, 전화)'. 대신 쓰던 것이 없으면 이름만."""
    return f"{name} ({label}: {', '.join(instead)})" if instead else name
