# (2026-12-04) @Jaehyun-Byun 실행 폴더에 오가는 파일과 재료(가족, 시험 편지)의 모양을 한곳에 정해 둔 파일입니다. 칸이 틀리면 여기서 바로 걸립니다.

"""
파일 모양 사전

재료
  Data_families(demo)/<id>_<이름>/    profile.json + voice.json + memories.json  ->  Family
                                      (있으면) snapshots.json, people.json도 Family에 합친다
                                      (있으면) hindsight.json -> Reflection, raw/index.json -> RawItem (기억 DB에만 들어간다)
  Data_era/                           era_events.json -> EraEvent, era_terms.json -> EraTerm (모든 가족이 같이 쓴다)
                                      era_speech.json -> EraSpeech (그 무렵 또래가 쓰던 말, 지시서 v4)
                                      era_songs.json, era_culture.json -> EraCulture (그 무렵 노래와 방송, 지시서 v5)
  Sample_input_letters/<id>_<제목>.txt  머리말과 본문 (같은 이름의 사진이 있으면 사진 편지)  ->  LetterFile

시간 규칙 (같은 나이 규칙)
  부모 나이는 연도 차이로 센다: 1974년생의 23살은 1997년이다.
  스냅샷의 as_of는 그 나이의 답장 시점이다. 그 부모는 as_of까지 일어난 일만 안다.
  날짜를 다 모르는 일은 정밀도(date_precision)를 붙이고, 그 안에서 가장 그럴듯한 날을 occurred_on에 쓴다.

실행 폴더 (out/runs/<실행 이름>/)
  부르는 쪽(simulate, studio, 서버)이 넣는 것: request.json, family.json, history.json(앞서 주고받은 편지), letter_in.txt 또는 fax_in.*
  엔진이 만드는 것: letter.json -> persona.json -> memories.json -> prompt.txt -> draft.json -> reply.json
                    -> photo.json(사진 부록) -> reply.jpg(손글씨 편지) -> talk.json(편지 기억)
                    reply.jpg와 함께 reply.md, fax_out.tiff도 남고, 사진을 붙이면 photo.jpg도 남는다
  자동 기록: run.json

칸 이름은 서버(services/api)의 family, memory 표와 맞춘다.
  parent_name, parent_birth_date, child_name, child_birth_date, source_date, source_text
"""

from datetime import date, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

import config

Effort = Literal["low", "medium", "high", "xhigh", "max"]
Precision = Literal["day", "month", "season", "year"]  # 날짜를 어디까지 아나: 그날, 그달, 그 계절, 그해
CardKind = Literal["사건", "일상", "사람", "물건", "장소", "노래", "말", "생각", "버릇"]
ChildStage = Literal["태어나기 전", "배 속", "갓 태어남", "자라는 중"]  # 답장 시점에 자녀는 어디쯤 있나


class Shape(BaseModel):
    """모든 모양의 바탕. 모르는 칸이 들어오면 오타로 보고 막는다."""

    model_config = ConfigDict(extra="forbid")


# 한국어 나이 읽기 (서명 "스물세 살의 엄마가"에 쓴다)
_TENS = {1: "열", 2: "스물", 3: "서른", 4: "마흔", 5: "쉰", 6: "예순", 7: "일흔", 8: "여든", 9: "아흔"}
_ONES = {1: "한", 2: "두", 3: "세", 4: "네", 5: "다섯", 6: "여섯", 7: "일곱", 8: "여덟", 9: "아홉"}


def korean_age(age: int) -> str:
    """23 -> "스물세", 20 -> "스무", 30 -> "서른". 1~99살만."""
    if not 1 <= age <= 99:
        raise ValueError(f"나이 {age}는 한국어 나이로 읽지 않는다 (1~99)")
    tens, ones = divmod(age, 10)
    if tens == 0:
        return _ONES[ones]
    if tens == 2 and ones == 0:
        return "스무"
    return _TENS[tens] + (_ONES[ones] if ones else "")


# ---------------- 재료: 가족 (Data_families(demo)/<id>_<이름>/) ----------------


class LifeStage(Shape):
    """나이대별 삶: 그 나이에 어디서 무엇을 하며 지냈나."""

    age_from: int = Field(ge=0, le=130)
    age_to: int = Field(ge=0, le=130)
    place: str = Field(min_length=1)
    doing: str = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self):
        if self.age_from > self.age_to:
            raise ValueError(f"age_from({self.age_from})이 age_to({self.age_to})보다 크다")
        return self


class Phrase(Shape):
    """나이 조건이 붙을 수 있는 한 줄 (말버릇, 성격). from_age 전의 부모에게는 아직 없는 것이다."""

    text: str = Field(min_length=1)
    from_age: int | None = Field(default=None, ge=0, le=130, description="몇 살부터인가. 비우면 언제나")
    note: str = ""  # 나이를 어떻게 정했나 (추정이면 근거)

    def known_at(self, age: int) -> bool:
        return self.from_age is None or self.from_age <= age


