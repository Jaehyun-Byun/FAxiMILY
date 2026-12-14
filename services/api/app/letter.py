# (2026-11-25) @Gomchiiii 임의 한국어 답장의 생성·보관·목록·상세 조회를 제공하며 향후 LLM API와 저장소를 교체할 수 있는 MVP 기능 파일입니다.

import secrets
import sqlite3
import json
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool


PROJECT_ROOT = Path(__file__).resolve().parents[3]
LETTER_DATABASE_PATH = PROJECT_ROOT / "data" / "archive.db"
INKBACK_DIRECTORY = PROJECT_ROOT / "inkback"

router = APIRouter(prefix="/letters", tags=["letters"])

RANDOM_REPLIES = (
    "오늘 하루도 네가 웃을 일이 많았으면 좋겠다.",
    "서두르지 않아도 괜찮으니 네 속도로 걸어가렴.",
    "힘든 일이 있었다면 오늘은 조금 쉬어도 괜찮다.",
    "작은 기쁨 하나가 네 하루를 따뜻하게 해주길 바란다.",
    "언제나 네 편이 있다는 것을 잊지 않았으면 좋겠다.",
    "오늘의 경험도 언젠가 너에게 좋은 이야기가 될 거야.",
    "밥 잘 챙겨 먹고 몸과 마음을 모두 아껴주렴.",
    "네가 선택한 길을 믿고 한 걸음씩 나아가면 좋겠다.",
)


class GeneratedLetterResponse(BaseModel):
    id: int
    content: str
    generated_at: datetime


class InkbackLetterInput(BaseModel):
    content: str
    family_id: str = "p01"
    child_age: int = 25


class InkbackLetterResponse(GeneratedLetterResponse):
    run_id: str
    image_file: str


class InkbackFaxInput(BaseModel):
    event_id: int
    family_id: str = "p01"
    child_age: int = 25


class ArchivedLetterListItem(BaseModel):
    id: int
    content_preview: str
    generated_at: datetime


# (2026-11-25) @Gomchiiii 외부 LLM API를 연동할 때 이 임의 문장 생성 함수의 구현만 변경합니다.
def generate_random_reply() -> str:
    return secrets.choice(RANDOM_REPLIES)


def generate_inkback_reply(request: InkbackLetterInput) -> dict[str, str]:
    return run_inkback(request.model_dump())


def generate_inkback_fax_reply(request: InkbackFaxInput, document_path: Path) -> dict[str, str]:
    tif_backup = document_path.with_suffix(".tif")
    source_path = tif_backup if tif_backup.is_file() else document_path
    return run_inkback(
        {
            "fax_path": str(source_path),
            "family_id": request.family_id,
            "child_age": request.child_age,
        }
    )


