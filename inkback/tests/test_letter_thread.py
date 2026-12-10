# (2026-12-09) @Jaehyun-Byun 편지 묶음 파일(letter_thread.py)이 묶음 이름을 폴더 밖으로 나가지 않게 지키고, 주고받은 편지를 차례로 쌓고, 번호와 카드 id를 다시 매기고, 다른 가족의 편지를 막는지 확인하는 테스트입니다.

from datetime import date

import pytest
from pydantic import ValidationError

import data_shapes
import letter_thread
import run_folder
from conftest import make_family, make_request


def exchange(run_id: str, n: int = 1, *, reply: str = "응, 반가워.", open_card: bool = True) -> data_shapes.Exchange:
    """주고받은 편지 한 번. 카드 두 장 가운데 두 번째(부모의 물음)는 open_card면 열려 있다."""
    return data_shapes.Exchange(
        n=n,
        run_id=run_id,
        sent_on=date(2026, 12, 4),
        parent_age=25,
        letter="안녕, 나는 민지야.",
        reply=reply,
        cards=[
            data_shapes.TalkCard(id=letter_thread.card_id(n, 1), n=n, who="child", kind="사실", text="민지는 취업을 준비한다"),
            data_shapes.TalkCard(id=letter_thread.card_id(n, 2), n=n, who="parent", kind="질문", text="밥은 먹는지 물었다", open=open_card),
        ],
    )


@pytest.mark.parametrize("name", ["p99", "p99_가짜", "서윤-2", "Family_3"])
def test_good_names(name, threads_dir):
    assert letter_thread.check_name(name) == name
    assert letter_thread.folder(name) == threads_dir / name


@pytest.mark.parametrize("name", ["../밖", "a/b", "a\\b", "a b", "a.b", "p99:"])
def test_names_that_could_leave_the_folder_are_refused(name):
    """묶음 이름은 폴더 이름이 된다. 경로를 바꾸는 글자(/, \\, ., :)와 빈칸은 받지 않는다. 주문서(request.json)도 같은 규칙이다."""
    with pytest.raises(ValueError, match="한글, 영문, 숫자, _, -만 쓴다"):
        letter_thread.check_name(name)
    with pytest.raises(ValidationError):
        make_request(thread=name)


def test_default_name_keeps_fake_replies_apart():
    """팩스 서버와 studio의 기본 묶음은 가족 id다. 가짜 모드의 예시 답장은 진짜 묶음에 섞이지 않게 따로 쌓는다."""
    assert letter_thread.default_name("p99") == "p99"
    assert letter_thread.default_name("p99", fake=True) == "p99_가짜"


def test_empty_or_new_thread_has_no_letters(threads_dir):
    assert letter_thread.load("") == data_shapes.History()
    assert letter_thread.load("t01") == data_shapes.History(thread="t01")
    assert letter_thread.names() == []
    with pytest.raises(ValueError, match="한 번짜리 편지는 쌓지 않는다"):
        letter_thread.folder("")


def test_append_numbers_letters_and_rewrites_the_same_run(threads_dir):
    """붙이는 차례대로 1, 2번째가 된다 (주고받음의 번호가 달라도 고쳐 붙이고, 카드 id와 번호도 함께 고친다).
    닫을 카드를 주면 앞의 열린 카드를 닫는다. 같은 실행을 다시 붙이면 그 자리를 고쳐 쓰고 번호는 그대로다."""
    path, first = letter_thread.append("t01", exchange("r1"), family_id="t01")
    assert path == threads_dir / "t01" / letter_thread.FILE and first.n == 1
    _, second = letter_thread.append("t01", exchange("r2", n=5), closed=["t01_2"], family_id="t01")
    assert (second.n, [card.id for card in second.cards], [card.n for card in second.cards]) == (2, ["t02_1", "t02_2"], [2, 2])
    assert [card.id for card in letter_thread.load("t01").open_cards()] == ["t02_2"]  # t01_2는 닫혔다

    _, again = letter_thread.append("t01", exchange("r1", reply="다시 쓴 답장", open_card=False), family_id="t01")
    history = letter_thread.load("t01")
    assert again.n == 1 and [(item.run_id, item.n) for item in history.exchanges] == [("r1", 1), ("r2", 2)]
    assert history.exchanges[0].reply == "다시 쓴 답장" and history.family_id == "t01"
    letter_thread.close("t01", ["t02_2"])
    assert letter_thread.load("t01").open_cards() == []


def test_numbered_copies_only_when_the_number_changes():
    same = exchange("r1")
    assert letter_thread.numbered(same, 1) is same
    moved = letter_thread.numbered(same, 3)
    assert (moved.n, [card.id for card in moved.cards]) == (3, ["t03_1", "t03_2"]) and same.n == 1


def test_another_familys_thread_is_refused(threads_dir, runs_dir):
    """한 묶음에는 한 가족의 편지만 쌓인다. 묶음 파일에도, 새 실행 폴더를 만들 때도 막는다."""
    letter_thread.append("함께", exchange("r1"), family_id="p01")
    with pytest.raises(ValueError, match="가족 p01의 편지 묶음이라"):
        letter_thread.append("함께", exchange("r2"), family_id="t01")
    assert len(letter_thread.load("함께").exchanges) == 1
    with pytest.raises(ValueError, match="가족 p01의 묶음이다"):
        run_folder.create(make_request(thread="함께"), make_family(), letter_text="엄마, 안녕.")
    assert not runs_dir.exists() or not any(runs_dir.iterdir())


def test_run_folder_keeps_the_thread_so_far(new_run, threads_dir):
    """새 실행 폴더의 history.json은 그때까지의 묶음이다 (2단계 답장 시점, 3단계 대화 카드, 4단계 지시문이 읽는다)."""
    letter_thread.append("t01", exchange("r1"), family_id="t01")
    history = run_folder.read(new_run(thread="t01"), "history.json")
    assert (history.thread, history.family_id, len(history.exchanges)) == ("t01", "t01", 1)
    assert run_folder.read(new_run(), "history.json") == data_shapes.History()  # 한 번짜리 편지


def test_list_show_and_reset_commands(threads_dir, capsys):
    """터미널 명령: list는 묶음과 편지 수, show는 편지와 대화 카드, reset --yes는 묻지 않고 지운다."""
    letter_thread.append("t01", exchange("r1"), family_id="t01")
    letter_thread.main(["list"])
    assert capsys.readouterr().out == "t01 (가족 t01): 편지 1번, 열린 카드 1장, 마지막 2026-12-04 -> 25살\n"
    letter_thread.main(["show", "t01"])
    out = capsys.readouterr().out
    assert "===== 1번째: 2026-12-04에 보낸 편지 -> 25살의 답장 (r1)" in out
    assert "  - [t01_2] 부모 질문: 밥은 먹는지 물었다 (열림)" in out
    letter_thread.main(["reset", "t01", "--yes"])
    assert "묶음 t01을(를) 지웠다" in capsys.readouterr().out and letter_thread.names() == []
