-- (2026-12-05) @Jaehyun-Byun 기억 DB의 표를 정의하는 파일입니다. memory_store.py가 sync할 때 실행하고, 이 파일이 바뀌면 표를 지우고 새로 만든 뒤 파일에서 다시 채웁니다.
--
-- 한 줄 요약: 답장은 "그 나이의 부모"가 쓰고, 그 부모는 답장 시점(as_of)까지의 일만 안다.
--
-- 가족마다                                         모든 가족이 같이
--   families        부모 한 사람과 자녀 한 사람       era_events   실제 시대 사건 (언제 일어났나)
--   raw_items       전처리 전 원문 (고치지 않음)      era_terms    시대 말과 물건 (언제부터 있었나)
--                                                     era_speech   그 무렵 또래가 쓰던 말 (출처와 함께)
--   letter_threads, letter_exchanges, talk_cards    era_culture  그 무렵 노래와 방송
--                   주고받은 편지와 대화 카드 (지시서 v5)
--   life_periods    나이대별 사는 곳과 하던 일
--   age_snapshots   나이마다 답장 시점과 그때의 삶
--   people          만난 날과 시기별 관계가 붙은 사람
--   voice_profiles  말투 (말버릇은 몇 살부터 쓰는지까지)
--   memory_cards    기억 카드 (일어난 날, 정밀도, 사람, 장소, 시대 사건, 중요도)
--   memory_embeddings  카드 한 장 x 임베딩 모델 하나 = 1024차원 벡터
--   reflections     지금 돌아본 생각. 그 시절의 부모는 모르므로 지시문에 넣지 않는다

CREATE EXTENSION IF NOT EXISTS vector SCHEMA public;

-- 이 파일의 지문. 파일이 바뀌면 memory_store.py가 표를 다시 만든다
CREATE TABLE IF NOT EXISTS store_info (
    key   text PRIMARY KEY,
    value text NOT NULL
);

-- 가족: 답장을 쓰는 부모 한 사람과 편지를 보내는 자녀 한 사람
CREATE TABLE IF NOT EXISTS families (
    family_id              text PRIMARY KEY,                 -- 폴더 이름 앞부분, 예: p02
    parent_name            text NOT NULL,
    relation               text NOT NULL,                    -- 자녀가 부르는 말: 엄마, 아빠
    parent_birth_date      date NOT NULL,
    parent_birth_precision text NOT NULL DEFAULT 'day',      -- day, month, season, year (1974년생만 알면 year)
    death_age              int,                              -- 돌아가셨으면 그때 나이
    child_name             text NOT NULL,
    child_relation         text NOT NULL DEFAULT '',         -- 딸, 아들
    child_birth_date       date,
    profile                jsonb NOT NULL DEFAULT '{}',      -- 고향, 학력, 외모, 성격 (나이 조건 포함)
    cards_hash             text NOT NULL,                    -- 기억 카드 전체의 지문. 실행 폴더의 가족 사본과 맞는지 3단계가 본다
    synced_at              timestamptz NOT NULL DEFAULT now()
);

-- 원본 보관: 전처리 전의 글 (페르소나 문서, 인터뷰 받아쓰기, 일기). 오타까지 그대로 둔다
CREATE TABLE IF NOT EXISTS raw_items (
    family_id    text NOT NULL REFERENCES families ON DELETE CASCADE,
    raw_id       text NOT NULL,
    kind         text NOT NULL,                              -- 페르소나 문서, 인터뷰, 일기, 사진 설명
    title        text NOT NULL DEFAULT '',
    collected_on date,                                       -- 이 원문을 받은 날
    note         text NOT NULL DEFAULT '',
    body         text NOT NULL,
    PRIMARY KEY (family_id, raw_id)
);

-- 삶의 시기: 나이대별로 어디서 무엇을 했나 (큰 그림)
CREATE TABLE IF NOT EXISTS life_periods (
    family_id text NOT NULL REFERENCES families ON DELETE CASCADE,
    age_from  int NOT NULL,
    age_to    int NOT NULL,
    place     text NOT NULL,
    doing     text NOT NULL,
    PRIMARY KEY (family_id, age_from),
    CHECK (age_from <= age_to)
);

