# (2026-11-29) @Jaehyun-Byun 테스트가 inkback 폴더의 모듈을 찾게 하고, 여러 테스트가 같이 쓰는 시험 재료(가족, 실행 폴더, 가짜 Claude)를 만드는 파일입니다.

import json
import os
import sys
import uuid
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import claude_api  # noqa: E402
import config  # noqa: E402,F401  (.env를 읽는다)
import materials_loader  # noqa: E402
import run_folder  # noqa: E402
import data_shapes  # noqa: E402

# 기억 DB 주소: .env를 읽은 직후에 잡아 둔다. 테스트마다 환경에서 빼므로(no_memory_db) memorydb만 이 값을 다시 넣는다
MEMORY_DB = os.getenv("INKBACK_MEMORY_DB", "")

# .env에 무엇이 있든 테스트는 같은 설정으로 돈다
SETTINGS = data_shapes.Settings(reply_prompt="reply_v1.txt", effort="high", photo="auto")
FAKE = SETTINGS.model_copy(update={"fake": True})  # 가짜 모드: Claude 대신 단계의 예시 답
LETTER_TEXT = "엄마, 나 요즘 취업 때문에 잠이 안 와."
CARD = {"id": "m_017", "age": 25, "event": "은행 원서 6번 탈락", "feeling": "막막함"}


def make_family(**changes) -> data_shapes.Family:
    """시험용 가족: 1970년생 김영희(엄마)와 딸 민지. 칸을 바꿔 여러 경우를 만든다."""
    data = {
        "family_id": "t01",
        "parent_name": "김영희",
        "relation": "엄마",
        "parent_birth_date": "1970-05-01",
        "death_age": None,
        "child_name": "민지",
        "life": [{"age_from": 23, "age_to": 27, "place": "신림동 자취방", "doing": "은행 취업 준비"}],
        "voice": {"address": "민지야", "endings": ["~했지", "~거든"], "samples": ["밥은 꼭 챙겨 먹어."]},
        "memories": [CARD],
    }
    return data_shapes.Family.model_validate({**data, **changes})


def make_request(**changes) -> data_shapes.Request:
    """시험용 주문서: t01 가족의 25살 자녀가 2026-12-04에 보낸 편지."""
    data = {"family_id": "t01", "child_age": 25, "sent_on": date(2026, 12, 4), "source": "test", "settings": SETTINGS}
    return data_shapes.Request.model_validate({**data, **changes})


def pytest_configure(config):
    config.addinivalue_line("markers", "memorydb: 기억 DB(Docker)가 켜져 있어야 도는 테스트. 꺼져 있으면 건너뛴다")


# 시험 전용 가족 (2026-12-10): 데모에서 뺀 p99 박선영(58살에 떠난 엄마, 스냅샷 없음)을 여기 두고 테스트에서만 찾게 한다.
# 가정 모드와 스냅샷 없는 가족처럼 데모 두 가족(김미정, 이순영)으로는 시험할 수 없는 길을 지킨다
FIXTURE_FAMILIES = Path(__file__).resolve().parent / "fixtures" / "families"


@pytest.fixture(autouse=True)
def fixture_families(monkeypatch):
    """테스트에서는 tests/fixtures/families의 가족(p99)도 찾는다."""
    monkeypatch.setattr(materials_loader, "FAMILY_DIRS", (*materials_loader.FAMILY_DIRS, FIXTURE_FAMILIES))


@pytest.fixture(autouse=True)
def no_real_api_key(monkeypatch):
    """어떤 테스트도 진짜 API를 부르지 않게 .env의 키를 뺀다. 가짜 Claude가 필요하면 fake_claude를 쓴다.

    이미지 모델 키(GEMINI_API_KEY)도 뺀다: 7단계 사진 부록은 테스트에서 늘 대역(사진 자리)이 돈다 (그림 한 장에 돈이 든다).
    """
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    # 키를 다시 넣는 테스트(7단계 사진)에서도 8단계 손글씨 다듬기(Gemini)는 돌지 않게 끈다 (2026-12-10)
    monkeypatch.setattr(config, "RESTYLE", False)


