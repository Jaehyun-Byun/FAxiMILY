# (2026-12-05) @Jaehyun-Byun 답장 시점의 부모가 아는 것과 모르는 것(그 무렵 뉴스, 흔하던 물건, 아직 없던 말, 아직 만나지 않은 사람)을 가려 주는 파일입니다. 4단계 지시문, 6단계 근거 검증, 자동 점검이 같이 씁니다.

"""
답장 시점에 아는 것과 모르는 것

같은 나이 규칙의 부모는 답장 시점(persona.as_of)까지 일어난 일만 안다.
이 파일은 Data_era/의 시대 자료와 가족의 사람 목록을 그 날짜로 거른다.

cutoff(persona)                  답장 시점. 그 나이의 스냅샷이 없어 as_of가 비면 그해의 마지막 날로 본다
when(persona)                    답장 시점을 글자로: "1997년 9월 9일", 스냅샷이 없으면 "1995년"
date_text(day, 정밀도)            "1997년 9월 9일", "1997년 가을"처럼 아는 만큼만 읽는다
ago(day, 정밀도, 기준일)           기준일에서 본 그 일: "6일 전", "4개월 전", "작년"
news(day)                        그날까지 1년 사이의 시대 사건 (그 무렵 뉴스)
things(day)                      그날 전 10년 사이에 흔해진 것과, 있지만 아직 드문 것
speech(day)                      그날 전 5년 사이에 또래가 쓰던 말 (유행어, PC통신 말, 인터넷 말, 삐삐 숫자, 이모티콘)
culture(day)                     그날의 노래(가요 순위 1위), 라디오와 진행자, 텔레비전, 영화, 유행한 물건과 장소
instead_at(term, day)            그 말 대신 그때 쓰던 것 가운데 그날 있던 것
late_words(text, day)            글에 나오는 말 가운데 그날 아직 없던 말
unknown_names(text, family, day)  글에 나오는 사람 이름 가운데 그날 아직 만나지 않은 사람

말은 글자 그대로 찾는다 ("카톡"은 "카톡으로", "카톡방"에서도 걸린다. 영어는 대소문자를 가리지 않는다).
노래 제목과, 보통 말과 겹치는 이름(era_terms.json의 plain)은 찾지 않는다 (data_shapes.EraTerm.check_words).
"""

from dataclasses import dataclass
from datetime import date

import data_shapes
import materials_loader

NEWS_DAYS = 365  # 그 무렵 뉴스: 답장 시점까지 1년 사이의 사건
RECENT_DAYS = 3652  # 요즘 흔한 것: 답장 시점 전 10년 사이에 흔해진 것
SPEECH_DAYS = 1826  # 그 무렵 또래 말: 답장 시점 전 5년 사이에 쓰였다고 확인된 말
# 그 무렵 노래와 방송 (지시서 v5): 끝이 없는 것은 시작하고 며칠까지 넣나
SPANS = {"노래": 365, "영화": 365, "만화": 730}  # 1위를 한 지 1년, 개봉한 지 1년, 처음 방송하고 2년
AFTER_END_DAYS = 183  # 드라마와 예능은 끝나고 반년까지 이야기한다
CULTURE_LIMITS = {"노래": 8, "라디오": 5, "텔레비전": 6, "영화": 4, "물건": 6}  # 지시문에 넣는 최대 개수
SEASONS = {1: "겨울", 2: "겨울", 3: "봄", 4: "봄", 5: "봄", 6: "여름", 7: "여름", 8: "여름", 9: "가을", 10: "가을", 11: "가을", 12: "겨울"}


@dataclass
class LateWord:
    """글에 나왔지만 그날 아직 없던 말 하나."""

    words: list[str]  # 글에서 찾은 이름, 예: ["카톡", "단톡방"]
    term: data_shapes.EraTerm  # 그 말의 시대 자료, 예: 카카오톡 (2010-03-18부터)
    instead: list[str]  # 그때 대신 쓰던 것 가운데 그날 있던 것, 예: ["삐삐", "전화"]

    def quoted(self) -> str:
        """'"카톡", "단톡방"'"""
        return ", ".join(f'"{word}"' for word in self.words)


def cutoff(persona: data_shapes.Persona) -> date:
    """답장 시점. 스냅샷이 없으면 그해 12월 31일로 본다 (그해에 일어난 일은 다 아는 것으로)."""
    return persona.as_of or date(persona.year, 12, 31)


def when(persona: data_shapes.Persona) -> str:
    """답장 시점을 글자로: 스냅샷이 있으면 "1997년 9월 9일", 없으면 그해 전체 "1995년"."""
    return date_text(persona.as_of) if persona.as_of else f"{persona.year}년"


