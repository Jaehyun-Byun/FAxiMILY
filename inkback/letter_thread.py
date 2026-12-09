# (2026-12-08) @Jaehyun-Byun 같은 묶음(thread)으로 주고받은 편지를 쌓아 두는 파일입니다. 자녀 편지, 부모 답장, 그때 뽑은 대화 카드가 out/threads/<묶음>/thread.json에 차례로 남고, 다음 편지의 부모가 이것을 기억합니다.

"""
주고받은 편지 (편지 묶음)

원본은 언제나 파일이다: out/threads/<묶음>/thread.json (data_shapes.History 모양). 기억 DB에는 검색용 사본이 들어간다.
묶음 이름은 주문서(request.json)의 thread다. 비어 있으면 기억하지 않는 한 번짜리 편지다.
팩스 서버(api_generate.py)와 studio는 가족 id를 묶음 이름으로 쓴다 (default_name). 그래서 같은 가족의 팩스는 하나의 대화로 이어진다.
가짜 모드의 답장(예시 답)은 "p01_가짜" 묶음에 따로 쌓아 진짜 묶음을 더럽히지 않는다.

load(thread)              그 묶음의 지난 편지 (없으면 빈 History). run_folder.create가 history.json으로 넣는다
append(thread, exchange)  새로 주고받은 편지를 이어 붙인다 (9단계 편지 기억). 한 묶음에는 한 가족의 편지만 쌓인다
close(thread, ids)        답을 들은 질문, 지킨 약속 카드를 닫는다 (open -> false)
names()                   있는 묶음 이름

터미널에서
    python letter_thread.py list            묶음과 편지 수
    python letter_thread.py show p01        한 묶음의 편지와 대화 카드를 차례로
    python letter_thread.py reset p01       한 묶음을 지운다 (되돌릴 수 없어 묻고 지운다. 기억 DB의 사본도 함께)
"""

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

import config
import data_shapes

FILE = "thread.json"


def check_name(thread: str) -> str:
    """묶음 이름에 쓸 수 있는 글자인지 본다 (폴더 이름이 되므로 경로 밖으로 나가지 않게). 맞으면 그대로 돌려준다."""
    if not re.fullmatch(data_shapes.THREAD_PATTERN, thread):
        raise ValueError(f"묶음 이름 '{thread}'에는 한글, 영문, 숫자, _, -만 쓴다")
    return thread


def folder(thread: str) -> Path:
    if not thread:
        raise ValueError("묶음 이름이 비었다 (한 번짜리 편지는 쌓지 않는다)")
    return config.THREADS_DIR / check_name(thread)


def load(thread: str) -> data_shapes.History:
    """그 묶음의 지난 편지. 묶음 이름이 비었거나 아직 없으면 빈 History."""
    if not thread:
        return data_shapes.History()
    path = folder(thread) / FILE
    if not path.is_file():
        return data_shapes.History(thread=thread)
    return data_shapes.History.model_validate_json(path.read_text(encoding="utf-8"))


def append(
    thread: str, exchange: data_shapes.Exchange, closed: list[str] = (), *, family_id: str = ""
) -> tuple[Path, data_shapes.Exchange]:
    """새 주고받음을 이어 붙이고, 닫힌 카드를 닫는다. (쓴 파일 경로, 실제로 붙은 주고받음)을 돌려준다.

    같은 실행(run_id)이 이미 묶음에 있으면 그 실행을 다시 돌린 것이라(9단계 다시 하기) 그 자리를 고쳐 쓴다.
    이 실행이 지난 편지를 읽은 뒤 다른 실행이 먼저 붙였으면, 번호를 다음 번호로 고쳐 붙인다 (카드 id도 함께).
    family_id를 주면 다른 가족의 묶음에는 붙이지 않는다. 처음 쌓는 묶음이면 그 가족의 묶음이 된다.
    """
    history = load(thread)
    if family_id and history.family_id and history.family_id != family_id:
        raise ValueError(f"묶음 {thread}은(는) 가족 {history.family_id}의 편지 묶음이라 가족 {family_id}의 편지를 붙이지 않는다")
    history.family_id = history.family_id or family_id
    same = next((index for index, old in enumerate(history.exchanges) if exchange.run_id and old.run_id == exchange.run_id), None)
    if same is not None:
        exchange = numbered(exchange, history.exchanges[same].n)
        history.exchanges[same] = exchange
    else:
        exchange = numbered(exchange, len(history.exchanges) + 1)
        history.exchanges.append(exchange)
    return _save(_closed(history, closed)), exchange


