# (2026-12-05) @Jaehyun-Byun 기억 DB(memory_store.py)가 파일을 바르게 옮기고, 답장 시점 뒤의 기억은 편지와 아무리 비슷해도 꺼내지 않는지 확인하는 테스트입니다. memorydb 표시가 붙은 테스트는 Docker의 기억 DB가 켜져 있을 때만 돌고, 임시 스키마와 가짜 임베딩을 써서 진짜 데이터를 건드리지 않습니다.

import copy
from datetime import date

import numpy as np
import pytest

import data_shapes
import materials_loader
import memory_store
from conftest import DATED_FAMILY, make_family, write_family_folder

QUIET = {"say": lambda *_: None}  # sync가 화면에 찍는 줄을 끈다
LETTER = "엄마, 회사에서 잘릴까 봐 무서워"


# ---------------- DB 없이 도는 것 ----------------


def test_embed_text_has_event_scene_feeling_and_topics():
    card = data_shapes.Card(
        id="m_1", age=23, event="IMF가 터졌다", detail="뉴스가 계속 나왔다", feeling="막막함", tags=["IMF", "회사"]
    )
    assert memory_store.embed_text(card) == "IMF가 터졌다\n뉴스가 계속 나왔다\n그때 마음: 막막함\n주제: IMF, 회사"


def test_cards_hash_changes_only_when_cards_change():
    """실행 폴더의 가족 사본과 DB가 같은 카드인지 보는 지문. 카드 밖의 칸은 상관없다."""
    same = memory_store.cards_hash(make_family())
    assert memory_store.cards_hash(make_family(child_name="다른 이름")) == same
    edited = make_family(memories=[{"id": "m_017", "age": 25, "event": "은행 원서 7번 탈락"}])
    assert memory_store.cards_hash(edited) != same


def test_hash_embedder_is_unit_length_and_likes_shared_letters():
    vectors = memory_store.HashEmbedder().encode(["회사에서 잘렸다", "회사에서 잘릴까 봐", "서윤이를 낳았다"])
    assert vectors.shape == (3, 1024)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1.0)
    assert vectors[0] @ vectors[1] > vectors[0] @ vectors[2]


def test_without_address_search_says_not_configured():
    """주소가 없으면(테스트 기본) NotConfigured. NotImplementedError의 한 종류라서 3단계는 대역으로 넘어간다."""
    assert issubclass(memory_store.NotConfigured, NotImplementedError)
    with pytest.raises(memory_store.NotConfigured):
        memory_store.search("p01", 23, LETTER)


def test_schema_name_must_be_a_plain_name(monkeypatch):
    monkeypatch.setenv("INKBACK_MEMORY_SCHEMA", "public; DROP TABLE memory_cards")
    with pytest.raises(ValueError):
        memory_store.schema_name()


# ---------------- 기억 DB가 켜져 있을 때 (임시 스키마) ----------------


@pytest.mark.memorydb
def test_sync_copies_files_into_tables(memorydb, dated_family):
    [report] = memorydb.sync(**QUIET)
    assert (report["family_id"], report["cards"], report["embedded"], report["snapshots"]) == ("t09", 6, 6, 2)
    with memorydb.connect() as conn:
        as_of = conn.execute("SELECT as_of FROM age_snapshots WHERE family_id = 't09' AND age = 26").fetchone()[0]
        hidden = conn.execute("SELECT card_id FROM memory_cards WHERE NOT visible_to_child").fetchall()
        events = conn.execute("SELECT count(*) FROM era_events").fetchone()[0]
        speech = dict(conn.execute("SELECT text, since FROM era_speech").fetchall())
    assert as_of == date(1997, 9, 9)
    assert hidden == [("m_6",)]
    assert events == len(materials_loader.load_era()[0])
    assert len(speech) == len(materials_loader.load_era_speech())  # 그 무렵 또래 말도 출처와 함께 들어간다
    assert speech["방가방가"] == date(1995, 12, 30) and speech["왕따"] == date(1997, 12, 30)
    assert memorydb.status()["era"][2] == len(speech)


@pytest.mark.memorydb
def test_search_never_finds_what_happened_after_the_answer_date(memorydb, dated_family):
    """26살(1997-09-09)의 엄마는 실직이 걱정이라는 편지를 받아도 두 달 뒤의 IMF와 이듬해의 실직을 꺼내지 못한다."""
    memorydb.sync(**QUIET)
    before = memorydb.search("t09", 26, LETTER, as_of=date(1997, 9, 9))
    assert before["known"] == 3  # m_1, m_2, m_3 (m_6은 자녀에게 숨긴 카드)
    assert {item["id"] for item in before["found"]} == {"m_1", "m_2", "m_3"}
    after = memorydb.search("t09", 27, LETTER, as_of=date(1998, 7, 20))
    assert after["known"] == 5
    assert after["found"][0]["id"] == "m_5"  # 이제는 겪은 일이고, 편지와 가장 비슷하다