class Voice(Shape):
    """말투 (voice.json): 답장의 호칭, 어미, 말버릇, 특징, 예시 문장.

    아래 칸은 기억 DB와 지시서 reply_v2가 쓴다 (reply_v1은 위의 다섯 칸만 쓴다).
      signature   편지 끝 서명. {나이}에 "스물세" 같은 한국어 나이가 들어간다 (서명은 8단계가 붙이므로 지시문과 style에는 넣지 않는다)
      phrases     말버릇. from_age가 있으면 그 나이부터 쓰는 말이다
      style       문체 규칙
      by_stage    답장 시점에 자녀가 어디쯤 있느냐(태어나기 전, 배 속, 갓 태어남, 자라는 중)에 따라 달라지는 태도
      serious_about  특히 진지하게 답하는 고민
    """

    address: str = Field(min_length=1, description='자녀를 부르는 말, 예: "민지야"')
    endings: list[str] = []
    habit: str = ""
    notes: str = ""
    samples: list[str] = []
    signature: str = ""
    phrases: list[Phrase] = []
    style: list[str] = []
    by_stage: dict[ChildStage, str] = {}
    serious_about: list[str] = []

    def sign(self, age: int) -> str:
        """그 나이의 서명. signature가 "{나이} 살의 엄마가"면 23살은 "스물세 살의 엄마가"."""
        return self.signature.replace("{나이}", korean_age(age)) if self.signature else ""


class Card(Shape):
    """기억 카드 한 장 (memories.json의 한 칸).

    처음 네 칸만 있어도 된다 (시험 전용 tests/fixtures/families/p99처럼). 날짜(occurred_on)가 있으면 답장 시점으로 거를 수 있고,
    나머지 칸은 검색과 지시문을 더 자세하게 만든다.
    """

    id: str = Field(min_length=1, description='카드 이름, 예: "m_017"')
    age: int = Field(ge=0, le=130, description="그 일이 있었을 때 부모 나이 (연도 차이)")
    event: str = Field(min_length=1, description="무슨 일이 있었나 (한 줄)")
    feeling: str = ""  # 그때의 감정. 지금 돌아본 생각은 hindsight.json에
    source_date: date | None = None  # 서버 memory 칸과 같은 이름: 언제 남긴 기록인가
    source_text: str = ""  # 서버 memory 칸과 같은 이름: 기록 원문 (raw/의 문장 그대로, 여러 문장이면 줄을 바꾼다)
    occurred_on: date | None = None  # 일어난 날. 날짜를 다 모르면 정밀도 안에서 가장 그럴듯한 날
    date_precision: Precision | None = None
    date_note: str = ""  # 날짜를 어떻게 정했나
    kind: CardKind = "사건"
    detail: str = ""  # 장면이 보이게 한두 문장
    people: list[str] = []  # people.json의 id
    places: list[str] = []
    objects: list[str] = []
    era_events: list[str] = []  # Data_era/era_events.json의 id
    tags: list[str] = []  # 편지 주제와 맞추는 말
    importance: int = Field(default=3, ge=1, le=5)
    visible_to_child: bool = True  # false면 답장에 쓰지 않는다

    @model_validator(mode="after")
    def _check(self):
        if (self.occurred_on is None) != (self.date_precision is None):
            raise ValueError(f"카드 {self.id}: occurred_on과 date_precision은 함께 쓴다")
        return self


class Snapshot(Shape):
    """나이 스냅샷 (snapshots.json의 한 칸): 자녀가 이 나이에 편지를 쓰면, 부모는 as_of 날짜의 자신으로 답한다."""

    age: int = Field(ge=0, le=130)
    as_of: date = Field(description="답장 시점. 이날까지 일어난 일만 안다")
    title: str = Field(min_length=1, description="그 순간 한 줄, 예: 서윤이를 낳고 엿새째")
    home: str = ""
    doing: str = ""
    people_now: str = ""
    child_stage: ChildStage
    child_now: str = ""
    money: str = ""
    on_mind: list[str] = []  # 그때 마음에 걸린 것
    holding_on: list[str] = []  # 그때 버티게 한 것
    days: str = ""  # 그 무렵의 하루
    writing_scene: str = ""  # 이 답장을 어디서 어떻게 쓰나
    listening: list[str] = []
    sources: list[str] = []  # 근거가 된 기억 카드 id


class Role(Shape):
    """사람과의 관계가 바뀌는 때. 예: 남자친구(1998-05) -> 남편(2000-04)."""

    since: date | None = None  # 비우면 처음부터
    role: str = Field(min_length=1)
    to_child: str = ""  # 이 시기에 자녀에게 그 사람을 말할 때