@pytest.fixture(autouse=True)
def threads_dir(tmp_path, monkeypatch):
    """편지 묶음이 out/threads 대신 임시 폴더에 쌓이게 한다 (진짜 묶음을 건드리지 않는다). 사진은 3통에 한 번꼴로 맞춘다."""
    monkeypatch.setattr(config, "THREADS_DIR", tmp_path / "threads")
    monkeypatch.setattr(config, "PHOTO_EVERY", 3)
    return tmp_path / "threads"


@pytest.fixture(autouse=True)
def no_memory_db(monkeypatch):
    """테스트는 기본으로 기억 DB 없이 돈다 (3단계는 대역). DB가 필요한 테스트는 memorydb를 쓴다."""
    monkeypatch.delenv("INKBACK_MEMORY_DB", raising=False)
    monkeypatch.delenv("INKBACK_MEMORY_SCHEMA", raising=False)


@pytest.fixture(scope="session")
def memory_db_problem() -> str:
    """기억 DB에 접속할 수 없는 까닭 (되면 빈 글자). 꺼져 있으면 기다리는 데 몇 초씩 걸려서 테스트 실행마다 한 번만 본다."""
    if not MEMORY_DB:
        return "기억 DB 주소가 없다 (.env의 INKBACK_MEMORY_DB)"
    try:
        import psycopg
    except ImportError:
        return "psycopg가 없다 (pip install -r requirements.txt)"
    try:
        psycopg.connect(MEMORY_DB, connect_timeout=5).close()
    except psycopg.OperationalError:
        return "기억 DB에 접속하지 못했다. Docker Desktop을 켜고 python memory_store.py up을 한다"
    return ""


@pytest.fixture
def memorydb(monkeypatch, memory_db_problem):
    """임시 스키마 하나를 쓰는 기억 DB. 진짜 표(public)는 건드리지 않고 끝나면 스키마째 지운다.

    임베딩은 내려받기 없는 가짜(HashEmbedder)로 바꾼다. DB가 꺼져 있거나 주소가 없으면 그 테스트는 건너뛴다.
    """
    import memory_store

    if memory_db_problem:
        pytest.skip(memory_db_problem)
    schema = f"test_{uuid.uuid4().hex[:12]}"
    monkeypatch.setenv("INKBACK_MEMORY_DB", MEMORY_DB)
    monkeypatch.setenv("INKBACK_MEMORY_SCHEMA", schema)
    fake = memory_store.HashEmbedder()
    monkeypatch.setattr(memory_store, "default_embedder", lambda: fake)
    yield memory_store
    with memory_store.connect() as conn:
        conn.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
        conn.commit()


# 날짜가 있는 시험 가족: 1971년생 최은숙(엄마)과 1997-09-03에 태어난 아들 서윤.
# 26살 답장 시점(1997-09-09)에는 두 달 뒤의 IMF(m_4)와 이듬해의 실직(m_5)을 모른다.
DATED_FAMILY = {
    "profile.json": {
        "parent_name": "최은숙",
        "relation": "엄마",
        "parent_birth_date": "1971-01-01",
        "parent_birth_precision": "year",
        "child_name": "서윤",
        "child_relation": "아들",
        "child_birth_date": "1997-09-03",
        "life": [{"age_from": 19, "age_to": 27, "place": "청주", "doing": "은행 창구 직원"}],
    },
    "voice.json": {"address": "서윤아", "signature": "{나이} 살의 엄마가"},
    "memories.json": [
        {"id": "m_1", "age": 19, "occurred_on": "1990-01-08", "date_precision": "day", "event": "은행 창구에 첫 출근했다", "importance": 4},
        {"id": "m_2", "age": 26, "occurred_on": "1997-09-03", "date_precision": "day", "event": "서윤이를 낳았다", "importance": 5},
        {"id": "m_3", "age": 26, "occurred_on": "1997-09-07", "date_precision": "season", "event": "TV의 기아자동차 위기 뉴스를 흘려들었다"},
        {"id": "m_4", "age": 26, "occurred_on": "1997-11-21", "date_precision": "day", "event": "IMF가 터졌다. 은행이 흔들렸다", "importance": 5},
        {"id": "m_5", "age": 27, "occurred_on": "1998-06-29", "date_precision": "day", "event": "은행이 퇴출되어 회사에서 잘렸다", "importance": 5},
        {"id": "m_6", "age": 25, "occurred_on": "1996-04-14", "date_precision": "day", "event": "결혼식을 올렸다", "visible_to_child": False},
    ],
    "snapshots.json": [
        {"age": 26, "as_of": "1997-09-09", "title": "서윤이를 낳고 엿새째", "child_stage": "갓 태어남", "sources": ["m_2", "m_3"]},
        {"age": 27, "as_of": "1998-07-20", "title": "실직한 여름", "child_stage": "자라는 중", "sources": ["m_5"]},
    ],
}


