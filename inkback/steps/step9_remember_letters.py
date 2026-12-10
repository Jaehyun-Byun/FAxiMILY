# (2026-12-08) @Jaehyun-Byun 9단계 편지 기억: 방금 주고받은 편지(자녀 편지와 부모 답장)를 편지 묶음에 이어 붙이고, 다음 편지가 이어 받을 대화 카드를 뽑아 둡니다. 그래서 같은 묶음으로 다시 편지를 쓰면 부모가 앞의 편지를 기억합니다.

"""
9. 편지 기억

하는 일: 이번에 주고받은 편지를 묶음에 쌓고, 대화 카드(질문, 약속, 사실, 마음, 부탁)를 뽑는다
도구:    Claude API (가벼운 모델 config.REMEMBER_MODEL, 구조화 출력 TalkNotes) + 편지 묶음 파일(letter_thread.py) + 기억 DB(있으면)
받는 것: 실행 폴더의 request.json (묶음 이름 thread), history.json (이번 편지 전의 묶음), letter.json (자녀 편지),
         persona.json (답장 시점과 나이), reply.json (부모 답장), photo.json (동봉한 사진의 뒷면 글),
         family.json (부모 이름)
만드는 것: 실행 폴더의 talk.json (이번 주고받음, 닫힌 카드, 어디에 쌓았나)

순서
  1. 대화 카드를 뽑는다. 묶음이 있으면 가벼운 Claude가 규칙(prompting/talk_prompting.txt)대로 4~8장을 뽑고,
     앞에서 열려 있던 카드(아직 답을 듣지 못한 질문, 지키지 않은 약속) 가운데 이번에 매듭지어진 것을 고른다
     묶음이 없는 한 번짜리 편지는 Claude를 부르지 않고 규칙으로 몇 장만 뽑는다 (쌓지 않으므로 돈을 쓰지 않는다)
     가짜 모드도 같은 규칙으로 뽑은 카드를 Claude의 답 대신 쓴다
  2. 카드 id를 "t02_3"(두 번째 주고받음의 세 번째 카드)처럼 다시 매긴다. 닫힌 카드는 정말 열려 있던 것만 남긴다
  3. 묶음이 있으면 out/threads/<묶음>/thread.json에 이어 붙인다 (원본). 같은 실행을 다시 돌리면 그 자리를 고쳐 쓰고,
     그사이 다른 실행이 먼저 붙였으면 다음 번호로 붙인다. 다른 가족의 묶음에는 붙이지 않는다 (멈추고 알린다)
     기억 DB가 켜져 있으면 검색용 사본도 넣는다. DB가 꺼져 있어도 멈추지 않는다 (다음 3단계가 파일에서 다시 넣는다)
"""

import json
import re
from pathlib import Path

import claude_api
import config
import data_shapes
import letter_thread
import materials_loader
import run_folder

STEP = 9
NAME = "편지 기억"
DOES = "주고받은 편지를 묶음에 쌓고, 다음 편지가 이어 받을 대화 카드를 뽑는다"
TOOL = "Claude API (가벼운 모델) + 편지 묶음 파일"
INPUTS = ("request.json", "family.json", "history.json", "letter.json", "persona.json", "reply.json", "photo.json")
OUTPUT = "talk.json"
PHASE = 5  # 개발 몇 단계에서 만드는지

RULES_FILE = "talk_prompting.txt"
EFFORT = "medium"  # 카드 뽑기는 어렵지 않아 중간 깊이로 둔다
MAX_CARDS = 8
QUESTION = re.compile(r"\?\s*$")
PROMISE = re.compile(r"(보낼게|할게|줄게|쓸게|갈게|약속)")
GREETING = re.compile(r"(안녕|에게$|에게,|보고 싶)")  # 규칙 카드에서 뺄 인사말
AHEAD = re.compile(r"(다음|내일|모레|주말|[월화수목금토일]요일|시험|면접|발표|이사|수술|입원|결혼|여행|졸업|입학|합격)")  # 이어 물을 만한 일