class Person(Shape):
    """사람 (people.json의 한 칸). 답장 시점에 아직 만나지 않은 사람은 그 시절의 부모가 모른다."""

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    relation: str = Field(min_length=1)
    called: str = ""  # 부모가 그 사람을 부르는 말
    to_child: str = ""  # 자녀에게 그 사람을 말할 때: 외할머니, 네 아빠
    # 답장에서 이 사람을 가리키는 이름. 아직 만나지 않은 때의 답장에 나오면 자동 점검과 근거 검증이 잡는다.
    # "한태호", "태호"처럼 이 사람만 가리키는 이름만 넣는다. "사장", "시어머니"처럼 보통 말과 겹치는 호칭은 넣지 않는다
    names: list[str] = []
    first_met: date | None = None  # 처음 안 날. 비우면 태어날 때부터
    first_met_precision: Precision | None = None
    roles: list[Role] = []
    about: str = ""  # 언제나 맞는 설명만. 시기가 있는 일은 기억 카드에

    def known_on(self, day: date) -> bool:
        return self.first_met is None or self.first_met <= day

    def role_on(self, day: date) -> Role | None:
        """그날의 관계. 아직 모르는 사람이면 None."""
        if not self.known_on(day):
            return None
        current = [role for role in self.roles if role.since is None or role.since <= day]
        return current[-1] if current else Role(role=self.relation, to_child=self.to_child)


class Family(Shape):
    """가족 한 쌍: 답장을 쓰는 부모와 편지를 보내는 자녀.

    Data_families(demo)/<id>_<이름>/ 폴더의 파일을 합친 모양이고,
    실행 폴더에는 그 순간의 사본(family.json)으로 들어간다.
    profile.json의 칸과 voice(voice.json), memories(memories.json), snapshots(snapshots.json), people(people.json).
    """

    family_id: str = Field(min_length=1)
    parent_name: str = Field(min_length=1)
    relation: str = Field(min_length=1, description='자녀가 부모를 부르는 말, 예: "엄마"')
    parent_birth_date: date
    parent_birth_precision: Precision = "day"  # 1974년생만 알면 "year" (나이는 연도 차이로 세므로 충분하다)
    death_age: int | None = Field(default=None, ge=0, le=130, description="돌아가셨으면 그때 나이, 살아 계시면 null")
    child_name: str = Field(min_length=1)
    child_relation: str = ""  # 딸, 아들
    child_birth_date: date | None = None
    child_birth_note: str = ""  # 생일을 어떻게 정했나
    hometown: str = ""
    education: str = ""
    looks: str = ""
    traits: list[Phrase] = []  # 성격과 버릇. from_age가 있으면 그 나이부터
    life: list[LifeStage] = []
    voice: Voice
    memories: list[Card] = []
    snapshots: list[Snapshot] = []
    people: list[Person] = []

    @model_validator(mode="after")
    def _check(self):
        if self.child_birth_date and self.child_birth_date <= self.parent_birth_date:
            raise ValueError("자녀 생일이 부모 생일보다 빠르다")
        for name, ids in (
            ("기억 카드", [card.id for card in self.memories]),
            ("사람", [person.id for person in self.people]),
            ("스냅샷 나이", [str(snapshot.age) for snapshot in self.snapshots]),
        ):
            repeated = sorted({one for one in ids if ids.count(one) > 1})
            if repeated:
                raise ValueError(f"{name} id가 겹친다: {', '.join(repeated)}")
        self._check_timeline()
        return self

    def _check_timeline(self) -> None:
        """나이와 날짜가 서로 맞는지, 스냅샷이 그 시점에 아는 카드만 근거로 삼는지 본다."""
        born = self.parent_birth_date.year
        for card in self.memories:
            if card.occurred_on and card.occurred_on.year - born + 1 != card.age:
                raise ValueError(
                    f"카드 {card.id}: {card.occurred_on}이면 {card.occurred_on.year - born + 1}살인데 age가 {card.age}다"
                )
        person_ids = {person.id for person in self.people}
        if person_ids:
            for card in self.memories:
                unknown = [one for one in card.people if one not in person_ids]
                if unknown:
                    raise ValueError(f"카드 {card.id}: people.json에 없는 사람 {', '.join(unknown)}")
        if not self.snapshots:
            return
        undated = [card.id for card in self.memories if card.occurred_on is None]
        if undated:
            raise ValueError(f"스냅샷이 있는 가족은 모든 카드에 날짜(occurred_on)가 있어야 한다: {', '.join(undated)}")
        cards = {card.id: card for card in self.memories}
        for snapshot in self.snapshots:
            if snapshot.as_of.year - born + 1 != snapshot.age:
                raise ValueError(f"스냅샷 {snapshot.age}살: as_of {snapshot.as_of}는 {snapshot.as_of.year - born + 1}살이다")
            for card_id in snapshot.sources:
                card = cards.get(card_id)
                if card is None:
                    raise ValueError(f"스냅샷 {snapshot.age}살: 근거 카드 {card_id}가 없다")
                if card.occurred_on > snapshot.as_of:
                    raise ValueError(
                        f"스냅샷 {snapshot.age}살: 근거 카드 {card_id}({card.occurred_on})는 as_of {snapshot.as_of}보다 뒤의 일이다"
                    )

    def child_age_on(self, day: date) -> int | None:
        """그날 자녀의 만 나이. 자녀 생일을 모르면 None."""
        born = self.child_birth_date
        if born is None:
            return None
        return day.year - born.year - ((day.month, day.day) < (born.month, born.day))

    def snapshot_at(self, age: int) -> Snapshot | None:
        """그 나이의 스냅샷. 없으면 None."""
        return next((snapshot for snapshot in self.snapshots if snapshot.age == age), None)

    def cards_known(self, *, as_of: date | None, parent_age: int) -> list[Card]:
        """답장 시점의 부모가 아는 카드. as_of가 있으면 그날까지 일어난 카드, 없으면 그 나이까지의 카드.

        자녀에게 보이지 않게 한 카드(visible_to_child false)는 뺀다.
        """
        if as_of is None:
            known = [card for card in self.memories if card.age <= parent_age]
        else:
            known = [card for card in self.memories if card.occurred_on is not None and card.occurred_on <= as_of]
        return [card for card in known if card.visible_to_child]

    def people_known(self, day: date) -> list[Person]:
        """그날 부모가 아는 사람."""
        return [person for person in self.people if person.known_on(day)]


