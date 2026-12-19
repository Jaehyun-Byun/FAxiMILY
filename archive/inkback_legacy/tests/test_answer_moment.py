# (2026-12-05) @Jaehyun-Byun 답장 시점의 부모가 아는 것과 모르는 것(그 무렵 뉴스, 흔하던 물건, 아직 없던 말, 아직 만나지 않은 사람)을 바르게 가르는지 확인하는 테스트입니다. 시대 자료(Data_era/)와 데모 가족을 그대로 씁니다.

from datetime import date

import pytest

import answer_moment
import data_shapes
import materials_loader

BORN = date(1997, 9, 9)  # 이순영(p02) 26살의 답장 시점: 서윤이를 낳고 엿새째. 두 달 뒤에 IMF가 온다
WINTER = date(1997, 12, 28)  # 김미정(p01) 23살의 답장 시점: IMF가 터지고 한 달. 태호 씨는 이듬해 4월에 만난다


def persona(**changes) -> data_shapes.Persona:
    data = {"family_id": "p02", "child_name": "서윤", "child_age": 26, "parent_age": 26, "year": 1997, "mode": "기억"}
    return data_shapes.Persona.model_validate({**data, **changes})


def era_term(name: str) -> data_shapes.EraTerm:
    return next(term for term in materials_loader.load_era()[1] if term.term == name)


def test_cutoff_and_when():
    """스냅샷이 있으면 그날, 없으면 그해 전체(마지막 날까지)."""
    assert answer_moment.cutoff(persona(as_of=BORN)) == BORN
    assert answer_moment.when(persona(as_of=BORN)) == "1997년 9월 9일"
    assert answer_moment.cutoff(persona()) == date(1997, 12, 31)
    assert answer_moment.when(persona()) == "1997년"


@pytest.mark.parametrize(
    ("precision", "text"), [("day", "1997년 9월 9일"), ("month", "1997년 9월"), ("season", "1997년 가을"), ("year", "1997년")]
)
def test_date_text_reads_only_what_is_known(precision, text):
    assert answer_moment.date_text(BORN, precision) == text


@pytest.mark.parametrize(
    ("day", "precision", "said"),
    [
        (date(1997, 9, 9), "day", "오늘"),
        (date(1997, 9, 8), "day", "어제"),
        (date(1997, 9, 3), "day", "6일 전"),
        (date(1997, 8, 15), "day", "3주 전"),
        (date(1997, 7, 15), "day", "2개월 전"),
        (date(1997, 9, 1), "month", "이번 달"),
        (date(1997, 9, 7), "season", "요즘"),
        (date(1997, 5, 1), "season", "4개월 전"),
        (date(1996, 4, 14), "day", "작년"),
        (date(1990, 1, 8), "day", "7년 전"),
        (date(1997, 1, 1), "year", "올해"),
        (date(1993, 1, 1), "year", "4년 전"),
        (date(1997, 11, 21), "day", ""),  # 아직 오지 않은 날은 말하지 않는다
    ],
)
def test_ago(day, precision, said):
    assert answer_moment.ago(day, precision, BORN) == said


def test_news_is_the_year_before():
    """그 무렵 뉴스는 답장 시점까지 1년 사이의 일만 (날짜 순). 두 달 뒤의 IMF는 9월의 엄마가 모른다.
    사료(era_events.json)는 계속 늘어나므로 목록 전체 대신 꼭 지켜야 할 것만 본다."""
    for day in (BORN, WINTER):
        dates = [event.occurred_on for event in answer_moment.news(day)]
        assert dates == sorted(dates) and all(0 <= (day - when).days < answer_moment.NEWS_DAYS for when in dates), day
    born = {event.id for event in answer_moment.news(BORN)}
    assert {"kia_crisis", "kal801"} <= born and not {"imf_bailout", "imf_agreement", "election_1997"} & born
    assert {"kia_crisis", "pcs_launch", "imf_bailout", "imf_agreement", "election_1997"} <= {event.id for event in answer_moment.news(WINTER)}


def test_things_common_and_rare():
    """1997년 9월: 삐삐와 노래방은 흔하고, 휴대폰과 인터넷은 있지만 드물다. 노래, 아직 없는 것, 사라진 것은 빠진다."""
    common, rare = (set(term.term for term in terms) for terms in answer_moment.things(BORN))
    assert {"삐삐", "CD", "노래방", "PC통신", "수능"} <= common
    assert rare == {"휴대폰", "인터넷", "이메일"}
    assert "카세트테이프" not in common  # 10년보다 오래 흔했던 것은 그날의 모습(스냅샷)에 이미 있다
    assert not {"언젠가는", "IMF", "문자", "학력고사"} & (common | rare)


def test_instead_is_what_existed_then():
    """카카오톡 대신 쓰던 "문자, 삐삐, 전화" 가운데 그날 있던 것만. 문자는 1998년부터, 삐삐는 2001년까지."""
    kakao = era_term("카카오톡")
    assert answer_moment.instead_at(kakao, BORN) == ["삐삐", "전화"]
    assert answer_moment.instead_at(kakao, date(2005, 6, 1)) == ["문자", "전화"]


def test_late_words_group_aliases():
    """같은 말의 여러 이름(카톡, 단톡방)은 한 묶음. 영어는 대소문자를 가리지 않는다."""
    late = answer_moment.late_words("요즘은 카톡 단톡방에서 다 정해. imf 얘기 들었어?", BORN)
    assert [(item.term.term, item.words, item.instead) for item in late] == [
        ("IMF", ["IMF"], []),
        ("카카오톡", ["카톡", "단톡방"], ["삐삐", "전화"]),
    ]
    assert late[1].quoted() == '"카톡", "단톡방"'