-- 나이 스냅샷: 자녀가 이 나이에 편지를 쓰면, 부모는 as_of 날짜의 자신으로 답한다.
-- as_of는 "아는 것의 끝"이다. 3단계는 이 날짜까지 일어난 기억만 꺼낸다.
CREATE TABLE IF NOT EXISTS age_snapshots (
    family_id     text NOT NULL REFERENCES families ON DELETE CASCADE,
    age           int NOT NULL,
    as_of         date NOT NULL,
    title         text NOT NULL,                             -- 예: 지훈이를 낳고 엿새째
    home          text NOT NULL DEFAULT '',
    doing         text NOT NULL DEFAULT '',
    people_now    text NOT NULL DEFAULT '',
    child_stage   text NOT NULL,                             -- 태어나기 전, 배 속, 갓 태어남, 자라는 중
    child_now     text NOT NULL DEFAULT '',
    money         text NOT NULL DEFAULT '',
    on_mind       jsonb NOT NULL DEFAULT '[]',               -- 그때 마음에 걸린 것
    holding_on    jsonb NOT NULL DEFAULT '[]',               -- 그때 버티게 한 것
    days          text NOT NULL DEFAULT '',                  -- 그 무렵의 하루
    writing_scene text NOT NULL DEFAULT '',                  -- 이 답장을 어디서 어떻게 쓰나
    listening     jsonb NOT NULL DEFAULT '[]',               -- 그 무렵 듣던 노래
    sources       jsonb NOT NULL DEFAULT '[]',               -- 근거가 된 기억 카드 id
    PRIMARY KEY (family_id, age)
);

-- 사람: 언제 처음 알았고(first_met), 언제부터 어떤 사이였나(roles)
CREATE TABLE IF NOT EXISTS people (
    family_id           text NOT NULL REFERENCES families ON DELETE CASCADE,
    person_id           text NOT NULL,
    name                text NOT NULL,
    relation            text NOT NULL,
    called              text NOT NULL DEFAULT '',            -- 부모가 그 사람을 부르는 말
    to_child            text NOT NULL DEFAULT '',            -- 자녀에게 그 사람을 말할 때: 외할머니, 네 아빠
    first_met           date,                                -- 비어 있으면 태어날 때부터 안 사람
    first_met_precision text,
    roles               jsonb NOT NULL DEFAULT '[]',         -- [{"since": 날짜, "role": "...", "to_child": "..."}]
    about               text NOT NULL DEFAULT '',            -- 언제나 맞는 설명만 (시기가 있는 일은 카드에)
    PRIMARY KEY (family_id, person_id)
);

-- 말투: 호칭, 서명, 어미, 문체. 말버릇은 몇 살부터 쓰는지(from_age)까지 담는다
CREATE TABLE IF NOT EXISTS voice_profiles (
    family_id text PRIMARY KEY REFERENCES families ON DELETE CASCADE,
    address   text NOT NULL,                                 -- 예: 서연아
    signature text NOT NULL DEFAULT '',                      -- 예: {나이} 살의 엄마가
    voice     jsonb NOT NULL                                 -- voice.json 전체
);

-- 기억 카드: 전처리가 원문을 잘라 만든 기억 한 조각
CREATE TABLE IF NOT EXISTS memory_cards (
    family_id        text NOT NULL REFERENCES families ON DELETE CASCADE,
    card_id          text NOT NULL,
    age              int NOT NULL,                           -- 그때 부모 나이 (연도 차이)
    occurred_on      date,                                   -- 일어난 날 (정밀도 안에서 가장 그럴듯한 날)
    date_precision   text,                                   -- day, month, season, year
    date_note        text NOT NULL DEFAULT '',               -- 날짜를 어떻게 정했나 (추정이면 근거)
    kind             text NOT NULL DEFAULT '사건',           -- 사건, 일상, 사람, 물건, 장소, 노래, 말, 생각, 버릇
    event            text NOT NULL,                          -- 한 줄
    detail           text NOT NULL DEFAULT '',               -- 장면이 보이게 한두 문장
    feeling          text NOT NULL DEFAULT '',               -- 그때의 감정 (지금의 회고가 아니다)
    people           text[] NOT NULL DEFAULT '{}',           -- people.person_id
    places           text[] NOT NULL DEFAULT '{}',
    objects          text[] NOT NULL DEFAULT '{}',
    era_events       text[] NOT NULL DEFAULT '{}',           -- era_events.event_id
    tags             text[] NOT NULL DEFAULT '{}',           -- 편지 주제와 맞추는 말: 취업, 이별, 비교, 출산
    importance       smallint NOT NULL DEFAULT 3 CHECK (importance BETWEEN 1 AND 5),
    visible_to_child boolean NOT NULL DEFAULT true,          -- false면 답장에 쓰지 않는다
    source_date      date,
    source_text      text NOT NULL DEFAULT '',               -- 근거가 된 원문 문장 (raw_items에서 그대로)
    embed_text       text NOT NULL,                          -- 임베딩에 넣은 글
    content_hash     text NOT NULL,                          -- 카드 내용의 지문. 바뀌면 다시 임베딩한다
    PRIMARY KEY (family_id, card_id)
);
CREATE INDEX IF NOT EXISTS memory_cards_by_date ON memory_cards (family_id, occurred_on);