# ---------------- 재료: 시험 편지 (Sample_input_letters/<id>_<제목>.txt) ----------------


class LetterFile(Shape):
    """시험 편지 한 통. 같은 이름의 사진이 있으면 사진 편지가 되고, 본문은 정답 글이 된다."""

    letter_id: str = Field(min_length=1, description='파일 이름 앞부분, 예: "s01"')
    title: str = ""
    family_id: str = Field(min_length=1)
    child_age: int = Field(ge=1, le=130)
    avoid: list[str] = []  # 답장에 나오면 안 되는 말 (그 시절에 없던 말)
    text: str = ""
    photo: Path | None = None

    @model_validator(mode="after")
    def _check(self):
        if not self.text and self.photo is None:
            raise ValueError("본문도 사진도 없다")
        return self


# ---------------- 재료: 시대 자료 (Data_era/), 모든 가족이 같이 쓴다 ----------------


class EraEvent(Shape):
    """실제로 일어난 시대 사건 (era_events.json의 한 칸). 답장 시점 뒤의 사건은 그 시절의 부모가 모른다."""

    id: str = Field(min_length=1, description='예: "imf_bailout"')
    occurred_on: date
    date_precision: Precision
    title: str = Field(min_length=1)
    detail: str = ""
    kind: str = "사회"
    tags: list[str] = []
    source: str = ""  # 날짜를 확인한 자료, 예: "위키백과 '1987년'" (2026-12-08부터 더한 사건에 있다)
    url: str = ""


CultureKind = Literal["노래", "라디오", "드라마", "예능", "만화", "영화", "물건", "장소", "서비스", "놀이"]


class EraCulture(Shape):
    """그 시절의 노래, 방송, 영화, 유행한 물건과 장소 (era_songs.json, era_culture.json의 한 칸).

    지시서 v5의 [그 무렵 노래와 방송]에 들어간다. 언제 넣을지는 종류마다 다르다 (answer_moment.culture()).
      노래   since = 가요 순위에서 처음 1위를 한 날. 그 뒤 1년까지 "요즘 1위 노래"
      영화   since = 개봉일. 그 뒤 1년까지
      만화   until이 없으면 처음 방송하고 2년까지
      라디오, 드라마, 예능  since~until에 방송 중이면 (드라마와 예능은 끝나고 반년까지). until이 없으면 아직 방송 중
      물건, 장소, 서비스, 놀이  나온 지 10년 안이고 until 전이면
    같은 라디오 프로그램의 진행자가 바뀌면 진행자마다 한 칸이다 (별이 빛나는 밤에: 이문세, 이적, 이휘재).
    날짜를 다 모르면 정밀도를 붙이고, since는 그 달이나 해의 첫날, until은 마지막 날로 적는다.
    """

    name: str = Field(min_length=1, description='노래 제목이나 프로그램, 물건 이름, 예: "별이 빛나는 밤에"')
    by: str = ""  # 가수, 진행자, 방송사, 만든 회사. 예: "이문세", "MBC", "삼성전자"
    kind: CultureKind
    since: date
    since_precision: Precision
    until: date | None = None  # 끝난 날 (그날까지 방송했다). 비우면 아직 이어지거나 끝을 모른다
    detail: str = ""  # 지시문에 함께 들어가는 한 줄, 예: "MBC 라디오 밤 10시", "KBS 가요톱10 1위 5주, 골든컵"
    importance: int = Field(default=3, ge=1, le=5)  # 많을 때 먼저 고르는 순서
    note: str = ""  # 날짜를 어떻게 정했나. 지시문에는 넣지 않는다
    source: str = Field(min_length=1, description="자료 이름, 예: \"위키백과 '가요톱10' 역대 1위 목록\"")
    url: str = ""

    @model_validator(mode="after")
    def _check(self):
        if self.until and self.until < self.since:
            raise ValueError(f"{self.name}: until({self.until})이 since({self.since})보다 앞이다")
        return self