def run_inkback(
    payload: dict[str, object],
    *,
    cancel_event: threading.Event | None = None,
) -> dict[str, str]:
    process = subprocess.Popen(
        [sys.executable, "api_generate.py"],
        cwd=INKBACK_DIRECTORY,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert process.stdin is not None and process.stdout is not None and process.stderr is not None
    try:
        process.stdin.write(json.dumps(payload, ensure_ascii=False))
        process.stdin.close()
    except OSError:
        pass

    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []

    def _drain(stream, bucket: list[str]) -> None:
        try:
            bucket.append(stream.read())
        except OSError:
            pass

    t_out = threading.Thread(target=_drain, args=(process.stdout, stdout_chunks), daemon=True)
    t_err = threading.Thread(target=_drain, args=(process.stderr, stderr_chunks), daemon=True)
    t_out.start()
    t_err.start()

    deadline = time.monotonic() + 300.0
    while process.poll() is None:
        if cancel_event is not None and cancel_event.is_set():
            try:
                process.terminate()
                process.wait(timeout=2.0)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
            raise RuntimeError("사용자 리셋 요청으로 처리가 중단되었습니다.")
        if time.monotonic() > deadline:
            try:
                process.kill()
            except Exception:
                pass
            raise RuntimeError("Inkback 실행 시간이 초과되었습니다 (300초).")
        time.sleep(0.2)

    t_out.join(timeout=2.0)
    t_err.join(timeout=2.0)
    raw_stdout = "".join(stdout_chunks).strip()
    raw_stderr = "".join(stderr_chunks).strip()

    if process.returncode != 0:
        detail = raw_stderr.splitlines()[-1] if raw_stderr else "Inkback 실행에 실패했습니다."
        raise RuntimeError(detail)
    try:
        result = json.loads(raw_stdout)
    except json.JSONDecodeError as error:
        last_line = raw_stdout.splitlines()[-1] if raw_stdout else ""
        try:
            result = json.loads(last_line)
        except json.JSONDecodeError:
            raise RuntimeError("Inkback 결과를 읽지 못했습니다.") from error
    if not all(isinstance(result.get(key), str) and result[key] for key in ("run_id", "content", "image_file")):
        raise RuntimeError("Inkback 결과가 올바르지 않습니다.")
    return result


def get_received_fax_source(event_id: int) -> Path:
    from app import fax
    from app import solapi_fax

    event = fax.get_fax_event(event_id)
    if event is None or event.direction != fax.FaxDirection.incoming or not event.document_path:
        raise HTTPException(status_code=404, detail="사용할 수 있는 수신 팩스 문서를 찾지 못했습니다.")
    document_path = Path(event.document_path).resolve()
    allowed_directory = solapi_fax.RECEIVED_FAX_DIRECTORY.resolve()
    if document_path.parent != allowed_directory or not document_path.is_file():
        raise HTTPException(status_code=404, detail="사용할 수 있는 수신 팩스 문서를 찾지 못했습니다.")
    return document_path


def create_letter_archive_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS generated_letter (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            generated_at TEXT NOT NULL
        )
        """
    )


# (2026-11-25) @Gomchiiii 외부 보관 저장소로 교체할 때 이 편지 저장 함수의 구현만 변경합니다.
def save_generated_reply(content: str, generated_at: datetime) -> int:
    LETTER_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(LETTER_DATABASE_PATH) as connection:
        create_letter_archive_table(connection)
        cursor = connection.execute(
            """
            INSERT INTO generated_letter (content, generated_at)
            VALUES (?, ?)
            """,
            (content, generated_at.isoformat()),
        )
        letter_id = cursor.lastrowid

    if letter_id is None:
        raise RuntimeError("생성된 편지 ID를 만들지 못했습니다.")
    return letter_id


# (2026-11-25) @Gomchiiii 외부 보관 저장소로 교체할 때 이 편지 목록 조회 함수의 구현만 변경합니다.
def list_archived_replies() -> list[ArchivedLetterListItem]:
    if not LETTER_DATABASE_PATH.exists():
        return []

    with sqlite3.connect(LETTER_DATABASE_PATH) as connection:
        create_letter_archive_table(connection)
        rows = connection.execute(
            """
            SELECT id, content, generated_at
            FROM generated_letter
            ORDER BY generated_at DESC, id DESC
            """
        ).fetchall()

    return [
        ArchivedLetterListItem(
            id=row[0],
            content_preview=(
                row[1] if len(row[1]) <= 80 else f"{row[1][:80]}…"
            ),
            generated_at=datetime.fromisoformat(row[2]),
        )
        for row in rows
    ]


# (2026-11-25) @Gomchiiii 외부 보관 저장소로 교체할 때 이 편지 상세 조회 함수의 구현만 변경합니다.
def get_archived_reply(letter_id: int) -> GeneratedLetterResponse | None:
    if not LETTER_DATABASE_PATH.exists():
        return None

    with sqlite3.connect(LETTER_DATABASE_PATH) as connection:
        create_letter_archive_table(connection)
        row = connection.execute(
            """
            SELECT id, content, generated_at
            FROM generated_letter
            WHERE id = ?
            """,
            (letter_id,),
        ).fetchone()

    if row is None:
        return None
    return GeneratedLetterResponse(
        id=row[0],
        content=row[1],
        generated_at=datetime.fromisoformat(row[2]),
    )


@router.get("", response_model=list[ArchivedLetterListItem])
def get_archived_replies() -> list[ArchivedLetterListItem]:
    return list_archived_replies()


@router.get("/{letter_id}", response_model=GeneratedLetterResponse)
def get_archived_reply_detail(letter_id: int) -> GeneratedLetterResponse:
    archived_reply = get_archived_reply(letter_id)
    if archived_reply is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="보관된 편지를 찾을 수 없습니다.",
        )
    return archived_reply


@router.post("", response_model=GeneratedLetterResponse, status_code=status.HTTP_201_CREATED)
def generate_and_archive_reply() -> GeneratedLetterResponse:
    content = generate_random_reply()
    generated_at = datetime.now(timezone.utc)
    letter_id = save_generated_reply(content, generated_at)

    return GeneratedLetterResponse(
        id=letter_id,
        content=content,
        generated_at=generated_at,
    )


@router.post(
    "/inkback",
    response_model=InkbackLetterResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_and_archive_inkback_reply(request: InkbackLetterInput) -> InkbackLetterResponse:
    if not request.content.strip():
        raise HTTPException(status_code=422, detail="편지 내용을 입력해 주세요.")
    try:
        result = await run_in_threadpool(generate_inkback_reply, request)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    generated_at = datetime.now(timezone.utc)
    letter_id = save_generated_reply(result["content"], generated_at)
    return InkbackLetterResponse(
        id=letter_id,
        content=result["content"],
        generated_at=generated_at,
        run_id=result["run_id"],
        image_file=result["image_file"],
    )


@router.post(
    "/inkback/from-fax",
    response_model=InkbackLetterResponse,
    status_code=status.HTTP_201_CREATED,
)
async def generate_and_archive_inkback_fax_reply(request: InkbackFaxInput) -> InkbackLetterResponse:
    document_path = get_received_fax_source(request.event_id)
    try:
        result = await run_in_threadpool(generate_inkback_fax_reply, request, document_path)
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    generated_at = datetime.now(timezone.utc)
    letter_id = save_generated_reply(result["content"], generated_at)
    return InkbackLetterResponse(
        id=letter_id,
        content=result["content"],
        generated_at=generated_at,
        run_id=result["run_id"],
        image_file=result["image_file"],
    )