def date_text(day: date, precision: str = "day") -> str:
    """정밀도만큼 읽는다: day "1997년 9월 9일", month "1997년 9월", season "1997년 가을", year "1997년"."""
    if precision == "day":
        return f"{day.year}년 {day.month}월 {day.day}일"
    if precision == "month":
        return f"{day.year}년 {day.month}월"
    if precision == "season":
        return f"{day.year}년 {SEASONS[day.month]}"
    return f"{day.year}년"


def ago(day: date, precision: str, today: date) -> str:
    """today에서 본 그 일(day)이 얼마 전인가. 날짜를 아는 만큼만 말한다. 아직 오지 않은 날이면 빈 글자.

    그날까지 알면 "오늘", "어제", "6일 전", "3주 전", "2개월 전" / 그달이나 그 계절만 알면 "이번 달", "요즘", "4개월 전"
    1년이 넘으면 "작년", "3년 전" / 그해만 알면 "올해", "작년", "3년 전"
    """
    if day > today:
        return ""
    years = today.year - day.year
    if precision == "year":
        return "올해" if years == 0 else "작년" if years == 1 else f"{years}년 전"
    days = (today - day).days
    months = years * 12 + today.month - day.month
    if precision == "day" and days < 31:
        if days < 2:
            return "오늘" if days == 0 else "어제"
        return f"{days}일 전" if days < 7 else f"{days // 7}주 전"
    if precision == "season" and months < 3:
        return "요즘"
    if months < 1:
        return "이번 달"
    if months < 12:
        return f"{months}개월 전"
    return "작년" if years == 1 else f"{years}년 전"


def news(day: date) -> list[data_shapes.EraEvent]:
    """그날까지 1년 사이에 일어난 시대 사건 (날짜 순). 그날 뒤의 사건은 들어가지 않는다."""
    events, _ = materials_loader.load_era()
    return [event for event in events if 0 <= (day - event.occurred_on).days < NEWS_DAYS]


def things(day: date) -> tuple[list[data_shapes.EraTerm], list[data_shapes.EraTerm]]:
    """그날의 물건과 말: (요즘 흔한 것, 있지만 아직 드문 것). 노래와, 아직 없거나 이미 사라진 것은 뺀다.

    요즘 흔한 것은 그날 전 10년 사이에 흔해진 것만 넣는다. 오래된 것(카세트테이프)까지 넣으면
    뒤의 해일수록 목록이 끝없이 길어지고, 그 시절의 손때 묻은 물건은 스냅샷(그날)에 이미 있다.
    """
    _, terms = materials_loader.load_era()
    common, rare = [], []
    for term in terms:
        if term.kind == "노래" or not _in_use(term, day):
            continue
        if term.common_from and term.common_from > day:
            rare.append(term)
        elif (day - (term.common_from or term.since)).days <= RECENT_DAYS:
            common.append(term)
    return common, rare


def speech(day: date) -> list[data_shapes.EraSpeech]:
    """그날 또래가 쓰던 말 (날짜 순). 그날 전 5년 사이에 쓰였다고 확인된 말만, 그날 뒤에 나온 말은 넣지 않는다.

    1996년 11월에는 "방가방가", "머피의 법칙"이 들어가고, 1997년 말에야 신문에 오른 "왕따", "정리해고"는 들어가지 않는다.
    유행어는 몇 해 지나면 낡은 말이 되므로 5년이 지난 말도 뺀다.
    """
    return [
        item
        for item in materials_loader.load_era_speech()
        if 0 <= (day - item.since).days <= SPEECH_DAYS and (item.until is None or day < item.until)
    ]


@dataclass
class Culture:
    """그날 부모 둘레에서 들리고 보이던 것 (Data_era/era_songs.json, era_culture.json에서 고른 것)."""

    songs: list[data_shapes.EraCulture]  # 1년 사이에 가요 순위 1위를 한 노래 (가장 최근 넷과, 나머지에서 오래 1위를 한 넷)
    radio: list[data_shapes.EraCulture]  # 그날 방송 중인 라디오 (프로그램마다 그날의 진행자 하나)
    tv: list[data_shapes.EraCulture]  # 방송 중이거나 끝난 지 반년 안인 드라마, 예능, 만화
    films: list[data_shapes.EraCulture]  # 1년 사이에 개봉한 영화
    things: list[data_shapes.EraCulture]  # 10년 사이에 나와 아직 있는 물건, 장소, 서비스, 놀이

    def __bool__(self) -> bool:
        return any((self.songs, self.radio, self.tv, self.films, self.things))