class EraTerm(Shape):
    """시대 말과 물건 (era_terms.json의 한 칸): 언제부터 있었고(since), 언제부터 흔했나(common_from)."""

    term: str = Field(min_length=1)
    aliases: list[str] = []
    kind: str = Field(min_length=1, description="기기, 서비스, 제도, 장소, 노래, 유행어")
    since: date
    since_precision: Precision
    common_from: date | None = None
    until: date | None = None  # 거의 쓰지 않게 된 때
    note: str = ""  # 지금 돌아본 설명이라 뒤의 일이 섞일 수 있다. 지시문에는 넣지 않는다
    instead: str = ""  # 그 전에는 무엇을 썼나 (쉼표로 여럿)
    # 보통 말과 겹쳐서 글에서 찾지 않는 이름. 예: 스타크래프트의 "스타"는 "스타일"에도 있다.
    # 자동 점검용이라 기억 DB에는 넣지 않는다
    plain: list[str] = []

    def words(self) -> list[str]:
        return [self.term, *self.aliases]

    def check_words(self) -> list[str]:
        """글에서 찾을 이름. 노래 제목('언젠가는', '난 알아요')은 보통 말과 겹쳐서 찾지 않는다."""
        if self.kind == "노래":
            return []
        return [word for word in self.words() if word not in self.plain]


class EraSpeech(Shape):
    """그 무렵 또래가 쓰던 말 (era_speech.json의 한 칸). 지시서 v4의 [그 무렵 또래 말]에 들어간다.

    since는 그 말이 처음 쓰인 날이 아니라, 쓰였다는 것을 확인한 자료가 나온 날이다
    (그해 신문의 유행어 정리 같은 그때의 자료). 실제보다 늦게 잡히지만, 앞서 쓰는 것보다 낫다.
    날짜가 없는 회고 자료에서 온 말은 since_note에 어떻게 잡았는지 적는다.
    era_terms.json의 말과 달리 글에서 찾지 않는다 ("넘", "번개"는 보통 말과 겹친다).
    """

    text: str = Field(min_length=1, description='예: "방가방가"')
    means: str = Field(min_length=1, description="뜻")
    kind: str = Field(min_length=1, description="유행어, PC통신 말, 인터넷 말, 삐삐 숫자, 이모티콘")
    since: date
    since_note: str = ""  # since를 자료 날짜가 아닌 추정으로 잡았으면 그 까닭
    until: date | None = None  # 거의 쓰지 않게 된 때
    who: str = ""  # 누가 쓰던 말인가
    how: str = ""  # 편지에서 어떻게 쓰나
    source: str = Field(min_length=1, description="자료 이름과 날짜")
    url: str = ""


# ---------------- 재료: 기억 DB에만 들어가는 것 (답장 지시문에는 넣지 않는다) ----------------


class Reflection(Shape):
    """지금 돌아본 생각 (hindsight.json의 한 칸). 그 시절의 부모는 모르는 생각이라 답장에 쓰지 않는다."""

    id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    about_age_from: int | None = None
    about_age_to: int | None = None
    source_text: str = ""


class RawItem(Shape):
    """원문 한 건 (raw/index.json의 한 칸). 파일(raw/<file>)은 받은 그대로, 오타까지 둔다."""

    id: str = Field(min_length=1)
    file: str = Field(min_length=1)
    kind: str = Field(min_length=1, description="페르소나 문서, 인터뷰, 일기, 사진 설명")
    title: str = ""
    collected_on: date | None = None
    note: str = ""


# ---------------- 실행 폴더: 부르는 쪽이 넣는 것 ----------------


class Settings(Shape):
    """실행마다 고르는 손잡이. 비워 두면 config(.env)의 기본값을 쓴다."""

    reply_prompt: str = Field(default_factory=lambda: config.PROMPT_TEMPLATE, description="prompting/ 안의 답장 지시서 (reply_*.txt)")
    effort: Effort = Field(
        default_factory=lambda: config.GENERATE_EFFORT, validate_default=True, description="답장을 쓸 때 생각 깊이"
    )
    fake: bool = Field(default=False, description="가짜 모드: Claude 대신 정해 둔 예시 답을 쓴다 (API 키, 비용 없이 흐름 시험)")
    # 그 시절 사진을 편지에 붙이나 (지시서 v5). auto는 가끔(편지 몇 통에 한 번), always는 늘, never는 붙이지 않는다
    photo: Literal["auto", "always", "never"] = Field(default_factory=lambda: config.PHOTO_MODE, validate_default=True)


# 편지 묶음 이름은 폴더 이름(out/threads/<묶음>)이 되므로 한글, 영문, 숫자, _, -만 쓴다 (경로 밖으로 나가지 않게)
THREAD_PATTERN = r"^[0-9A-Za-z가-힣_-]*$"


