# (2026-11-29) @Jaehyun-Byun 3단계 기억 검색: 답장 시점까지의 기억 카드 중에서 편지와 비슷한 카드 5장을 기억 DB(PostgreSQL + pgvector)에서 찾는다. 기억 DB가 설정되지 않은 컴퓨터에서는 대역이 그 시점까지의 최근 카드를 넘깁니다.

"""
3. 기억 검색

하는 일: 답장 시점까지의 기억 카드 중에서 편지와 비슷한 카드 5장을 찾는다
도구:    bge-m3 임베딩 + pgvector (기억 DB, memory_store.py)
받는 것: 실행 폴더의 family.json (기억 카드), letter.json (편지 글), persona.json (부모 나이, 답장 시점),
         history.json (같은 묶음으로 앞서 주고받은 편지와 대화 카드)
만드는 것: 실행 폴더의 memories.json

찾는 법 (memory_store.search)
  1. 거르기:    답장 시점(persona.as_of)까지 일어난 카드만 남긴다. 그 뒤의 일은 그 시절의 부모가 모른다
                (as_of가 비어 있으면 그 나이까지의 카드)
  2. 가까운 순: 편지 글을 bge-m3로 1024차원 벡터로 바꾸고, pgvector가 코사인 거리가 가까운 카드 20장을 고른다
  3. 다시 매기기: 비슷함 0.75 + 중요도 0.15 + 최근 0.10으로 점수를 매겨 5장을 넘긴다

이어지는 편지 (지시서 v5): 앞의 편지에서 뽑은 대화 카드(9단계 편지 기억)도 함께 고른다 (memories.json의 talk)
  1. 열린 카드:   아직 답을 듣지 못한 질문과 지키지 않은 약속은 언제나 넣는다
  2. 비슷한 카드: 기억 DB가 있으면 이번 편지와 비슷한 대화 카드(같은 bge-m3 임베딩), 없으면 바로 앞 편지의 카드
  모두 합쳐 10장까지. 처음 받은 편지(history.json이 비었다)면 talk는 비어 있다

대역:    .env에 기억 DB 주소(INKBACK_MEMORY_DB)가 없으면 답장 시점까지의 카드를 최근 것부터 12장 넘긴다 (테스트도 이 길로 간다)
         주소가 있는데 접속이 안 되거나 DB가 파일과 다르면 대역으로 넘어가지 않고, 무엇을 하라고 알리며 멈춘다
"""

from datetime import date
from pathlib import Path

import data_shapes
import memory_store
import run_folder

STEP = 3
NAME = "기억 검색"
DOES = "답장 시점까지의 기억 카드 중에서 편지와 비슷한 카드 5장을 찾는다"
TOOL = "bge-m3 임베딩 + pgvector (기억 DB)"
INPUTS = ("family.json", "letter.json", "persona.json", "history.json")
OUTPUT = "memories.json"
PHASE = 2  # 개발 몇 단계에서 만드는지
STAND_IN_LIMIT = 12  # 대역이 넘기는 카드 수
TALK_LIMIT = 10  # 넘기는 대화 카드 수
TALK_SIMILAR = 6  # 기억 DB에서 이번 편지와 비슷한 대화 카드를 몇 장 찾나

# 아직 없는 단계를 대신할 결과 예시 (studio의 "예시로 채우기"). 시험 전용 tests/fixtures/families/p99_박선영의 카드다
EXAMPLE = {
    "method": "예시 (나이 23~27 카드 중 편지와 비슷한 순)",
    "top_k": [
        {"id": "m_017", "age": 25, "event": "은행 원서 6번 탈락", "feeling": "막막함", "score": 0.82},
        {"id": "m_021", "age": 25, "event": "면접 날 비가 와서 구두가 다 젖음", "feeling": "서러움", "score": 0.74},
        {"id": "m_009", "age": 23, "event": "대학 동기 은정과 매일 밤 공중전화로 통화", "feeling": "든든함", "score": 0.61},
    ],
}