# 결과 예시 (studio의 "예시로 채우기")
EXAMPLE = {
    "thread": "p99",
    "exchange": {
        "n": 1,
        "run_id": "20261208-120000_s01_p99_v5",
        "sent_on": "2026-12-08",
        "as_of": None,
        "parent_age": 25,
        "letter": "엄마, 나 요즘 취업 때문에 잠이 안 와. 엄마는 스물다섯 살 때 뭐가 제일 힘들었어?",
        "reply": "민지야, 잠이 안 온다니 마음이 다 짠허다...",
        "photo_caption": "",
        "cards": [
            {"id": "t01_1", "n": 1, "who": "child", "kind": "사실", "text": "민지는 취업 준비로 잠을 못 잔다", "open": False},
            {"id": "t01_2", "n": 1, "who": "child", "kind": "질문", "text": "민지는 스물다섯에 제일 힘들었던 일을 물었다", "open": False},
            {"id": "t01_3", "n": 1, "who": "parent", "kind": "사실", "text": "선영은 은행 원서에 여섯 번 떨어졌다", "open": False},
            {"id": "t01_4", "n": 1, "who": "parent", "kind": "질문", "text": "선영은 민지가 밥은 챙겨 먹는지 물었다", "open": True},
        ],
    },
    "closed": [],
    "saved_to": "out/threads/p99/thread.json",
    "in_db": False,
}


