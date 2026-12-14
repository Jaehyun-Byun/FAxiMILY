# (2026-12-05) @Jaehyun-Byun 재료 파일을 기억 DB(PostgreSQL + pgvector)에 옮겨 넣고(sync), 답장 시점까지의 기억 중 편지와 비슷한 카드를 찾는(search) 파일입니다. 3단계 기억 검색이 씁니다.

"""
기억 DB (PostgreSQL + pgvector, Docker로 띄운다)

원본은 언제나 파일이다 (Data_families(...)/, Data_era/). DB는 검색용 사본이라 지워도 sync로 다시 만든다.
처음 한 번 (inkback 폴더에서):
  1. .env에 MEMORY_DB_PASSWORD와 INKBACK_MEMORY_DB가 있는지 본다 (.env.example 참고)
  2. python memory_store.py up      Docker로 DB를 켜고 준비될 때까지 기다린다
  3. python memory_store.py sync    파일을 DB에 넣고 카드마다 임베딩을 만든다 (처음엔 bge-m3 약 2.3GB를 내려받는다)

그 밖의 명령
  python memory_store.py status                                   가족별로 무엇이 몇 개 들어 있나
  python memory_store.py show p02 26                              26살 답장 시점에 그 부모가 아는 것과 아직 모르는 것
  python memory_store.py search p02 26 "회사에서 잘릴까 봐 무서워"   편지와 비슷한 카드 5장 (-k로 장수)
  python memory_store.py reset                                    표를 모두 지우고 빈 표를 다시 만든다

검색 규칙 (search)
  1. 거르기: 그 나이 스냅샷의 as_of까지 일어난 카드만 남긴다 (스냅샷이 없으면 그 나이까지). 자녀에게 숨긴 카드는 뺀다
  2. 가까운 순: 편지 임베딩과 코사인 거리가 가까운 카드 20장을 pgvector가 고른다
  3. 다시 매기기: 0.75 x 비슷함 + 0.15 x 중요도 + 0.10 x 최근(2년마다 절반)으로 점수를 매겨 5장을 고른다
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import date, timedelta

import config
import data_shapes
import materials_loader

TOP_K = 5  # 답장에 넘길 카드 수
POOL = 20  # pgvector가 먼저 고르는 후보 수 (이 안에서 다시 매긴다)
WEIGHTS = {"similar": 0.75, "important": 0.15, "recent": 0.10}
HALF_LIFE_YEARS = 2.0  # 최근 점수가 절반이 되는 햇수
CONTAINER = "inkback-memory-db"  # docker-compose.yml의 container_name

# 스키마 파일이 바뀌면 지우고 다시 만드는 것들 (지우는 순서)
VIEWS = ("card_timeline",)
TABLES = (
    "memory_embeddings",
    "memory_cards",
    "reflections",
    "voice_profiles",
    "people",
    "age_snapshots",
    "life_periods",
    "raw_items",
    "families",
    "era_events",
    "era_terms",
    "era_speech",
    "era_culture",
    "talk_embeddings",
    "talk_cards",
    "letter_exchanges",
    "letter_threads",
    "store_info",
)
FAMILY_TABLES = ("raw_items", "life_periods", "age_snapshots", "people", "voice_profiles", "reflections")


class NotConfigured(NotImplementedError):
    """기억 DB 주소(.env의 INKBACK_MEMORY_DB)가 없다. NotImplementedError라서 3단계는 대역으로 넘어간다."""


class OutOfSync(RuntimeError):
    """DB가 파일과 다르다. python memory_store.py sync를 다시 해야 한다."""


# ---------------- 접속 ----------------


def dsn() -> str:
    """기억 DB 주소. 쓸 때마다 읽는다 (테스트가 바꿔 끼울 수 있게). 비밀번호가 들어 있어 화면에 찍지 않는다."""
    return os.getenv("INKBACK_MEMORY_DB", "").strip()


def configured() -> bool:
    return bool(dsn())


def schema_name() -> str:
    """표를 만들 PostgreSQL 스키마. 평소엔 public, 테스트는 임시 스키마를 쓴다 (진짜 데이터를 건드리지 않게)."""
    name = os.getenv("INKBACK_MEMORY_SCHEMA", "public")
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", name):
        raise ValueError(f"INKBACK_MEMORY_SCHEMA {name!r}는 스키마 이름으로 쓸 수 없다 (영문 소문자, 숫자, _)")
    return name


def connect():
    """기억 DB에 접속한다. pgvector를 켜고, 스키마를 정하고, 벡터를 numpy로 주고받게 한다."""
    url = dsn()
    if not url:
        raise NotConfigured("기억 DB가 설정되지 않았다 (.env의 INKBACK_MEMORY_DB). 자세한 것은 MEMORY_DB.md")
    import psycopg
    from pgvector.psycopg import register_vector
    from psycopg import sql

    try:
        conn = psycopg.connect(url, connect_timeout=5)
    except psycopg.OperationalError as error:
        reason = str(error).strip().splitlines()[-1] if str(error).strip() else type(error).__name__
        raise ConnectionError(
            f"기억 DB에 접속하지 못했다. Docker Desktop을 켜고 python memory_store.py up을 한다 ({reason})"
        ) from None
    schema = schema_name()
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public")
    if schema != "public":
        conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))
    conn.execute(sql.SQL("SET search_path TO {}, public").format(sql.Identifier(schema)))
    conn.commit()
    register_vector(conn)
    return conn


# ---------------- 표 준비 ----------------


def schema_hash() -> str:
    """스키마 파일의 지문. 파일을 고치면 바뀐다."""
    text = config.SCHEMA_FILE.read_text(encoding="utf-8").replace("\r\n", "\n")
    return _hash(text)


def stored_schema_hash(conn) -> str | None:
    """DB에 적힌 스키마 지문. 표가 없으면 None."""
    if conn.execute("SELECT to_regclass(%s)", (f"{schema_name()}.store_info",)).fetchone()[0] is None:
        return None
    row = conn.execute("SELECT value FROM store_info WHERE key = 'schema_hash'").fetchone()
    return row[0] if row else None


def ensure_schema(conn) -> bool:
    """표를 준비한다. 처음이거나 스키마 파일이 바뀌었으면 지우고 새로 만든다 (새로 만들었으면 True)."""
    if stored_schema_hash(conn) == schema_hash():
        return False
    drop_all(conn)
    conn.execute(config.SCHEMA_FILE.read_text(encoding="utf-8"))
    conn.execute(
        "INSERT INTO store_info (key, value) VALUES ('schema_hash', %s) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
        (schema_hash(),),
    )
    conn.commit()
    return True


def drop_all(conn) -> None:
    """이 스키마의 기억 DB 표를 모두 지운다. 다른 스키마의 같은 이름 표는 건드리지 않는다."""
    from psycopg import sql

    schema = schema_name()
    for view in VIEWS:
        conn.execute(sql.SQL("DROP VIEW IF EXISTS {}").format(sql.Identifier(schema, view)))
    for table in TABLES:
        conn.execute(sql.SQL("DROP TABLE IF EXISTS {} CASCADE").format(sql.Identifier(schema, table)))
    conn.commit()


# ---------------- 임베딩 ----------------


class BgeM3:
    """bge-m3 (BAAI): 한국어를 포함한 여러 언어 문장을 1024차원 벡터로 바꾼다. 처음 쓸 때 약 2.3GB를 내려받는다."""

    dims = 1024

    def __init__(self, name: str | None = None):
        self.name = name or config.EMBED_MODEL
        self._model = None

    def encode(self, texts: list[str]):
        if self._model is None:  # 모델은 처음 쓸 때 한 번만 올린다 (CPU에서 10초쯤)
            os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.name)
        return self._model.encode(
            list(texts), normalize_embeddings=True, batch_size=16, convert_to_numpy=True, show_progress_bar=False
        )


class HashEmbedder:
    """시험용 가짜 임베딩: 글자 두 개씩 묶어 해시한 1024차원 벡터. 내려받기 없이 바로 돈다.

    뜻은 모르고 글자가 얼마나 겹치는지만 본다. 테스트에서 DB와 검색 흐름을 확인할 때 쓴다.
    """

    name = "test/hash-bigram"
    dims = 1024

    def encode(self, texts: list[str]):
        import numpy as np

        vectors = np.zeros((len(texts), self.dims), dtype=np.float32)
        for row, text in enumerate(texts):
            chars = re.sub(r"\s+", " ", text.strip())
            for i in range(len(chars) - 1):
                digest = hashlib.blake2b(chars[i : i + 2].encode("utf-8"), digest_size=8).digest()
                vectors[row, int.from_bytes(digest, "big") % self.dims] += 1.0
            norm = np.linalg.norm(vectors[row])
            if norm:
                vectors[row] /= norm
        return vectors


_DEFAULT_EMBEDDER: BgeM3 | None = None


def default_embedder() -> BgeM3:
    """한 번 올린 bge-m3를 같은 프로그램 안에서 다시 쓴다."""
    global _DEFAULT_EMBEDDER
    if _DEFAULT_EMBEDDER is None or _DEFAULT_EMBEDDER.name != config.EMBED_MODEL:
        _DEFAULT_EMBEDDER = BgeM3()
    return _DEFAULT_EMBEDDER


def embed_text(card: data_shapes.Card) -> str:
    """임베딩에 넣는 글: 무슨 일(event), 장면(detail), 그때 마음(feeling), 주제(tags)."""
    lines = [card.event]
    if card.detail:
        lines.append(card.detail)
    if card.feeling:
        lines.append(f"그때 마음: {card.feeling}")
    if card.tags:
        lines.append("주제: " + ", ".join(card.tags))
    return "\n".join(lines)


def cards_hash(family: data_shapes.Family) -> str:
    """기억 카드 전체의 지문. 실행 폴더의 가족 사본(family.json)과 DB가 같은 카드인지 본다."""
    cards = [card.model_dump(mode="json") for card in family.memories]
    return _hash(json.dumps(cards, ensure_ascii=False, sort_keys=True))


# ---------------- 넣기 (sync) ----------------


def sync(family_ids: list[str] | None = None, *, embedder=None, say=print) -> list[dict]:
    """파일을 DB에 넣는다. 바뀐 카드만 다시 임베딩한다. 가족마다 넣은 결과를 돌려준다.

    family_ids를 비우면 모든 가족을 넣고, 파일에서 사라진 가족은 DB에서도 지운다.
    """
    embedder = embedder or default_embedder()
    with connect() as conn:
        if ensure_schema(conn):
            say("표를 새로 만들었다 (처음이거나 memory_store_schema.sql이 바뀌었다)")
        events, terms, speech, culture = _sync_era(conn)
        say(f"시대 자료: 사건 {events}개, 말 {terms}개, 또래 말 {speech}개, 노래와 방송 {culture}개")
        ids = family_ids or materials_loader.list_families()
        reports = [_sync_family(conn, family_id, embedder, say) for family_id in ids]
        _sync_threads(conn, embedder, say)
        if not family_ids:
            gone = conn.execute("DELETE FROM families WHERE NOT family_id = ANY(%s) RETURNING family_id", (ids,)).fetchall()
            for (family_id,) in gone:
                say(f"{family_id}: 파일에 없어 DB에서 지웠다")
        conn.commit()
    return reports


def _sync_era(conn) -> tuple[int, int, int, int]:
    events, terms = materials_loader.load_era()
    speech = materials_loader.load_era_speech()
    culture = materials_loader.load_era_culture()
    conn.execute("DELETE FROM era_events")
    conn.execute("DELETE FROM era_terms")
    conn.execute("DELETE FROM era_speech")
    conn.execute("DELETE FROM era_culture")
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO era_events (event_id, occurred_on, date_precision, title, detail, kind, tags) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [(e.id, e.occurred_on, e.date_precision, e.title, e.detail, e.kind, e.tags) for e in events],
        )
        cur.executemany(
            "INSERT INTO era_terms (term, aliases, kind, since, since_precision, common_from, until, note, instead) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (t.term, t.aliases, t.kind, t.since, t.since_precision, t.common_from, t.until, t.note, t.instead)
                for t in terms
            ],
        )
        cur.executemany(
            "INSERT INTO era_speech (text, means, kind, since, since_note, until, who, how, source, url) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [(s.text, s.means, s.kind, s.since, s.since_note, s.until, s.who, s.how, s.source, s.url) for s in speech],
        )
        cur.executemany(
            "INSERT INTO era_culture (kind, name, by_whom, since, since_precision, until, detail, importance, note, source, url) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (c.kind, c.name, c.by, c.since, c.since_precision, c.until, c.detail, c.importance, c.note, c.source, c.url)
                for c in culture
            ],
        )
    return len(events), len(terms), len(speech), len(culture)


# ---------------- 주고받은 편지 (지시서 v5) ----------------


def talk_text(card: data_shapes.TalkCard) -> str:
    """대화 카드를 임베딩에 넣는 글: "질문: 지은이는 면접 날 무엇을 입을지 물었다"."""
    return f"{card.kind}: {card.text}"


def remember(history: data_shapes.History, *, embedder=None) -> int:
    """편지 묶음 하나를 DB에 넣는다 (9단계 편지 기억). 바뀐 대화 카드만 다시 임베딩하고, 임베딩한 카드 수를 돌려준다."""
    embedder = embedder or default_embedder()
    with connect() as conn:
        if stored_schema_hash(conn) != schema_hash():
            raise OutOfSync("기억 DB의 표가 memory_store_schema.sql과 다르다. python memory_store.py sync를 먼저 한다")
        count = _put_thread(conn, history, embedder)
        conn.commit()
    return count


def search_talk(
    history: data_shapes.History,
    text: str,
    k: int = 6,
    *,
    allowed_card_ids: list[str] | None = None,
    embedder=None,
) -> list[dict]:
    """앞의 편지에서 뽑은 대화 카드 가운데 이번 편지(text)와 비슷한 k장: [{"id", "score"}] (3단계).

    찾기 전에 묶음 파일(원본)을 DB에 맞춰 넣는다. 9단계가 DB 없이 돌았던 편지도 여기서 따라 들어간다.
    allowed_card_ids를 주면 그 목록 안의 카드(답장 시점까지의 편지 카드)에서만 찾는다.
    """
    if not history.thread or not history.exchanges:
        return []
    if allowed_card_ids is not None and not allowed_card_ids:
        return []
    embedder = embedder or default_embedder()
    with connect() as conn:
        if stored_schema_hash(conn) != schema_hash():
            raise OutOfSync("기억 DB의 표가 memory_store_schema.sql과 다르다. python memory_store.py sync를 먼저 한다")
        _put_thread(conn, history, embedder)
        conn.commit()
        where = "t.thread = %(thread)s"
        params: dict = {"query": embedder.encode([text])[0], "model": embedder.name, "thread": history.thread, "k": k}
        if allowed_card_ids is not None:
            where += " AND t.card_id = ANY(%(allowed)s)"
            params["allowed"] = allowed_card_ids
        rows = conn.execute(
            f"""
            SELECT t.card_id, 1 - (e.embedding <=> %(query)s) AS similarity
            FROM talk_cards t
            JOIN talk_embeddings e
              ON e.thread = t.thread AND e.card_id = t.card_id AND e.model = %(model)s AND e.content_hash = t.content_hash
            WHERE {where}
            ORDER BY e.embedding <=> %(query)s
            LIMIT %(k)s
            """,
            params,
        ).fetchall()
    return [{"id": card_id, "score": round(float(similarity), 4)} for card_id, similarity in rows]


def forget_thread(thread: str) -> None:
    """편지 묶음의 DB 사본을 지운다 (letter_thread.py reset). 파일은 letter_thread가 지운다."""
    with connect() as conn:
        if stored_schema_hash(conn) == schema_hash():
            conn.execute("DELETE FROM letter_threads WHERE thread = %s", (thread,))
            conn.commit()


def _sync_threads(conn, embedder, say) -> None:
    """out/threads/의 편지 묶음을 모두 넣고, 파일에서 사라진 묶음은 DB에서도 지운다."""
    import letter_thread

    names = letter_thread.names()
    embedded = sum(_put_thread(conn, letter_thread.load(name), embedder) for name in names)
    conn.execute("DELETE FROM letter_threads WHERE NOT thread = ANY(%s)", (names,))
    if names:
        say(f"주고받은 편지: 묶음 {len(names)}개 (대화 카드 {embedded}장 새로 임베딩)")


def _put_thread(conn, history: data_shapes.History, embedder) -> int:
    thread = history.thread
    cards = [card for exchange in history.exchanges for card in exchange.cards]
    conn.execute(
        "INSERT INTO letter_threads (thread) VALUES (%s) ON CONFLICT (thread) DO UPDATE SET synced_at = now()", (thread,)
    )
    conn.execute("DELETE FROM letter_exchanges WHERE thread = %s", (thread,))
    conn.execute("DELETE FROM talk_cards WHERE thread = %s AND NOT card_id = ANY(%s)", (thread, [card.id for card in cards]))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO letter_exchanges (thread, n, run_id, sent_on, as_of, parent_age, letter, reply, photo_caption) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (thread, e.n, e.run_id, e.sent_on, e.as_of, e.parent_age, e.letter, e.reply, e.photo_caption)
                for e in history.exchanges
            ],
        )
        cur.executemany(
            """
            INSERT INTO talk_cards (thread, card_id, n, who, kind, text, open, content_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (thread, card_id) DO UPDATE SET n = EXCLUDED.n, who = EXCLUDED.who, kind = EXCLUDED.kind,
                text = EXCLUDED.text, open = EXCLUDED.open, content_hash = EXCLUDED.content_hash
            """,
            [(thread, c.id, c.n, c.who, c.kind, c.text, c.open, _hash(talk_text(c))) for c in cards],
        )
        have = dict(
            conn.execute(
                "SELECT card_id, content_hash FROM talk_embeddings WHERE thread = %s AND model = %s", (thread, embedder.name)
            ).fetchall()
        )
        todo = [card for card in cards if have.get(card.id) != _hash(talk_text(card))]
        if todo:
            vectors = embedder.encode([talk_text(card) for card in todo])
            cur.executemany(
                """
                INSERT INTO talk_embeddings (thread, card_id, model, content_hash, embedding) VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (thread, card_id, model) DO UPDATE SET content_hash = EXCLUDED.content_hash,
                    embedding = EXCLUDED.embedding
                """,
                [(thread, card.id, embedder.name, _hash(talk_text(card)), vector) for card, vector in zip(todo, vectors)],
            )
    return len(todo)


def _sync_family(conn, family_id: str, embedder, say) -> dict:
    from psycopg import sql
    from psycopg.types.json import Jsonb

    family = materials_loader.load_family(family_id)
    raw = materials_loader.load_raw(family_id)
    reflections = materials_loader.load_reflections(family_id)
    profile = {
        "hometown": family.hometown,
        "education": family.education,
        "looks": family.looks,
        "child_birth_note": family.child_birth_note,
        "traits": [trait.model_dump(mode="json") for trait in family.traits],
    }
    conn.execute(
        """
        INSERT INTO families (family_id, parent_name, relation, parent_birth_date, parent_birth_precision, death_age,
                              child_name, child_relation, child_birth_date, profile, cards_hash, synced_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
        ON CONFLICT (family_id) DO UPDATE SET
            parent_name = EXCLUDED.parent_name, relation = EXCLUDED.relation,
            parent_birth_date = EXCLUDED.parent_birth_date, parent_birth_precision = EXCLUDED.parent_birth_precision,
            death_age = EXCLUDED.death_age, child_name = EXCLUDED.child_name, child_relation = EXCLUDED.child_relation,
            child_birth_date = EXCLUDED.child_birth_date, profile = EXCLUDED.profile,
            cards_hash = EXCLUDED.cards_hash, synced_at = now()
        """,
        (
            family_id,
            family.parent_name,
            family.relation,
            family.parent_birth_date,
            family.parent_birth_precision,
            family.death_age,
            family.child_name,
            family.child_relation,
            family.child_birth_date,
            Jsonb(profile),
            cards_hash(family),
        ),
    )
    # 카드가 아닌 것은 가족마다 지우고 다시 넣는다 (작고, 임베딩이 없다)
    for table in FAMILY_TABLES:
        conn.execute(sql.SQL("DELETE FROM {} WHERE family_id = %s").format(sql.Identifier(table)), (family_id,))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO raw_items (family_id, raw_id, kind, title, collected_on, note, body) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [(family_id, item.id, item.kind, item.title, item.collected_on, item.note, body) for item, body in raw],
        )
        cur.executemany(
            "INSERT INTO life_periods (family_id, age_from, age_to, place, doing) VALUES (%s, %s, %s, %s, %s)",
            [(family_id, s.age_from, s.age_to, s.place, s.doing) for s in family.life],
        )
        cur.executemany(
            """
            INSERT INTO age_snapshots (family_id, age, as_of, title, home, doing, people_now, child_stage, child_now, money,
                                       on_mind, holding_on, days, writing_scene, listening, sources)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    family_id, s.age, s.as_of, s.title, s.home, s.doing, s.people_now, s.child_stage, s.child_now,
                    s.money, Jsonb(s.on_mind), Jsonb(s.holding_on), s.days, s.writing_scene, Jsonb(s.listening),
                    Jsonb(s.sources),
                )
                for s in family.snapshots
            ],
        )
        cur.executemany(
            """
            INSERT INTO people (family_id, person_id, name, relation, called, to_child, first_met, first_met_precision, roles, about)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    family_id, p.id, p.name, p.relation, p.called, p.to_child, p.first_met, p.first_met_precision,
                    Jsonb([role.model_dump(mode="json") for role in p.roles]), p.about,
                )
                for p in family.people
            ],
        )
        cur.execute(
            "INSERT INTO voice_profiles (family_id, address, signature, voice) VALUES (%s, %s, %s, %s)",
            (family_id, family.voice.address, family.voice.signature, Jsonb(family.voice.model_dump(mode="json"))),
        )
        cur.executemany(
            "INSERT INTO reflections (family_id, note_id, about_age_from, about_age_to, text, source_text) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [(family_id, r.id, r.about_age_from, r.about_age_to, r.text, r.source_text) for r in reflections],
        )

    # 기억 카드: 파일에서 사라진 카드는 지우고(임베딩도 함께 지워진다), 나머지는 덮어쓴다
    keep = [card.id for card in family.memories]
    removed = conn.execute(
        "DELETE FROM memory_cards WHERE family_id = %s AND NOT card_id = ANY(%s) RETURNING card_id", (family_id, keep)
    ).fetchall()
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO memory_cards (family_id, card_id, age, occurred_on, date_precision, date_note, kind, event, detail,
                                      feeling, people, places, objects, era_events, tags, importance, visible_to_child,
                                      source_date, source_text, embed_text, content_hash)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (family_id, card_id) DO UPDATE SET
                age = EXCLUDED.age, occurred_on = EXCLUDED.occurred_on, date_precision = EXCLUDED.date_precision,
                date_note = EXCLUDED.date_note, kind = EXCLUDED.kind, event = EXCLUDED.event, detail = EXCLUDED.detail,
                feeling = EXCLUDED.feeling, people = EXCLUDED.people, places = EXCLUDED.places, objects = EXCLUDED.objects,
                era_events = EXCLUDED.era_events, tags = EXCLUDED.tags, importance = EXCLUDED.importance,
                visible_to_child = EXCLUDED.visible_to_child, source_date = EXCLUDED.source_date,
                source_text = EXCLUDED.source_text, embed_text = EXCLUDED.embed_text, content_hash = EXCLUDED.content_hash
            """,
            [
                (
                    family_id, c.id, c.age, c.occurred_on, c.date_precision, c.date_note, c.kind, c.event, c.detail,
                    c.feeling, c.people, c.places, c.objects, c.era_events, c.tags, c.importance, c.visible_to_child,
                    c.source_date, c.source_text, embed_text(c), _hash(embed_text(c)),
                )
                for c in family.memories
            ],
        )

    # 임베딩: 이 모델로 아직 없거나, 카드 글이 바뀐 카드만 새로 만든다
    have = dict(
        conn.execute(
            "SELECT card_id, content_hash FROM memory_embeddings WHERE family_id = %s AND model = %s",
            (family_id, embedder.name),
        ).fetchall()
    )
    todo = [card for card in family.memories if have.get(card.id) != _hash(embed_text(card))]
    if todo:
        say(f"{family_id} {family.parent_name}: 카드 {len(todo)}장 임베딩 중 ({embedder.name})")
        started = time.perf_counter()
        vectors = embedder.encode([embed_text(card) for card in todo])
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO memory_embeddings (family_id, card_id, model, content_hash, embedding)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (family_id, card_id, model) DO UPDATE SET
                    content_hash = EXCLUDED.content_hash, embedding = EXCLUDED.embedding, embedded_at = now()
                """,
                [
                    (family_id, card.id, embedder.name, _hash(embed_text(card)), vector)
                    for card, vector in zip(todo, vectors)
                ],
            )
        say(f"  {time.perf_counter() - started:.0f}초")
    conn.commit()
    report = {
        "family_id": family_id,
        "parent_name": family.parent_name,
        "cards": len(family.memories),
        "embedded": len(todo),
        "removed": len(removed),
        "snapshots": len(family.snapshots),
        "people": len(family.people),
        "reflections": len(reflections),
        "raw": len(raw),
    }
    say(
        f"{family_id} {family.parent_name}: 카드 {report['cards']}장 (새로 임베딩 {report['embedded']}, 지움 {report['removed']}), "
        f"스냅샷 {report['snapshots']}, 사람 {report['people']}, 돌아본 생각 {report['reflections']}, 원문 {report['raw']}"
    )
    return report


# ---------------- 찾기 (search) ----------------


def search(
    family_id: str,
    parent_age: int,
    text: str,
    *,
    as_of: date | None = None,
    k: int = TOP_K,
    pool: int = POOL,
    family: data_shapes.Family | None = None,
    embedder=None,
) -> dict:
    """답장 시점(as_of)까지의 기억 중 편지(text)와 비슷한 카드 k장을 찾는다.

    as_of는 2단계가 스냅샷에서 정한 날짜다. 비우면 그 나이(parent_age)까지의 카드에서 찾는다 (스냅샷이 없는 가족).
    family(실행 폴더의 가족 사본)를 주면 DB의 카드와 같은지 먼저 본다.
    돌려주는 것: {"as_of", "known"(거른 뒤 남은 카드 수), "model", "found": [카드 id와 점수]}
    """
    embedder = embedder or default_embedder()
    with connect() as conn:
        _check_ready(conn, family_id, embedder.name, family)
        where ="c.family_id = %(family)s AND c.visible_to_child AND " + (
            "c.occurred_on <= %(as_of)s" if as_of else "c.age <= %(age)s"
        )
        params = {"family": family_id, "as_of": as_of, "age": parent_age, "model": embedder.name, "pool": pool}
        known = conn.execute(f"SELECT count(*) FROM memory_cards c WHERE {where}", params).fetchone()[0]
        params["query"] = embedder.encode([text])[0]
        rows = conn.execute(
            f"""
            SELECT c.card_id, c.age, c.occurred_on, c.importance, c.kind, c.event, c.feeling,
                   1 - (e.embedding <=> %(query)s) AS similarity
            FROM memory_cards c
            JOIN memory_embeddings e
              ON e.family_id = c.family_id AND e.card_id = c.card_id AND e.model = %(model)s
            WHERE {where}
            ORDER BY e.embedding <=> %(query)s
            LIMIT %(pool)s
            """,
            params,
        ).fetchall()
    found = []
    for card_id, age, occurred_on, importance, kind, event, feeling, similarity in rows:
        if as_of and occurred_on:
            years_ago = (as_of - occurred_on).days / 365.25
        else:
            years_ago = float(parent_age - age)
        recent = 0.5 ** (max(years_ago, 0.0) / HALF_LIFE_YEARS)
        score = (
            WEIGHTS["similar"] * float(similarity)
            + WEIGHTS["important"] * (importance - 1) / 4
            + WEIGHTS["recent"] * recent
        )
        found.append(
            {
                "id": card_id,
                "age": age,
                "occurred_on": occurred_on,
                "kind": kind,
                "event": event,
                "feeling": feeling,
                "importance": importance,
                "similarity": round(float(similarity), 4),
                "recent": round(recent, 4),
                "score": round(score, 4),
            }
        )
    found.sort(key=lambda item: -item["score"])
    return {"as_of": as_of, "known": known, "model": embedder.name, "found": found[:k]}


def _check_ready(conn, family_id: str, model: str, family: data_shapes.Family | None) -> None:
    """찾기 전에 DB가 파일과 같은지 본다. 다르면 무엇을 하라고 알려 주며 멈춘다."""
    if stored_schema_hash(conn) != schema_hash():
        raise OutOfSync("기억 DB의 표가 memory_store_schema.sql과 다르다. python memory_store.py sync를 먼저 한다")
    row = conn.execute("SELECT cards_hash FROM families WHERE family_id = %s", (family_id,)).fetchone()
    if row is None:
        raise OutOfSync(f"기억 DB에 가족 {family_id}이(가) 없다. python memory_store.py sync를 먼저 한다")
    if family is not None and row[0] != cards_hash(family):
        raise OutOfSync(
            f"이 실행의 가족 사본(family.json)과 기억 DB의 {family_id} 카드가 다르다. "
            "재료를 고쳤다면 python memory_store.py sync를 하고, 실행을 새로 만든다"
        )
    cards, embedded = conn.execute(
        """
        SELECT count(*), count(e.card_id)
        FROM memory_cards c
        LEFT JOIN memory_embeddings e
          ON e.family_id = c.family_id AND e.card_id = c.card_id AND e.model = %s AND e.content_hash = c.content_hash
        WHERE c.family_id = %s
        """,
        (model, family_id),
    ).fetchone()
    if cards != embedded:
        raise OutOfSync(f"{family_id}의 카드 {cards}장 중 {embedded}장만 {model} 임베딩이 있다. python memory_store.py sync를 한다")


# ---------------- 보기 (status, show) ----------------


def status() -> dict:
    """가족별로 무엇이 몇 개 들어 있고, 파일과 같은지."""
    with connect() as conn:
        if stored_schema_hash(conn) != schema_hash():
            return {"ready": False, "families": [], "era": (0, 0, 0, 0), "threads": (0, 0, 0)}
        rows = conn.execute(
            """
            SELECT f.family_id, f.parent_name, f.relation, f.child_name, f.cards_hash, f.synced_at,
                   (SELECT count(*) FROM memory_cards c WHERE c.family_id = f.family_id),
                   (SELECT count(*) FROM memory_embeddings e JOIN memory_cards c
                      ON c.family_id = e.family_id AND c.card_id = e.card_id AND c.content_hash = e.content_hash
                    WHERE e.family_id = f.family_id AND e.model = %s),
                   (SELECT count(*) FROM age_snapshots s WHERE s.family_id = f.family_id),
                   (SELECT count(*) FROM people p WHERE p.family_id = f.family_id),
                   (SELECT count(*) FROM reflections r WHERE r.family_id = f.family_id),
                   (SELECT count(*) FROM raw_items r WHERE r.family_id = f.family_id)
            FROM families f ORDER BY f.family_id
            """,
            (config.EMBED_MODEL,),
        ).fetchall()
        era = conn.execute(
            "SELECT (SELECT count(*) FROM era_events), (SELECT count(*) FROM era_terms), (SELECT count(*) FROM era_speech), "
            "(SELECT count(*) FROM era_culture)"
        ).fetchone()
        threads = conn.execute(
            "SELECT (SELECT count(*) FROM letter_threads), (SELECT count(*) FROM letter_exchanges), (SELECT count(*) FROM talk_cards)"
        ).fetchone()
    families = []
    for family_id, name, relation, child, stored_hash, synced_at, cards, embedded, snaps, people, refl, raw in rows:
        try:
            same = cards_hash(materials_loader.load_family(family_id)) == stored_hash
        except (OSError, ValueError):
            same = False
        families.append(
            {
                "family_id": family_id,
                "label": f"{name}({relation}), {child}",
                "cards": cards,
                "embedded": embedded,
                "snapshots": snaps,
                "people": people,
                "reflections": refl,
                "raw": raw,
                "same_as_files": same,
                "synced_at": synced_at,
            }
        )
    return {"ready": True, "families": families, "era": tuple(era), "threads": tuple(threads)}


def moment(family_id: str, age: int) -> dict:
    """그 나이 답장 시점에 부모가 아는 것과 아직 모르는 것 (데모와 점검용)."""
    with connect() as conn:
        if stored_schema_hash(conn) != schema_hash():
            raise OutOfSync("기억 DB가 비어 있거나 표가 다르다. python memory_store.py sync를 먼저 한다")
        head = conn.execute(
            "SELECT parent_name, relation, child_name, parent_birth_date FROM families WHERE family_id = %s", (family_id,)
        ).fetchone()
        if head is None:
            raise OutOfSync(f"기억 DB에 가족 {family_id}이(가) 없다. python memory_store.py sync를 먼저 한다")
        snap = conn.execute(
            """
            SELECT as_of, title, home, doing, people_now, child_stage, child_now, money, on_mind, holding_on, days,
                   writing_scene, listening
            FROM age_snapshots WHERE family_id = %s AND age = %s
            """,
            (family_id, age),
        ).fetchone()
        if snap is None:
            raise ValueError(f"{family_id}에는 {age}살 스냅샷이 없다")
        as_of = snap[0]
        known = conn.execute(
            "SELECT count(*) FROM memory_cards WHERE family_id = %s AND occurred_on <= %s AND visible_to_child",
            (family_id, as_of),
        ).fetchone()[0]
        unknown = conn.execute(
            "SELECT count(*) FROM memory_cards WHERE family_id = %s AND occurred_on > %s", (family_id, as_of)
        ).fetchone()[0]
        latest = conn.execute(
            """
            SELECT card_id, occurred_on, date_precision, event FROM memory_cards
            WHERE family_id = %s AND occurred_on <= %s AND visible_to_child
            ORDER BY occurred_on DESC, card_id DESC LIMIT 8
            """,
            (family_id, as_of),
        ).fetchall()
        people = conn.execute(
            "SELECT name, called, relation, to_child, roles FROM people "
            "WHERE family_id = %s AND (first_met IS NULL OR first_met <= %s) ORDER BY first_met NULLS FIRST, person_id",
            (family_id, as_of),
        ).fetchall()
        not_yet = conn.execute(
            "SELECT name FROM people WHERE family_id = %s AND first_met > %s ORDER BY first_met", (family_id, as_of)
        ).fetchall()
        recent_era = conn.execute(
            "SELECT occurred_on, title FROM era_events WHERE occurred_on <= %s AND occurred_on > %s ORDER BY occurred_on",
            (as_of, as_of - timedelta(days=365)),
        ).fetchall()
        next_era = conn.execute(
            "SELECT occurred_on, title FROM era_events WHERE occurred_on > %s ORDER BY occurred_on LIMIT 3", (as_of,)
        ).fetchall()
    keys = ("as_of", "title", "home", "doing", "people_now", "child_stage", "child_now", "money", "on_mind",
            "holding_on", "days", "writing_scene", "listening")  # fmt: skip
    known_people = []
    for name, called, relation, to_child, roles in people:
        current = [role for role in roles if role.get("since") is None or role["since"] <= as_of.isoformat()]
        role = current[-1] if current else {"role": relation, "to_child": to_child}
        known_people.append({"name": name, "called": called, "role": role["role"], "to_child": role.get("to_child", "")})
    return {
        "family_id": family_id,
        "parent": f"{head[0]}({head[1]})",
        "child_name": head[2],
        "age": age,
        "snapshot": dict(zip(keys, snap)),
        "known_cards": known,
        "unknown_cards": unknown,
        "latest_cards": [
            {"id": cid, "occurred_on": day, "precision": precision, "event": event}
            for cid, day, precision, event in latest
        ],
        "people": known_people,
        "people_not_yet": [name for (name,) in not_yet],
        "recent_era": [{"occurred_on": day, "title": title} for day, title in recent_era],
        "next_era": [{"occurred_on": day, "title": title} for day, title in next_era],
    }


def reset() -> None:
    """표를 모두 지우고 빈 표를 다시 만든다. 파일은 그대로다."""
    with connect() as conn:
        drop_all(conn)
        ensure_schema(conn)


def up(*, wait_seconds: int = 90, say=print) -> None:
    """Docker로 기억 DB를 켜고 healthy가 될 때까지 기다린다."""
    if not os.getenv("MEMORY_DB_PASSWORD"):
        raise SystemExit(".env에 MEMORY_DB_PASSWORD가 없다. .env.example을 보고 넣는다 (MEMORY_DB.md)")
    try:
        subprocess.run(["docker", "compose", "up", "-d"], cwd=config.ROOT, check=True)
    except FileNotFoundError:
        raise SystemExit("docker 명령을 찾지 못했다. Docker Desktop을 설치하고 켠다") from None
    except subprocess.CalledProcessError:
        raise SystemExit("docker compose up이 실패했다. Docker Desktop이 켜져 있는지 본다") from None
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        result = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Health.Status}}", CONTAINER], capture_output=True, text=True
        )
        if result.stdout.strip() == "healthy":
            say("기억 DB 준비 끝 (127.0.0.1:5433). 다음: python memory_store.py sync")
            return
        time.sleep(2)
    raise SystemExit(f"기억 DB가 {wait_seconds}초 안에 준비되지 않았다. docker compose logs memory-db로 본다")


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ---------------- 명령줄 ----------------


def _print_status() -> None:
    result = status()
    if not result["ready"]:
        print("기억 DB에 표가 없거나 스키마가 바뀌었다. python memory_store.py sync를 한다")
        return
    events, terms, speech, culture = result["era"]
    print(
        f"시대 자료: 사건 {events}개, 말 {terms}개, 또래 말 {speech}개, 노래와 방송 {culture}개   (임베딩 모델 {config.EMBED_MODEL})"
    )
    threads, exchanges, talk = result["threads"]
    print(f"주고받은 편지: 묶음 {threads}개, 편지 {exchanges}번, 대화 카드 {talk}장")
    for row in result["families"]:
        mark = "파일과 같음" if row["same_as_files"] else "파일이 바뀌었다 -> sync"
        print(
            f"{row['family_id']} {row['label']}: 카드 {row['cards']}장 (임베딩 {row['embedded']}), "
            f"스냅샷 {row['snapshots']}, 사람 {row['people']}, 돌아본 생각 {row['reflections']}, 원문 {row['raw']}  [{mark}]"
        )


def _print_moment(family_id: str, age: int) -> None:
    m = moment(family_id, age)
    s = m["snapshot"]
    print(f"{m['family_id']} {m['parent']} {age}살의 답장 시점: {s['as_of']}  \"{s['title']}\"")
    for label, key in (("사는 곳", "home"), ("하는 일", "doing"), ("곁의 사람", "people_now"), ("돈", "money"),
                       ("그 무렵 하루", "days"), ("편지를 쓰는 곳", "writing_scene")):  # fmt: skip
        if s[key]:
            print(f"  {label}: {s[key]}")
    print(f"  {m['child_name']}: [{s['child_stage']}] {s['child_now'] or '아직 만나지 못했다'}")
    for label, key in (("마음에 걸린 것", "on_mind"), ("버티게 한 것", "holding_on"), ("듣던 노래", "listening")):
        if s[key]:
            print(f"  {label}: " + " / ".join(s[key]))
    print(f"\n아는 기억 카드 {m['known_cards']}장 (이날 뒤의 카드 {m['unknown_cards']}장은 아직 모른다). 가장 최근:")
    for card in m["latest_cards"]:
        print(f"  {card['occurred_on']} ({card['precision']}) [{card['id']}] {card['event']}")
    people = ", ".join(
        f"{p['called'] or p['name']}({p['role']}{', ' + p['to_child'] if p['to_child'] else ''})" for p in m["people"]
    )
    print(f"\n아는 사람 {len(m['people'])}명: {people}")
    if m["people_not_yet"]:
        print(f"아직 모르는 사람: {', '.join(m['people_not_yet'])}")
    if m["recent_era"]:
        print("\n지난 1년의 시대 사건: " + " / ".join(f"{e['occurred_on']} {e['title']}" for e in m["recent_era"]))
    if m["next_era"]:
        print("아직 일어나지 않은 시대 사건: " + " / ".join(f"{e['occurred_on']} {e['title']}" for e in m["next_era"]))


def _print_search(family_id: str, age: int, text: str, k: int) -> None:
    # 엔진과 같은 길: 답장 시점은 파일의 스냅샷에서 정하고(2단계), DB는 그 날짜까지의 카드에서 찾는다(3단계)
    family = materials_loader.load_family(family_id)
    snapshot = family.snapshot_at(age)
    result = search(family_id, age, text, as_of=snapshot.as_of if snapshot else None, k=k, family=family)
    cutoff = f"{result['as_of']}까지" if result["as_of"] else f"{age}살까지"
    moment_line = f' "{snapshot.title}"' if snapshot else ""
    print(f"{family_id} {family.parent_name} {age}살{moment_line}, {cutoff} 아는 카드 {result['known']}장에서 찾음 ({result['model']})")
    print(f"편지: {text}")
    for rank, item in enumerate(result["found"], 1):
        print(
            f"  {rank}. [{item['id']}] 점수 {item['score']:.3f} (비슷함 {item['similarity']:.3f}, 중요도 {item['importance']}, "
            f"{item['occurred_on'] or str(item['age']) + '살'}) {item['event']}"
        )


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="python memory_store.py", description="기억 DB를 켜고, 채우고, 찾아본다")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("up", help="Docker로 기억 DB를 켜고 준비될 때까지 기다린다")
    sync_cmd = sub.add_parser("sync", help="파일을 DB에 넣는다 (바뀐 카드만 다시 임베딩)")
    sync_cmd.add_argument("families", nargs="*", help="가족 id (비우면 모두)")
    sub.add_parser("status", help="가족별로 무엇이 몇 개 들어 있나")
    show_cmd = sub.add_parser("show", help="그 나이 답장 시점에 부모가 아는 것")
    show_cmd.add_argument("family")
    show_cmd.add_argument("age", type=int)
    search_cmd = sub.add_parser("search", help="편지와 비슷한 기억 카드 찾기")
    search_cmd.add_argument("family")
    search_cmd.add_argument("age", type=int, help="자녀 나이 (= 답장하는 부모 나이)")
    search_cmd.add_argument("text", help="편지 글")
    search_cmd.add_argument("-k", type=int, default=TOP_K, help=f"몇 장 (기본 {TOP_K})")
    sub.add_parser("reset", help="표를 모두 지우고 빈 표를 다시 만든다")
    args = parser.parse_args(argv)

    try:
        if args.command == "up":
            up()
        elif args.command == "sync":
            sync(args.families or None)
            print("다음: python memory_store.py status")
        elif args.command == "status":
            _print_status()
        elif args.command == "show":
            _print_moment(args.family, args.age)
        elif args.command == "search":
            _print_search(args.family, args.age, args.text, args.k)
        elif args.command == "reset":
            reset()
            print("표를 비웠다. python memory_store.py sync로 다시 채운다")
    except (NotConfigured, ConnectionError, OutOfSync, ValueError, FileNotFoundError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