-- 임베딩: 카드 한 장 x 모델 하나. 모델을 바꾸면 그 모델의 줄이 따로 생긴다
CREATE TABLE IF NOT EXISTS memory_embeddings (
    family_id    text NOT NULL,
    card_id      text NOT NULL,
    model        text NOT NULL,                              -- 예: BAAI/bge-m3
    content_hash text NOT NULL,                              -- 임베딩할 때의 카드 지문
    embedding    vector(1024) NOT NULL,
    embedded_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (family_id, card_id, model),
    FOREIGN KEY (family_id, card_id) REFERENCES memory_cards ON DELETE CASCADE
);

-- 지금 돌아본 생각 ("20대의 자신에게 남은 감정"). 그 시절의 부모는 모르는 생각이라 답장 지시문에 넣지 않는다
CREATE TABLE IF NOT EXISTS reflections (
    family_id      text NOT NULL REFERENCES families ON DELETE CASCADE,
    note_id        text NOT NULL,
    about_age_from int,
    about_age_to   int,
    text           text NOT NULL,
    source_text    text NOT NULL DEFAULT '',
    PRIMARY KEY (family_id, note_id)
);

-- 시대 사건: 실제로 일어난 일. 답장 시점 뒤의 사건은 그 시절의 부모가 모른다
CREATE TABLE IF NOT EXISTS era_events (
    event_id       text PRIMARY KEY,
    occurred_on    date NOT NULL,
    date_precision text NOT NULL,
    title          text NOT NULL,
    detail         text NOT NULL DEFAULT '',
    kind           text NOT NULL DEFAULT '사회',
    tags           text[] NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS era_events_by_date ON era_events (occurred_on);

-- 시대 말과 물건: 언제부터 있었나(since), 언제부터 흔했나(common_from). 답장 시점보다 늦게 생긴 말은 쓰지 않는다
CREATE TABLE IF NOT EXISTS era_terms (
    term            text PRIMARY KEY,
    aliases         text[] NOT NULL DEFAULT '{}',
    kind            text NOT NULL,                           -- 기기, 서비스, 제도, 장소, 노래, 유행어
    since           date NOT NULL,
    since_precision text NOT NULL,
    common_from     date,
    until           date,                                    -- 거의 쓰지 않게 된 때
    note            text NOT NULL DEFAULT '',
    instead         text NOT NULL DEFAULT ''                 -- 그 전에는 무엇을 썼나
);

-- 그 무렵 또래가 쓰던 말 (Data_era/era_speech.json): 유행어, PC통신 말, 삐삐 숫자, 이모티콘.
-- since는 처음 쓰인 날이 아니라 쓰였다고 확인한 그때 자료(신문 연말 유행어 정리 등)의 날짜다.
-- 지시서 v4가 답장 시점 전 5년 사이의 말만 넣는다 (지시문은 파일에서 읽고, 이 표는 보관하고 살펴보는 용도)
CREATE TABLE IF NOT EXISTS era_speech (
    text        text PRIMARY KEY,
    means       text NOT NULL,
    kind        text NOT NULL,                               -- 유행어, PC통신 말, 삐삐 숫자, 이모티콘
    since       date NOT NULL,
    since_note  text NOT NULL DEFAULT '',                    -- since를 추정으로 잡았으면 그 까닭
    until       date,                                        -- 거의 쓰지 않게 된 때
    who         text NOT NULL DEFAULT '',                    -- 누가 쓰던 말인가
    how         text NOT NULL DEFAULT '',                    -- 편지에서 어떻게 쓰나
    source      text NOT NULL,                               -- 자료 이름과 날짜
    url         text NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS era_speech_by_date ON era_speech (since);

-- 그 무렵 노래와 방송 (Data_era/era_songs.json, era_culture.json): 가요 순위 1위, 라디오와 진행자, 드라마, 예능, 영화, 유행한 물건.
-- 지시서 v5가 답장 시점에 맞는 것만 넣는다 (지시문은 파일에서 읽고, 이 표는 보관하고 살펴보는 용도)
CREATE TABLE IF NOT EXISTS era_culture (
    kind            text NOT NULL,                           -- 노래, 라디오, 드라마, 예능, 만화, 영화, 물건, 장소, 서비스, 놀이
    name            text NOT NULL,
    by_whom         text NOT NULL DEFAULT '',                -- 가수, 진행자, 방송사, 만든 회사
    since           date NOT NULL,                           -- 노래는 처음 1위를 한 날, 영화는 개봉일
    since_precision text NOT NULL,
    until           date,                                    -- 끝난 날 (그날까지 방송했다)
    detail          text NOT NULL DEFAULT '',
    importance      int NOT NULL DEFAULT 3,
    note            text NOT NULL DEFAULT '',
    source          text NOT NULL,
    url             text NOT NULL DEFAULT '',
    PRIMARY KEY (kind, name, by_whom, since)
);
CREATE INDEX IF NOT EXISTS era_culture_by_date ON era_culture (since);

-- 주고받은 편지 (지시서 v5). 원본은 out/threads/<묶음>/thread.json (letter_thread.py), 아래 표는 검색용 사본이다
CREATE TABLE IF NOT EXISTS letter_threads (
    thread      text PRIMARY KEY,                            -- 편지 묶음 이름 (팩스 서버는 가족 id)
    synced_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS letter_exchanges (
    thread         text NOT NULL REFERENCES letter_threads ON DELETE CASCADE,
    n              int NOT NULL,                             -- 몇 번째로 주고받은 편지인가
    run_id         text NOT NULL DEFAULT '',
    sent_on        date NOT NULL,                            -- 자녀가 보낸 날 (지금)
    as_of          date,                                     -- 답장을 쓴 부모의 날짜 (그 시절)
    parent_age     int NOT NULL,
    letter         text NOT NULL,
    reply          text NOT NULL,
    photo_caption  text NOT NULL DEFAULT '',
    PRIMARY KEY (thread, n)
);

-- 대화 카드: 편지에서 뽑은 질문, 약속, 사실, 마음, 부탁 (9단계 편지 기억이 만든다). 3단계가 이번 편지와 비슷한 것을 찾는다
CREATE TABLE IF NOT EXISTS talk_cards (
    thread        text NOT NULL REFERENCES letter_threads ON DELETE CASCADE,
    card_id       text NOT NULL,                             -- t02_3: 두 번째 편지의 세 번째 카드
    n             int NOT NULL,
    who           text NOT NULL,                             -- child(자녀 편지), parent(부모 답장)
    kind          text NOT NULL,
    text          text NOT NULL,
    open          boolean NOT NULL DEFAULT false,            -- 아직 답을 듣지 못한 질문, 지키지 않은 약속
    content_hash  text NOT NULL,
    PRIMARY KEY (thread, card_id)
);

CREATE TABLE IF NOT EXISTS talk_embeddings (
    thread        text NOT NULL,
    card_id       text NOT NULL,
    model         text NOT NULL,
    content_hash  text NOT NULL,                             -- 이 값이 talk_cards와 다르면 다시 임베딩한다
    embedding     vector(1024) NOT NULL,
    PRIMARY KEY (thread, card_id, model),
    FOREIGN KEY (thread, card_id) REFERENCES talk_cards ON DELETE CASCADE
);

-- 사람이 DB를 열어 볼 때 쓰는 보기: 가족별 기억 카드를 일어난 순서대로, 임베딩이 있는지와 함께
CREATE OR REPLACE VIEW card_timeline AS
SELECT c.family_id, f.parent_name, c.card_id, c.age, c.occurred_on, c.date_precision, c.kind,
       c.event, c.feeling, c.importance, c.era_events,
       EXISTS (SELECT 1 FROM memory_embeddings e
               WHERE e.family_id = c.family_id AND e.card_id = c.card_id) AS embedded
FROM memory_cards c JOIN families f USING (family_id)
ORDER BY c.family_id, c.occurred_on NULLS FIRST, c.card_id;