def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다."""
    request = run_folder.read(run_dir, "request.json")
    family = run_folder.read(run_dir, "family.json")
    history = run_folder.read(run_dir, "history.json")
    letter = run_folder.read(run_dir, "letter.json")
    persona = run_folder.read(run_dir, "persona.json")
    reply = run_folder.read(run_dir, "reply.json")
    photo = run_folder.read(run_dir, "photo.json")
    n = len(history.exchanges) + 1
    child, parent = persona.child_name, given_name(family.parent_name)
    caption = photo.caption if photo.wanted else ""

    by_rule = notes_by_rule(letter.text, reply.body, child, parent)
    if request.thread:
        notes = claude_api.parse(
            model=config.REMEMBER_MODEL,
            system=materials_loader.prompt_text(RULES_FILE),
            user=_ask(history, letter.text, reply.body, caption, child, parent),
            output_format=data_shapes.TalkNotes,
            example=by_rule.model_dump(),  # 가짜 모드: 규칙으로 뽑은 카드
            effort=EFFORT,
        )
    else:
        notes = by_rule  # 쌓지 않는 한 번짜리 편지: Claude를 부르지 않는다

    cards = [
        card.model_copy(update={"id": letter_thread.card_id(n, index), "n": n, "text": card.text.strip()})
        for index, card in enumerate([card for card in notes.cards if card.text.strip()][:MAX_CARDS], 1)
    ]
    open_ids = {card.id for card in history.open_cards()}
    closed = [card_id for card_id in dict.fromkeys(notes.closed) if card_id in open_ids]
    exchange = data_shapes.Exchange(
        n=n,
        run_id=run_dir.name,
        sent_on=request.sent_on,
        as_of=persona.as_of,
        parent_age=persona.parent_age,
        letter=letter.text.strip(),
        reply=reply.body.strip(),
        photo_caption=caption,
        paper=paper_used(run_dir),
        cards=cards,
    )
    saved_to, in_db = "", False
    if request.thread:
        # 그사이 다른 실행이 먼저 붙였으면 번호가 바뀌어 돌아온다 (letter_thread.append)
        path, exchange = letter_thread.append(request.thread, exchange, closed, family_id=family.family_id)
        saved_to = _shown(path)
        in_db = _to_memory_db(request.thread)
    remembered = data_shapes.Remembered(thread=request.thread, exchange=exchange, closed=closed, saved_to=saved_to, in_db=in_db)
    return run_folder.write(run_dir, OUTPUT, remembered)


def paper_used(run_dir: Path) -> str:
    """8단계가 이 답장에 쓴 편지지 이름 (paper.json, 2026-12-10). 8단계를 건너뛰었으면 빈 글자."""
    path = run_dir / "paper.json"
    if not path.is_file():
        return ""
    try:
        return str(json.loads(path.read_text(encoding="utf-8")).get("paper", ""))
    except (OSError, ValueError):
        return ""


def notes_by_rule(letter: str, reply: str, child: str, parent: str) -> data_shapes.TalkNotes:
    """Claude 없이 규칙으로 뽑는 대화 카드 (한 번짜리 편지와 가짜 모드). 편지 문장을 따옴표째 옮긴다.

    자녀 편지에서 사실 두 문장(다음 주, 시험, 면접처럼 다음 편지에서 이어 물을 만한 문장 먼저)과 물음,
    부모 답장에서 물음과 약속("보낼게", "할게")을 한 줄씩. 닫힌 카드는 고르지 않는다.
    자녀의 물음은 답장이 답했다고 보고 닫아 두고, 부모의 물음과 약속은 아직 답을 듣지 못했으니 열어 둔다.
    child와 parent는 Claude가 뽑는 카드와 모양을 맞추려고 받는다 (규칙 카드는 누가 했는지를 who로만 적는다).
    """
    cards: list[data_shapes.TalkCard] = []

    def add(who: str, kind: str, text: str, is_open: bool) -> None:
        text = text.strip()
        if text and len(cards) < MAX_CARDS:
            cards.append(data_shapes.TalkCard(id=f"r{len(cards) + 1}", n=1, who=who, kind=kind, text=f'"{text[:88]}"', open=is_open))

    letter_lines = _sentences(letter)
    facts = [line for line in letter_lines if not QUESTION.search(line) and len(line) >= 10 and not GREETING.search(line)]
    for line in sorted(facts, key=lambda line: not AHEAD.search(line))[:2]:  # 이어 물을 만한 문장이 먼저 (같으면 편지 순서)
        add("child", "사실", line, False)
    for line in [line for line in letter_lines if QUESTION.search(line)][:2]:
        add("child", "질문", line, False)
    reply_lines = _sentences(reply)
    for line in [line for line in reply_lines if QUESTION.search(line)][:2]:
        add("parent", "질문", line, True)
    for line in [line for line in reply_lines if PROMISE.search(line) and not QUESTION.search(line)][:1]:
        add("parent", "약속", line, True)
    if not cards:
        add("child", "사실", letter.strip()[:60], False)
    return data_shapes.TalkNotes(cards=cards, closed=[])


def given_name(full_name: str) -> str:
    """성을 뗀 이름 (세 글자 이름만): 박선영 -> 선영."""
    name = full_name.strip()
    return name[1:] if len(name) == 3 else name


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text) if part.strip()]


def _ask(history: data_shapes.History, letter: str, reply: str, caption: str, child: str, parent: str) -> str:
    """카드를 뽑는 Claude에게 보내는 user 메시지: 이름, 앞의 열린 카드, 이번 편지와 답장."""
    who = {"child": child, "parent": parent}
    opened = [f"- {card.id} ({who[card.who]}의 {card.kind}) {card.text}" for card in history.open_cards()]
    return "\n".join(
        [
            f"[이름] 자녀: {child} / 부모: {parent}",
            "",
            "[앞에서 열려 있던 카드]",
            *(opened or ["없음"]),
            "",
            f"[이번 편지] {child}의 편지",
            letter.strip(),
            "",
            f"[이번 답장] {parent}의 답장",
            reply.strip(),
            *([f'(답장에 사진 한 장을 같이 넣었다. 사진 뒷면: "{caption}")'] if caption else []),
        ]
    )


def _shown(path: Path) -> str:
    """사람이 읽을 경로: inkback 폴더 안이면 그 안의 경로 (out/threads/p01/thread.json)."""
    try:
        return path.relative_to(config.ROOT).as_posix()
    except ValueError:
        return str(path)


def _to_memory_db(thread: str) -> bool:
    """기억 DB가 켜져 있으면 묶음을 검색용으로 넣는다. 꺼져 있거나 실패해도 편지는 멈추지 않는다 (파일이 원본이다)."""
    try:
        import memory_store

        if not memory_store.configured():
            return False
        memory_store.remember(letter_thread.load(thread))
        return True
    except Exception:  # DB 접속, 임베딩 모델 내려받기 실패 등: 다음 3단계가 파일에서 다시 넣는다
        return False
