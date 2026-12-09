# (2026-12-05) @Jaehyun-Byun 데모 페르소나(p02 김미정, p03 이순영)의 전처리 결과가 원문과 맞고, 답장 시점마다 그 부모가 모르는 것(뒤의 사건, 아직 만나지 않은 사람, 아직 없던 말)이 새어 들지 않는지 확인하는 테스트입니다.

from datetime import date

import pytest

import data_shapes
import materials_loader

DEMO = ("p02", "p03")


@pytest.fixture(scope="module")
def era():
    return materials_loader.load_era()


@pytest.mark.parametrize("family_id", DEMO)
def test_every_card_quotes_the_source(family_id):
    """전처리는 원문을 고치지 않고 가리킨다. 카드와 돌아본 생각의 source_text는 줄마다 raw/의 원문에 그대로 있다."""
    raw = "\n".join(body for _, body in materials_loader.load_raw(family_id))
    family = materials_loader.load_family(family_id)
    items = [(card.id, card.source_text) for card in family.memories]
    items += [(note.id, note.source_text) for note in materials_loader.load_reflections(family_id)]
    assert all(text for _, text in items), "원문(source_text)이 빈 카드가 있다"
    missing = [(item_id, line) for item_id, text in items for line in text.split("\n") if line not in raw]
    assert not missing


@pytest.mark.parametrize("family_id", DEMO)
def test_cards_point_to_real_era_events_and_people_already_met(family_id, era):
    events, _ = era
    event_ids = {event.id for event in events}
    family = materials_loader.load_family(family_id)
    people = {person.id: person for person in family.people}
    for card in family.memories:
        assert set(card.era_events) <= event_ids, card.id
        for person_id in card.people:
            assert people[person_id].known_on(card.occurred_on), f"{card.id}: {card.occurred_on}에는 아직 {person_id}를 모른다"


@pytest.mark.parametrize("family_id", DEMO)
def test_every_age_from_20_to_35_has_an_answer_moment(family_id):
    family = materials_loader.load_family(family_id)
    assert sorted(snapshot.age for snapshot in family.snapshots) == list(range(20, 36))


@pytest.mark.parametrize("family_id", DEMO)
def test_no_later_words_at_any_answer_moment(family_id, era):
    """답장 시점에 부모가 아는 글(스냅샷과 그때까지의 카드)에는 그 뒤에 생긴 말과 노래가 없다."""
    _, terms = era
    family = materials_loader.load_family(family_id)
    for snapshot in family.snapshots:
        texts = [snapshot.title, snapshot.home, snapshot.doing, snapshot.people_now, snapshot.child_now, snapshot.money,
                 snapshot.days, snapshot.writing_scene, *snapshot.on_mind, *snapshot.holding_on, *snapshot.listening]  # fmt: skip
        for card in family.cards_known(as_of=snapshot.as_of, parent_age=snapshot.age):
            texts += [card.event, card.detail, card.feeling]
        text = "\n".join(texts)
        late = [word for term in terms if term.since > snapshot.as_of for word in term.words() if word in text]
        assert not late, f"{family_id} {snapshot.age}살({snapshot.as_of})에 아직 없던 말: {late}"


def test_young_parents_do_not_know_what_comes_next():
    """같은 나이 규칙의 데모 장면 세 가지."""
    # 이순영 26살(지훈이를 낳고 엿새째): 두 달 뒤의 IMF를 모른다. 27살(실직한 여름)에는 안다
    p03 = materials_loader.load_family("p03")
    imf_at = {
        age: [card.id for card in p03.cards_known(as_of=p03.snapshot_at(age).as_of, parent_age=age) if "imf_bailout" in card.era_events]
        for age in (26, 27)
    }
    assert p03.snapshot_at(26).as_of == date(1997, 9, 9)
    assert imf_at[26] == [] and imf_at[27]

    # 김미정 27살(서연이를 낳고 엿새째): 3월 29일의 인천공항 개항(m_067)과 4월의 회사 폐업(m_068)을 모른다
    p02 = materials_loader.load_family("p02")
    at_27 = {card.id for card in p02.cards_known(as_of=p02.snapshot_at(27).as_of, parent_age=27)}
    assert not {"m_067", "m_068"} & at_27

    # 김미정 23살(입사 첫해 겨울): 이듬해 봄에 만날 태호 씨를 모른다
    at_23 = p02.snapshot_at(23).as_of
    assert "taeho" not in {person.id for person in p02.people_known(at_23)}
    assert not [card.id for card in p02.cards_known(as_of=at_23, parent_age=23) if "taeho" in card.people]


def test_relationships_change_with_the_date():
    """태호 씨는 만난 해에는 엔지니어, 다음엔 남자친구, 결혼한 뒤에야 자녀에게 '네 아빠'다."""
    taeho = next(person for person in materials_loader.load_family("p02").people if person.id == "taeho")
    assert taeho.role_on(date(1997, 12, 28)) is None  # 아직 모른다
    assert taeho.role_on(date(1998, 11, 25)).to_child == ""  # 남자친구일 때는 자녀에게 '아빠'가 아니다
    assert taeho.role_on(date(2001, 3, 12)).to_child == "네 아빠"


def test_signature_reads_age_in_korean():
    assert [data_shapes.korean_age(age) for age in (20, 23, 26, 30, 35)] == ["스무", "스물세", "스물여섯", "서른", "서른다섯"]
    assert materials_loader.load_family("p02").voice.sign(23) == "스물세 살의 엄마가"
    with pytest.raises(ValueError):
        data_shapes.korean_age(0)


@pytest.mark.parametrize(("family_id", "person_id"), [("p02", "taeho"), ("p03", "seongho")])
def test_people_met_later_have_names(family_id, person_id):
    """배우자처럼 나중에 만나는 사람은 이름(names)이 있어야 자동 점검과 6단계가 "아직 모르는 사람"을 잡는다."""
    family = materials_loader.load_family(family_id)
    person = next(person for person in family.people if person.id == person_id)
    assert person.names and all(name in person.name for name in person.names)
    assert person.first_met > family.snapshot_at(20).as_of  # 20살의 답장 시점에는 아직 모른다


@pytest.mark.parametrize("family_id", DEMO)
def test_signature_is_not_in_the_style(family_id):
    """서명("1997년, 스물셋의 미정이가")은 8단계가 편지 끝에 붙인다. 문체에 적으면 답장 본문에도 들어가 두 번 서명한다."""
    assert not [rule for rule in materials_loader.load_family(family_id).voice.style if "서명" in rule]