class Request(Shape):
    """request.json (주문서): 어느 가족의 몇 살 자녀가, 언제, 어떤 설정으로 답장을 받나."""

    family_id: str = Field(default_factory=lambda: config.DEFAULT_FAMILY_ID, min_length=1)
    child_age: int = Field(default_factory=lambda: config.DEFAULT_CHILD_AGE, ge=1, le=130)
    sent_on: date = Field(default_factory=date.today, description="자녀가 편지를 보낸 날")
    source: Literal["studio", "sim", "fax", "test"] = "studio"
    letter_id: str = ""  # 시험 편지에서 왔으면 "s01", 팩스면 "fax17" 같은 이름
    avoid: list[str] = []  # 답장에 나오면 안 되는 말. 엔진은 보지 않고 자동 점검(reply_checks.py)만 쓴다
    settings: Settings = Field(default_factory=Settings)
    # 편지 묶음 이름 (지시서 v5). 같은 이름으로 보낸 편지는 이어지는 대화가 되고, 부모는 앞의 편지를 기억한다.
    # 비우면 한 번만 주고받는 편지다 (기억하지 않는다). 팩스 서버는 가족 id를 쓴다
    thread: str = Field(default="", pattern=THREAD_PATTERN)
    # 편지 끝에 자녀가 적은 날 ("2028년 3월 5일 서윤이가"). 있으면 자녀 나이(child_age)를 이 날로 센다 (2026-12-10, run_engine)
    written_on: date | None = None
    # 이 묶음 기록 밖에서 이미 주고받은 편지 수 (임시 데모 세팅: 기본 5로 두어 라포가 형성된 상태로 답장)
    known: int = Field(default=5, ge=0, le=50)


TalkKind = Literal["질문", "약속", "사실", "마음", "부탁"]


class TalkCard(Shape):
    """대화 카드: 주고받은 편지에서 뽑은 한 줄 (9단계 편지 기억이 만든다). 다음 답장이 앞의 편지를 이어 받게 한다.

    who가 child면 자녀 편지에서, parent면 부모 답장에서 나온 말이다.
    open은 아직 답을 듣지 못한 질문이나 아직 지키지 않은 약속이다. 다음 편지에서 답을 들으면 9단계가 닫는다.
    """

    id: str = Field(min_length=1, description='"t02_3": 두 번째로 주고받은 편지의 세 번째 카드')
    n: int = Field(ge=1, description="몇 번째로 주고받은 편지에서 나왔나")
    who: Literal["child", "parent"] = Field(description="누가 쓴 말인가. child는 자녀 편지, parent는 부모 답장")
    kind: TalkKind = Field(description="질문, 약속, 사실(편지에 적힌 그 사람의 일), 마음, 부탁")
    text: str = Field(min_length=1, description="한 줄, 예: 지은이는 다음 주에 면접을 본다")
    open: bool = Field(default=False, description="아직 답을 듣지 못한 질문이나 지키지 않은 약속이면 true")


class TalkNotes(Shape):
    """편지 기억 단계에서 가벼운 Claude가 이 모양으로 답한다: 새 대화 카드와, 이번 편지로 닫힌 카드."""

    cards: list[TalkCard] = Field(description="이번에 주고받은 편지에서 뽑은 대화 카드 4~8장")
    closed: list[str] = Field(description="앞의 열린 카드 가운데 이번 자녀 편지가 답했거나 지킨 카드 id")


class Exchange(Shape):
    """주고받은 편지 한 번: 자녀 편지와 부모 답장, 그때 뽑은 대화 카드."""

    n: int = Field(ge=1)
    run_id: str = ""
    sent_on: date  # 자녀가 편지를 보낸 날 (지금의 날짜)
    as_of: date | None = None  # 답장을 쓴 부모의 날짜 (그 시절의 날짜)
    parent_age: int
    letter: str = Field(min_length=1)  # 자녀 편지 글
    reply: str = Field(min_length=1)  # 답장 본문 (서명 빼고)
    photo_caption: str = ""  # 사진을 붙였으면 그 한 줄
    paper: str = ""  # 이 답장을 쓴 편지지 이름 (2026-12-10, "1990s_1"이나 "1990s_man"). 다음 답장이 이어 쓸지 가린다
    cards: list[TalkCard] = []


class History(Shape):
    """history.json: 이번 편지 전에 같은 묶음(thread)으로 주고받은 편지. 부르는 쪽이 넣는다 (run_folder.create).

    exchanges가 비면 처음 받는 편지다. thread가 비면 기억하지 않는 한 번짜리 편지다.
    원본은 out/threads/<thread>/thread.json이고 (letter_thread.py), 기억 DB에는 검색용 사본이 들어간다.
    """

    thread: str = ""
    family_id: str = ""  # 이 묶음의 가족. 처음 쌓을 때 정해지고, 다른 가족의 편지는 이 묶음에 들어가지 않는다
    exchanges: list[Exchange] = []

    def open_cards(self) -> list[TalkCard]:
        return [card for exchange in self.exchanges for card in exchange.cards if card.open]

    def known_at(self, *, as_of: date | None = None, parent_age: int | None = None) -> "History":
        """답장 시점(as_of 또는 parent_age)까지 주고받은 편지만 남긴다. 그 뒤 시점의 편지/대화 카드는 제외한다."""
        kept = []
        for exchange in self.exchanges:
            if parent_age is not None and exchange.parent_age > parent_age:
                continue
            if as_of is not None and exchange.as_of is not None and exchange.as_of > as_of:
                continue
            kept.append(exchange)
        return self.model_copy(update={"exchanges": kept})