def test_late_words_skip_songs_and_plain_words():
    """노래 제목과, 보통 말과 겹치는 이름(era_terms.json의 plain)은 찾지 않는다."""
    text = "언젠가는 너도 알 거야. 스타일 좋은 언니가 도토리묵이랑 멜론을 사 왔어."
    assert answer_moment.late_words(text, date(1990, 1, 1)) == []
    assert [item.term.term for item in answer_moment.late_words("스타크래프트 하러 가자", BORN)] == ["스타크래프트"]
    assert era_term("싸이월드").check_words() == ["싸이월드", "미니홈피", "싸이"]
    assert era_term("언젠가는").check_words() == []


def test_people_not_met_yet():
    """김미정은 1998년 4월에 태호 씨를 만난다. 23살(1997년 12월)에는 모르고, 24살(1998년 11월)에는 안다."""
    family = materials_loader.load_family("p01")
    text = "서윤아, 태호 씨가 그러는데 은주도 잘 지낸대."
    assert answer_moment.unknown_names(text, family, WINTER) == ["태호"]
    assert answer_moment.unknown_names(text, family, date(1998, 11, 25)) == []
    assert answer_moment.unknown_names("한태호 씨", family, WINTER) == ["한태호"]  # 한 사람은 한 번만


def test_the_child_is_never_unknown():
    """편지를 쓴 자녀는 아직 태어나기 전이어도 걸리지 않는다 (편지로 알게 된 사람이다)."""
    family = materials_loader.load_family("p01")
    child = next(person for person in family.people if person.name == family.child_name)
    child.names = ["서윤"]
    assert answer_moment.unknown_names("서윤아, 태호 씨", family, WINTER) == ["태호"]


def test_speech_of_that_time():
    """그 무렵 또래 말: 그날 전 5년 사이에 쓰였다고 확인된 말만. 그날 뒤에 신문에 오른 말과 5년이 지난 말은 빠진다."""
    texts = lambda day: [item.text for item in answer_moment.speech(day)]  # noqa: E731
    assert texts(date(1980, 6, 1)) == []  # 가장 이른 자료(1980년 말의 이주일 유행어)보다 앞선다
    assert texts(date(1983, 6, 1)) == ["못생겨서 죄송합니다", "뭔가 보여드리겠습니다"]  # 날짜 순
    assert "못생겨서 죄송합니다" not in texts(date(1986, 6, 1))  # 1980년 말 자료에서 5년이 지났다
    dec_1990 = texts(date(1990, 12, 31))
    assert {"반갑구만 반가워요", "영구 없다", "음메 기살어", "따봉", "맞다고요", "심하다 심해"} <= set(dec_1990)
    assert not {"몰래카메라", "그래, 결심했어", "롱다리"} & set(dec_1990)  # 1991년, 1993년에야 나온 말
    assert "따봉" not in texts(date(1995, 6, 1))  # 5년이 지났다
    nov_1996 = texts(date(1996, 11, 25))
    assert {"방가방가", "머피의 법칙", "^^", "8282", "네티즌"} <= set(nov_1996)
    assert not {"왕따", "정리해고", "캥거루족", "추카"} & set(nov_1996)
    assert {"왕따", "정리해고", "캥거루족", "I am fine"} <= set(texts(date(1998, 12, 31)))
    assert "방가방가" not in texts(date(2001, 6, 1))  # 1995년 12월 자료에서 5년이 지났다
    assert {"얼짱", "몸짱"} <= set(texts(date(2006, 1, 1))) and "엽기" not in texts(date(2006, 6, 1))


def test_culture_of_that_day():
    """그 무렵 노래와 방송 (지시서 v5): 1995년 3월 20일에는 3월 15일에 처음 1위를 한 "잘못된 만남"이 들어가고,
    4월 26일에 1위를 한 "날개 잃은 천사"는 들어가지 않는다. 라디오는 그날 방송하던 진행자다 (별이 빛나는 밤에: 이문세, 1996년 12월부터 이적)."""
    day = date(1995, 3, 20)
    found = answer_moment.culture(day)
    songs = [item.name for item in found.songs]
    assert "잘못된 만남" in songs and "날개 잃은 천사" not in songs
    assert all(item.since <= day for group in (found.songs, found.radio, found.tv, found.films, found.things) for item in group)
    hosts = lambda when: {item.name: item.by for item in answer_moment.culture(when).radio}.get("별이 빛나는 밤에")  # noqa: E731
    assert (hosts(day), hosts(date(1997, 9, 9))) == ("이문세", "이적")
    limits = answer_moment.CULTURE_LIMITS
    assert len(found.songs) <= limits["노래"] and len(found.radio) <= limits["라디오"] and len(found.tv) <= limits["텔레비전"]


def test_culture_covers_every_year():
    """그해 가요 1위는 1981년부터 2009년까지 해마다 있고, 모든 칸이 출처를 단다 (Data_era/era_songs.json, era_culture.json)."""
    items = materials_loader.load_era_culture()
    assert [item.since for item in items] == sorted(item.since for item in items)
    assert {item.since.year for item in items if item.kind == "노래"} >= set(range(1981, 2010))
    assert {"라디오", "드라마", "예능", "영화", "물건"} <= {item.kind for item in items}
    assert all(item.source for item in items)


def test_speech_items_name_their_source():
    """또래 말은 모두 출처(자료 이름과 날짜, 주소)를 달고, 날짜를 추정으로 잡았으면 까닭을 적는다."""
    for item in materials_loader.load_era_speech():
        assert item.source and item.url.startswith("https://"), item.text
        assert item.how and item.means, item.text
        if item.kind in ("삐삐 숫자", "이모티콘"):  # 날짜가 없는 회고 자료에서 왔다
            assert item.since_note, item.text