def culture(day: date) -> Culture:
    """그날의 노래와 방송. 종류마다 고르는 규칙이 다르고, 많으면 중요한 것부터 몇 개만 고른다 (CULTURE_LIMITS).

    그날 뒤에 시작한 것은 넣지 않는다. 1995년 3월 20일에는 3월 15일에 처음 1위를 한 "잘못된 만남"이 들어가고,
    1995년 4월 26일에 1위를 한 "날개 잃은 천사"는 들어가지 않는다.
    """
    items = materials_loader.load_era_culture()
    age = {id(item): (day - item.since).days for item in items}

    def recent(kinds: tuple[str, ...], days: int) -> list[data_shapes.EraCulture]:
        return [item for item in items if item.kind in kinds and item.until is None and 0 <= age[id(item)] <= days]

    def on_air(kinds: tuple[str, ...], grace: int) -> list[data_shapes.EraCulture]:
        """since~until(끝나고 grace일까지)에 그날이 드는 것. until이 없으면 아직 이어진다."""
        return [
            item
            for item in items
            if item.kind in kinds and age[id(item)] >= 0 and (item.until is None or (day - item.until).days <= grace)
            and not (item.until is None and item.kind in SPANS)
        ]

    radio: dict[str, data_shapes.EraCulture] = {}
    for item in on_air(("라디오",), 0):
        if item.name not in radio or item.since > radio[item.name].since:
            radio[item.name] = item  # 진행자가 바뀌면 그날 가장 늦게 시작한 진행자
    tv = on_air(("드라마", "예능", "만화"), AFTER_END_DAYS) + recent(("만화",), SPANS["만화"])
    things = [item for item in on_air(("물건", "장소", "서비스", "놀이"), 0) if age[id(item)] <= RECENT_DAYS]
    songs = recent(("노래",), SPANS["노래"])
    newest = sorted(songs, key=lambda item: item.since, reverse=True)[: CULTURE_LIMITS["노래"] // 2]  # 지금 1위 언저리
    rest = [item for item in songs if item not in newest]
    return Culture(
        songs=sorted(newest + _pick(rest, CULTURE_LIMITS["노래"] - len(newest)), key=lambda item: item.since),
        radio=_pick(list(radio.values()), CULTURE_LIMITS["라디오"]),
        tv=_pick(tv, CULTURE_LIMITS["텔레비전"]),
        films=_pick(recent(("영화",), SPANS["영화"]), CULTURE_LIMITS["영화"], by_date=True),
        things=_pick(things, CULTURE_LIMITS["물건"]),
    )


def _pick(items: list[data_shapes.EraCulture], limit: int, by_date: bool = False) -> list[data_shapes.EraCulture]:
    """중요한 것, 그다음 최근 것부터 limit개. by_date면 고른 것을 날짜 순으로 다시 놓는다."""
    chosen = sorted(items, key=lambda item: (item.importance, item.since), reverse=True)[:limit]
    return sorted(chosen, key=lambda item: item.since) if by_date else chosen


def instead_at(term: data_shapes.EraTerm, day: date, terms: list[data_shapes.EraTerm] | None = None) -> list[str]:
    """그 말 대신 그때 쓰던 것(instead) 가운데 그날 있던 것만.

    카카오톡의 instead "문자, 삐삐, 전화"는 1997년에는 ["삐삐", "전화"] (문자는 1998년부터), 2005년에는 ["문자", "전화"] (삐삐는 2001년에 사라졌다).
    """
    terms = terms if terms is not None else materials_loader.load_era()[1]
    options = [item.strip() for item in term.instead.split(",") if item.strip()]
    return [item for item in options if all(_in_use(other, day) for other in terms if _mentions(item, other))]


def late_words(text: str, day: date) -> list[LateWord]:
    """글에 나오는 말 가운데 그날 아직 없던 말. 같은 말의 여러 이름(카톡, 단톡방)은 한 묶음이다."""
    _, terms = materials_loader.load_era()
    lowered = text.lower()
    found = []
    for term in terms:
        if term.since <= day:
            continue
        words = [word for word in term.check_words() if word.lower() in lowered]
        if words:
            found.append(LateWord(words=words, term=term, instead=instead_at(term, day, terms)))
    return found


def unknown_names(text: str, family: data_shapes.Family, day: date) -> list[str]:
    """글에 나오는 사람 이름 가운데 그날 아직 만나지 않은 사람 (people.json의 names). 편지를 받는 자녀는 뺀다."""
    found = []
    for person in family.people:
        if person.known_on(day) or person.name == family.child_name:
            continue
        found += [name for name in person.names if name in text][:1]
    return found


def _in_use(term: data_shapes.EraTerm, day: date) -> bool:
    """그날 이미 있었고 아직 사라지지 않았나."""
    return term.since <= day and (term.until is None or day < term.until)


def _mentions(text: str, term: data_shapes.EraTerm) -> bool:
    lowered = text.lower()
    return any(word.lower() in lowered for word in term.check_words())