# ---------------- 실행 폴더: 엔진이 만드는 것 ----------------


class Letter(Shape):
    """letter.json: 자녀 편지를 글자로 옮긴 것."""

    text: str = Field(min_length=1)
    method: Literal["typed", "ocr"] = "typed"  # 글로 받았나, 사진에서 읽었나
    unclear: list[str] = []  # 사진에서 읽기 어려웠던 곳 (글로 받은 편지는 비어 있다)


class Persona(Shape):
    """persona.json: 몇 년도, 몇 살의 부모가 답장을 쓰나."""

    family_id: str
    child_name: str
    child_age: int
    parent_age: int
    year: int
    mode: Literal["기억", "가정"]  # 가정: 자녀 나이가 부모가 산 나이를 넘어, 살아 있었다면을 그린다
    as_of: date | None = None  # 답장 시점: 이날까지 일어난 일만 안다. 그 나이의 스냅샷이 없으면 비우고 그해 전체로 본다
    moment: str = ""  # 그 순간 한 줄 (스냅샷의 title)


class FoundCard(Card):
    """기억 검색이 고른 카드. 편지와 얼마나 비슷한지(score)가 붙는다."""

    score: float | None = None


class FoundTalk(Shape):
    """기억 검색이 고른 대화 카드 (지시서 v5). 앞의 편지에서 이번 편지와 닿는 말."""

    id: str
    n: int  # 몇 번째로 주고받은 편지에서 나왔나
    who: Literal["child", "parent"]
    kind: str
    text: str
    open: bool = False
    score: float | None = None


class Memories(Shape):
    """memories.json: 이번 답장에 꺼낼 기억 카드와, 앞의 편지에서 이어 받을 대화 카드."""

    method: str = ""  # 어떻게 골랐나, 예: "나이 23~27, 비슷한 순 5장"
    top_k: list[FoundCard] = []
    talk: list[FoundTalk] = []  # 이어지는 편지일 때만 (history.json에 앞의 편지가 있을 때)
    talk_method: str = ""


class Draft(Shape):
    """답장 초안. 이 모양을 벗어난 답은 API가 막는다."""

    body: str = Field(description="편지 본문. 머리말, 서명, P.S. 제외")
    ps: str = Field(default="", description="P.S. 질문 한 문장. 지시문의 [출력 형식]에 ps가 없으면(v4) 빈 글자")
    cited: list[str] = Field(description="본문에서 꺼낸 기억 카드 id 목록")
    photo_caption: str = Field(default="", description="동봉한 사진 뒷면에 쓴 한 줄. 지시문이 사진을 붙이라고 할 때만, 아니면 빈 글자")
    photo_scene: str = Field(
        default="", description="동봉한 사진에 찍힌 장면 (어디서, 무엇을 입고, 무엇을 하는지). 지시문이 사진을 붙이라고 할 때만, 아니면 빈 글자"
    )


class Problem(Shape):
    """근거 검증(6단계)이 초안에서 찾은 문제 하나. 가벼운 Claude가 이 모양으로 답한다."""

    kind: Literal["근거 없음", "앞날", "시대에 없던 말", "모르는 사람", "해석 빠짐"] = Field(description="문제의 종류")
    quote: str = Field(description="초안의 본문이나 P.S.에서 문제가 된 문장. 글자 하나 바꾸지 않고 그대로")
    why: str = Field(description="무엇이 왜 문제인가 한 줄")
    fix: str = Field(description="quote 자리에 넣을 문장. 지워야 하면 빈 글자")


class Verdict(Shape):
    """근거 검증의 Claude 답: 찾은 문제 목록과, 고친 뒤의 본문이 꺼낸 기억 카드."""

    problems: list[Problem] = Field(description="찾은 문제. 없으면 빈 목록")
    cited: list[str] = Field(description="고친 뒤의 본문이 실제로 꺼낸 기억 카드 id")


class Fix(Shape):
    """근거 검증이 고친 문장 하나 (reply.json에 남는다)."""

    before: str = Field(min_length=1, description="초안의 문장")
    after: str = ""  # 고친 문장. 비면 지웠다
    why: str = ""  # 문제의 종류와 까닭


class Reply(Draft):
    """reply.json: 근거 검증을 거친 답장. 초안에서 무엇을 왜 고쳤는지 함께 남는다."""

    removed: list[str] = Field(default=[], description="지운 문장 (fixes 가운데 after가 빈 것)")
    fixes: list[Fix] = Field(default=[], description="고치거나 지운 문장과 까닭")
    warnings: list[str] = Field(default=[], description="찾았지만 저절로 고치지 못한 것. 사람이 읽고 고친다")