def default_name(family_id: str, fake: bool = False) -> str:
    """팩스 서버와 studio가 쓰는 기본 묶음 이름: 가족 id (p01). 가족 하나의 편지가 하나의 대화로 이어진다.

    가짜 모드 답장은 진짜 답장이 아니라 예시 답이라, 진짜 묶음에 섞이지 않게 "p01_가짜" 묶음에 따로 쌓는다.
    """
    return f"{family_id}_가짜" if fake else family_id


def card_id(n: int, index: int) -> str:
    """대화 카드 id: n번째 주고받음의 index번째 카드 -> "t02_3"."""
    return f"t{n:02d}_{index}"


def numbered(exchange: data_shapes.Exchange, n: int) -> data_shapes.Exchange:
    """주고받음의 번호를 n으로 바꾼 사본 (카드의 id와 번호도 함께). 번호가 같으면 그대로 돌려준다."""
    if exchange.n == n:
        return exchange
    cards = [card.model_copy(update={"id": card_id(n, index), "n": n}) for index, card in enumerate(exchange.cards, 1)]
    return exchange.model_copy(update={"n": n, "cards": cards})


def close(thread: str, ids: list[str]) -> Path:
    return _save(_closed(load(thread), ids))


def names() -> list[str]:
    if not config.THREADS_DIR.is_dir():
        return []
    return sorted(path.parent.name for path in config.THREADS_DIR.glob(f"*/{FILE}"))


def remove(thread: str) -> None:
    """묶음 폴더를 지운다. 되돌릴 수 없다."""
    path = folder(thread)
    if path.is_dir():
        shutil.rmtree(path)


def _closed(history: data_shapes.History, ids) -> data_shapes.History:
    ids = set(ids)
    for exchange in history.exchanges:
        for card in exchange.cards:
            if card.id in ids:
                card.open = False
    return history


def _save(history: data_shapes.History) -> Path:
    path = folder(history.thread) / FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(history.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n"
    temp = path.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)  # 쓰다가 멈춰도 원래 파일이 깨지지 않게
    return path


def _show(thread: str) -> None:
    history = load(thread)
    if not history.exchanges:
        print(f"{thread}: 주고받은 편지가 없다")
        return
    for exchange in history.exchanges:
        when = exchange.as_of or f"{exchange.parent_age}살"
        print(f"\n===== {exchange.n}번째: {exchange.sent_on}에 보낸 편지 -> {when}의 답장 ({exchange.run_id})")
        print(f"[편지]\n{exchange.letter}\n\n[답장]\n{exchange.reply}")
        if exchange.photo_caption:
            print(f"\n[동봉한 사진] {exchange.photo_caption}")
        for card in exchange.cards:
            mark = " (열림)" if card.open else ""
            print(f"  - [{card.id}] {'자녀' if card.who == 'child' else '부모'} {card.kind}: {card.text}{mark}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="주고받은 편지 묶음을 보고 지운다")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="묶음과 편지 수")
    sub.add_parser("show", help="한 묶음의 편지와 대화 카드").add_argument("thread")
    reset = sub.add_parser("reset", help="한 묶음을 지운다 (되돌릴 수 없다)")
    reset.add_argument("thread")
    reset.add_argument("--yes", action="store_true", help="묻지 않고 지운다")
    args = parser.parse_args(argv)

    if args.command == "list":
        found = names()
        if not found:
            print("편지 묶음이 없다")
        for thread in found:
            history = load(thread)
            last = history.exchanges[-1] if history.exchanges else None
            tail = f", 마지막 {last.sent_on} -> {last.as_of or str(last.parent_age) + '살'}" if last else ""
            family = f" (가족 {history.family_id})" if history.family_id else ""
            print(f"{thread}{family}: 편지 {len(history.exchanges)}번, 열린 카드 {len(history.open_cards())}장{tail}")
    elif args.command == "show":
        _show(args.thread)
    else:
        count = len(load(args.thread).exchanges)
        if not args.yes:
            answer = input(f"묶음 {args.thread}의 편지 {count}번을 지운다. 되돌릴 수 없다. 지울까? (y/N) ")
            if answer.strip().lower() != "y":
                print("지우지 않았다")
                return
        remove(args.thread)
        try:
            import memory_store

            if memory_store.configured():
                memory_store.forget_thread(args.thread)
        except (ImportError, NotImplementedError, RuntimeError) as error:
            print(f"기억 DB의 사본은 지우지 못했다: {error}")
        print(f"묶음 {args.thread}을(를) 지웠다")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