@pytest.mark.memorydb
def test_search_without_answer_date_falls_back_to_age(memorydb, dated_family):
    """스냅샷이 없는 나이는 그 나이까지의 카드에서 찾는다. 그래서 26살이어도 연말의 IMF(m_4)까지 안다."""
    memorydb.sync(**QUIET)
    result = memorydb.search("t09", 26, LETTER)
    assert result["as_of"] is None
    assert result["known"] == 4


@pytest.mark.memorydb
def test_sync_embeds_only_changed_cards(memorydb, dated_family):
    memorydb.sync(**QUIET)
    [again] = memorydb.sync(**QUIET)
    assert (again["embedded"], again["removed"]) == (0, 0)
    cards = copy.deepcopy(DATED_FAMILY["memories.json"])
    cards[2]["event"] = "TV의 기아자동차 부도 뉴스를 흘려들었다"  # m_3을 고친다
    del cards[0]  # m_1을 지운다
    write_family_folder(dated_family.parent, files={**DATED_FAMILY, "memories.json": cards})
    [changed] = memorydb.sync(**QUIET)
    assert (changed["cards"], changed["embedded"], changed["removed"]) == (5, 1, 1)


@pytest.mark.memorydb
def test_search_stops_when_the_run_copy_differs(memorydb, dated_family):
    """실행 폴더의 가족 사본과 DB의 카드가 다르면 엉뚱한 카드를 주지 않고 sync하라고 멈춘다."""
    memorydb.sync(**QUIET)
    family = materials_loader.load_family("t09")
    memorydb.search("t09", 26, LETTER, as_of=date(1997, 9, 9), family=family)  # 같으면 찾는다
    edited = family.model_copy(update={"memories": family.memories[:-1]})
    with pytest.raises(memorydb.OutOfSync, match="sync"):
        memorydb.search("t09", 26, LETTER, as_of=date(1997, 9, 9), family=edited)
    with pytest.raises(memorydb.OutOfSync, match="없다"):
        memorydb.search("t99", 26, LETTER)


@pytest.mark.memorydb
def test_moment_tells_what_is_known_on_that_day(memorydb, dated_family):
    memorydb.sync(**QUIET)
    moment = memorydb.moment("t09", 26)
    assert moment["snapshot"]["title"] == "서윤이를 낳고 엿새째"
    assert (moment["known_cards"], moment["unknown_cards"]) == (3, 2)
    assert [card["id"] for card in moment["latest_cards"]] == ["m_3", "m_2", "m_1"]


@pytest.mark.memorydb
def test_talk_cards_are_found_and_forgotten(memorydb, dated_family, threads_dir):
    """주고받은 편지의 대화 카드 (지시서 v5): 3단계가 찾기 전에 묶음 파일(원본)을 DB에 맞춰 넣고, 이번 편지와 비슷한 카드를 점수와 함께 돌려준다.
    다시 넣어도 바뀐 카드만 임베딩하고, 묶음을 지우면(letter_thread.py reset) DB 사본도 사라진다."""
    memorydb.sync(**QUIET)  # 표를 만든다
    cards = [
        data_shapes.TalkCard(id="t01_1", n=1, who="child", kind="사실", text="서윤은 다음 주 화요일에 면접을 본다"),
        data_shapes.TalkCard(id="t01_2", n=1, who="parent", kind="질문", text="은숙은 요즘 무슨 노래를 듣는지 물었다", open=True),
    ]
    exchange = data_shapes.Exchange(n=1, run_id="r1", sent_on=date(2026, 12, 4), parent_age=26, letter="편지", reply="답장", cards=cards)
    history = data_shapes.History(thread="t09", family_id="t09", exchanges=[exchange])
    found = memorydb.search_talk(history, "면접 잘 봤어", k=5)
    assert sorted(item["id"] for item in found) == ["t01_1", "t01_2"]
    assert all(isinstance(item["score"], float) for item in found)
    assert memorydb.remember(history) == 0  # 이미 넣은 카드는 다시 임베딩하지 않는다
    assert memorydb.search_talk(data_shapes.History(), "면접") == []  # 처음 받은 편지
    memorydb.forget_thread("t09")
    with memorydb.connect() as conn:
        assert conn.execute("SELECT count(*) FROM talk_cards").fetchone()[0] == 0