def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다.

    기억 DB 주소가 없으면 memory_store.NotConfigured(NotImplementedError의 한 종류)가 나서 대역으로 넘어간다.
    """
    family = run_folder.read(run_dir, "family.json")
    letter = run_folder.read(run_dir, "letter.json")
    persona = run_folder.read(run_dir, "persona.json")
    history = run_folder.read(run_dir, "history.json")
    # family를 넘기면 DB의 카드가 이 실행의 가족 사본과 같은지 먼저 본다 (다르면 sync하라고 멈춘다)
    result = memory_store.search(family.family_id, persona.parent_age, letter.text, as_of=persona.as_of, family=family)
    cards = {card.id: card for card in family.memories}
    top_k = [data_shapes.FoundCard(**cards[item["id"]].model_dump(), score=item["score"]) for item in result["found"]]
    cutoff = f"{result['as_of']}까지" if result["as_of"] else f"{persona.parent_age}살까지"
    memories = data_shapes.Memories(
        method=(
            f"기억 DB (pgvector, {result['model']}): {cutoff} 아는 카드 {result['known']}장 중 편지와 비슷한 {len(top_k)}장 "
            f"(비슷함 {memory_store.WEIGHTS['similar']} + 중요도 {memory_store.WEIGHTS['important']} "
            f"+ 최근 {memory_store.WEIGHTS['recent']})"
        ),
        top_k=top_k,
    )
    known_history = history.known_at(as_of=persona.as_of, parent_age=persona.parent_age)
    allowed_talk_ids = [card.id for exchange in known_history.exchanges for card in exchange.cards]
    found_talk = (
        memory_store.search_talk(history, letter.text, TALK_SIMILAR, allowed_card_ids=allowed_talk_ids)
        if allowed_talk_ids
        else []
    )
    talk, talk_method = talk_cards(known_history, found_talk)
    memories = memories.model_copy(update={"talk": talk, "talk_method": talk_method})
    return run_folder.write(run_dir, OUTPUT, memories)


def stand_in(run_dir: Path) -> Path:
    """기억 DB 없이: 답장 시점까지의 카드를 최근 것부터 12장 넘긴다

    .env에 기억 DB 주소가 없을 때(테스트, Docker가 없는 컴퓨터) run 대신 돈다.
    답장 시점 뒤의 카드는 그 시절의 부모가 모르는 일이라 뺀다. 편지 내용은 보지 않는다.
    """
    family = run_folder.read(run_dir, "family.json")
    persona = run_folder.read(run_dir, "persona.json")
    history = run_folder.read(run_dir, "history.json").known_at(as_of=persona.as_of, parent_age=persona.parent_age)
    known = family.cards_known(as_of=persona.as_of, parent_age=persona.parent_age)
    newest_first = sorted(known, key=lambda card: (card.age, card.occurred_on or date.min), reverse=True)
    cards = newest_first[:STAND_IN_LIMIT]
    cutoff = f"{persona.as_of}까지" if persona.as_of else f"{persona.parent_age}살까지"
    memories = data_shapes.Memories(
        method=f"대역: {cutoff}의 카드 {len(known)}장 중 최근 {len(cards)}장 (기억 DB 없이, 편지와 무관)",
        top_k=[card.model_dump() for card in cards],
    )
    talk, talk_method = talk_cards(history, None)
    memories = memories.model_copy(update={"talk": talk, "talk_method": talk_method})
    return run_folder.write(run_dir, OUTPUT, memories)


def talk_cards(history: data_shapes.History, found: list[dict] | None) -> tuple[list[data_shapes.FoundTalk], str]:
    """앞의 편지에서 이어 받을 대화 카드와 고른 방법 한 줄. 열린 카드가 먼저, 그다음 비슷한 카드(found).

    found는 기억 DB가 찾은 [{"id", "score"}]다. None이면(기억 DB가 없으면) 바로 앞 편지의 카드를 쓴다.
    """
    if not history.exchanges:
        return [], ""
    every = {card.id: card for exchange in history.exchanges for card in exchange.cards}
    chosen: dict[str, tuple[data_shapes.TalkCard, float | None]] = {card.id: (card, None) for card in history.open_cards()}
    if found is None:
        extra, how = [(card, None) for card in history.exchanges[-1].cards], "바로 앞 편지의 카드"
    else:
        extra, how = [(every[item["id"]], item["score"]) for item in found if item["id"] in every], "이번 편지와 비슷한 카드 (기억 DB)"
    for card, score in extra:
        chosen.setdefault(card.id, (card, score))
    talk = [data_shapes.FoundTalk(**card.model_dump(), score=score) for card, score in list(chosen.values())[:TALK_LIMIT]]
    method = f"앞의 편지 {len(history.exchanges)}번에서 뽑은 카드 {len(every)}장 중 열린 카드 {len(history.open_cards())}장과 {how}"
    return talk, method