def write_family_folder(base: Path, folder: str = "t09_최은숙", files: dict | None = None) -> Path:
    """가족 폴더를 파일로 만든다 (기본은 DATED_FAMILY). 이미 있으면 파일을 덮어쓴다."""
    path = base / folder
    path.mkdir(parents=True, exist_ok=True)
    for name, data in (files or DATED_FAMILY).items():
        (path / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.fixture
def dated_family(tmp_path, monkeypatch):
    """가족을 Data_families(demo)/ 대신 임시 폴더에서 읽게 하고, 그 안에 DATED_FAMILY(t09)를 만든다. 폴더를 돌려준다."""
    base = tmp_path / "families"
    monkeypatch.setattr(materials_loader, "FAMILY_DIRS", (base,))
    return write_family_folder(base)


@pytest.fixture
def runs_dir(tmp_path, monkeypatch):
    """실행 폴더가 out/runs 대신 임시 폴더에 생기게 한다."""
    monkeypatch.setattr(run_folder, "RUNS_DIR", tmp_path / "runs")
    return tmp_path / "runs"


@pytest.fixture
def new_run(runs_dir):
    """주문서, 가족 사본, 글 편지를 넣은 새 실행 폴더를 만드는 함수.

    new_run(child_age=30, death_age=58)  주문서의 자녀 나이, 가족의 떠난 나이처럼 칸을 바꿔 부른다
    new_run(thread="t01", sent_on=date(2026, 12, 11))  편지 묶음으로 이어 보내기 (보낸 날을 바꿔 가며)
    """

    def make(*, child_age=25, letter_text=LETTER_TEXT, settings=SETTINGS, thread="", sent_on=date(2026, 12, 4), **family_changes):
        request = make_request(child_age=child_age, settings=settings, thread=thread, sent_on=sent_on)
        return run_folder.create(request, make_family(**family_changes), letter_text=letter_text)

    return make


class FakeClaude:
    """진짜 Claude 대신 정해 둔 답을 돌려주고, 받은 요청을 모두 적어 둔다."""

    def __init__(self):
        self.requests: list[dict] = []
        self.answers: list = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._parse))

    def answer(self, parsed=None, *, stop_reason="end_turn", tokens=(1000, 300), model="claude-opus-5-5"):
        """다음 호출에 돌려줄 답을 정한다."""
        self.answers.append(
            SimpleNamespace(
                stop_reason=stop_reason,
                stop_details=SimpleNamespace(category=None) if stop_reason == "refusal" else None,
                parsed_output=parsed,
                model=model,
                usage=SimpleNamespace(input_tokens=tokens[0], output_tokens=tokens[1]),
            )
        )

    def _parse(self, **request):
        self.requests.append(request)
        return self.answers.pop(0)


@pytest.fixture
def fake_claude(monkeypatch):
    """claude.py가 진짜 API 대신 FakeClaude를 부르게 한다 (API 키도 가짜로 넣는다)."""
    fake = FakeClaude()
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(claude_api.anthropic, "Anthropic", lambda: fake)
    return fake