class Photo(Shape):
    """photo.json: 편지에 붙이는 그 시절 사진 (7단계 사진 부록). 답장이 사진을 붙이지 않으면 wanted가 false다."""

    wanted: bool = False
    caption: str = ""  # 사진 뒷면의 한 줄 (답장의 photo_caption)
    date_stamp: str = ""  # 사진 귀퉁이의 날짜 도장, 예: "'97 9 9"
    prompt: str = ""  # 이미지 모델에 보낸 글 (장면, 시대, 사람 모습)
    file: str = ""  # 만든 사진 파일 이름 (photo.jpg)
    made_by: str = ""  # 어떻게 만들었나, 예: "gemini-nano-banana-2.1", "대역 (사진 자리)"


class Remembered(Shape):
    """talk.json: 9단계 편지 기억이 남긴 이번 주고받음. 편지 묶음(thread)에 이어 붙고 기억 DB에도 들어간다."""

    thread: str = ""  # 비면 기억하지 않았다 (한 번짜리 편지)
    exchange: Exchange
    closed: list[str] = []  # 이번 편지로 닫힌 앞의 카드 id
    saved_to: str = ""  # 이어 붙인 파일, 예: out/threads/p01/thread.json
    in_db: bool = False  # 기억 DB에도 넣었나


# ---------------- 실행 폴더: 자동 기록 ----------------


class Call(Shape):
    """Claude 호출 한 번: 실제로 답한 모델과 토큰 수."""

    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0


class StepLog(Shape):
    """단계 하나의 마지막 실행 결과."""

    name: str
    status: Literal["done", "not_built", "missing_input", "error"]
    message: str = ""
    output: str = ""  # 만든 파일 이름 (대역은 OUTPUT과 다른 파일을 만들 수 있다)
    stand_in: bool = False  # 아직 없는 단계 대신 대역이 돌았나
    seconds: float = 0
    at: datetime
    calls: list[Call] = []


class RunLog(Shape):
    """run.json: 엔진이 자동으로 남기는 실행 기록. 단계 번호마다 마지막 결과가 남는다."""

    run_id: str
    created_at: datetime
    steps: dict[str, StepLog] = {}


# 실행 폴더의 파일 이름과 모양. 여기 없는 파일(prompt.txt, letter.png 등)은 모양 검사를 하지 않는다.
RUN_FILES: dict[str, type[Shape]] = {
    "request.json": Request,
    "family.json": Family,
    "history.json": History,
    "letter.json": Letter,
    "persona.json": Persona,
    "memories.json": Memories,
    "draft.json": Draft,
    "reply.json": Reply,
    "photo.json": Photo,
    "talk.json": Remembered,
    "run.json": RunLog,
}

# 부르는 쪽이 실행을 만들 때 넣는 파일. "a|b"는 둘 중 하나.
CALLER_FILES = ("request.json", "family.json", "history.json", "letter_in.txt|fax_in.*")

# 사진 편지(fax_in.*)로 받는 파일 종류. 서버 팩스는 PDF나 TIFF로 들어온다.
FAX_SUFFIXES = (".jpg", ".jpeg", ".png", ".pdf", ".tif", ".tiff")


# ---------------- 오류를 사람 말로 ----------------

_MESSAGES = {
    "missing": "칸이 없다",
    "extra_forbidden": "모르는 칸이다 (오타인지 보고, 새 칸이면 data_shapes.py에 먼저 넣는다)",
    "string_type": "글자여야 한다",
    "string_too_short": "비어 있으면 안 된다",
    "int_type": "정수여야 한다",
    "int_parsing": "정수여야 한다",
    "int_from_float": "정수여야 한다",
    "float_parsing": "숫자여야 한다",
    "bool_parsing": "true나 false여야 한다",
    "list_type": "목록 [...]이어야 한다",
    "dict_type": "{...} 묶음이어야 한다",
    "model_type": "{...} 묶음이어야 한다",
    "date_from_datetime_parsing": "날짜(YYYY-MM-DD)여야 한다",
    "date_parsing": "날짜(YYYY-MM-DD)여야 한다",
    "date_type": "날짜(YYYY-MM-DD)여야 한다",
    "datetime_parsing": "날짜와 시각이어야 한다",
    "json_invalid": "JSON 형식이 틀렸다 (쉼표, 따옴표, 괄호를 본다)",
    "greater_than_equal": "값이 너무 작다",
    "less_than_equal": "값이 너무 크다",
}


def explain(name: str, error: ValidationError) -> str:
    """pydantic 오류를 사람이 바로 고칠 수 있는 한국어 문장으로 바꾼다."""
    lines = [f"{name}의 모양이 틀렸다."]
    for item in error.errors():
        where = ".".join(str(part) for part in item["loc"]) or "전체"
        kind = item["type"]
        if kind == "literal_error":
            text = f"{item['ctx']['expected']} 중 하나여야 한다"
        elif kind == "value_error":
            text = str(item["ctx"]["error"])
        else:
            text = _MESSAGES.get(kind, item["msg"])
        lines.append(f"- {where}: {text}")
    return "\n".join(lines)
