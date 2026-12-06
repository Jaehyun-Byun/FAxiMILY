# (2026-11-30) @Gomchiiii Mock 및 SOLAPI 실팩스의 송수신 상태와 공급자 식별자·수신문서 경로를 저장·조회하는 파일입니다.

import re
import sqlite3
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from fastapi import APIRouter, status
from pydantic import BaseModel, Field, field_validator


PROJECT_ROOT = Path(__file__).resolve().parents[3]
FAX_DATABASE_PATH = PROJECT_ROOT / "data" / "fax.db"
FAX_NUMBER_PATTERN = re.compile(r"^\+?[0-9][0-9 -]*$")

router = APIRouter(prefix="/fax/mock", tags=["mock-fax"])
status_router = APIRouter(prefix="/fax", tags=["fax-status"])


class FaxDirection(str, Enum):
    incoming = "incoming"
    outgoing = "outgoing"


class IncomingFaxInput(BaseModel):
    sender_number: str = Field(min_length=3, max_length=30)
    text: str = Field(min_length=1, max_length=10_000)

    @field_validator("sender_number")
    @classmethod
    def validate_sender_number(cls, value: str) -> str:
        return validate_fax_number(value)

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return validate_fax_text(value)


class OutgoingFaxInput(BaseModel):
    recipient_number: str = Field(min_length=3, max_length=30)
    text: str = Field(min_length=1, max_length=10_000)

    @field_validator("recipient_number")
    @classmethod
    def validate_recipient_number(cls, value: str) -> str:
        return validate_fax_number(value)

    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return validate_fax_text(value)


class FaxEventResponse(BaseModel):
    id: int
    direction: FaxDirection
    remote_number: str
    text: str
    status: str
    created_at: datetime
    provider_message_id: str | None = None
    provider_group_id: str | None = None
    provider_file_id: str | None = None
    document_url: str | None = None
    document_path: str | None = None


class AutoReplyRecord(BaseModel):
    provider_file_id: str
    incoming_event_id: int | None = None
    status: str
    recipient_number: str | None = None
    run_id: str | None = None
    outgoing_event_id: int | None = None
    error_message: str | None = None
    updated_at: datetime


def validate_fax_number(value: str) -> str:
    normalized_value = value.strip()
    if not FAX_NUMBER_PATTERN.fullmatch(normalized_value):
        raise ValueError("팩스 번호 형식을 확인해 주세요.")
    return normalized_value


def validate_fax_text(value: str) -> str:
    normalized_value = value.strip()
    if not normalized_value:
        raise ValueError("팩스 텍스트를 입력해 주세요.")
    return normalized_value


def create_fax_event_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS fax_event (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            direction TEXT NOT NULL,
            remote_number TEXT NOT NULL,
            text TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            provider_message_id TEXT,
            provider_group_id TEXT,
            provider_file_id TEXT,
            document_url TEXT,
            document_path TEXT
        )
        """
    )
    existing_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(fax_event)").fetchall()
    }
    for column_name in (
        "provider_message_id",
        "provider_group_id",
        "provider_file_id",
        "document_url",
        "document_path",
    ):
        if column_name not in existing_columns:
            connection.execute(f"ALTER TABLE fax_event ADD COLUMN {column_name} TEXT")


# (2026-11-25) @Gomchiiii 외부 팩스 기록 저장소로 교체할 때 이 이벤트 저장 함수의 구현만 변경합니다.
def save_fax_event(
    direction: FaxDirection,
    remote_number: str,
    text: str,
    event_status: str,
    created_at: datetime,
    provider_message_id: str | None = None,
    provider_group_id: str | None = None,
    provider_file_id: str | None = None,
    document_url: str | None = None,
    document_path: str | None = None,
) -> int:
    FAX_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_event_table(connection)
        cursor = connection.execute(
            """
            INSERT INTO fax_event (
                direction,
                remote_number,
                text,
                status,
                created_at,
                provider_message_id,
                provider_group_id,
                provider_file_id,
                document_url,
                document_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                direction.value,
                remote_number,
                text,
                event_status,
                created_at.isoformat(),
                provider_message_id,
                provider_group_id,
                provider_file_id,
                document_url,
                document_path,
            ),
        )
        event_id = cursor.lastrowid

    if event_id is None:
        raise RuntimeError("팩스 이벤트 ID를 만들지 못했습니다.")
    return event_id


def build_fax_event_response(row: tuple) -> FaxEventResponse:
    return FaxEventResponse(
        id=row[0],
        direction=FaxDirection(row[1]),
        remote_number=row[2],
        text=row[3],
        status=row[4],
        created_at=datetime.fromisoformat(row[5]),
        provider_message_id=row[6],
        provider_group_id=row[7],
        provider_file_id=row[8],
        document_url=row[9],
        document_path=row[10],
    )


# (2026-11-25) @Gomchiiii 외부 팩스 기록 저장소로 교체할 때 이 이벤트 목록 조회 함수의 구현만 변경합니다.
def list_fax_events(limit: int | None = None) -> list[FaxEventResponse]:
    if not FAX_DATABASE_PATH.exists():
        return []

    query = """
        SELECT id, direction, remote_number, text, status, created_at,
               provider_message_id, provider_group_id, provider_file_id,
               document_url, document_path
        FROM fax_event
        ORDER BY created_at DESC, id DESC
    """
    parameters: tuple = ()
    if limit is not None:
        query += " LIMIT ?"
        parameters = (limit,)

    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_event_table(connection)
        rows = connection.execute(query, parameters).fetchall()

    return [build_fax_event_response(row) for row in rows]


def get_fax_event(event_id: int) -> FaxEventResponse | None:
    if not FAX_DATABASE_PATH.exists():
        return None
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_event_table(connection)
        row = connection.execute(
            """
            SELECT id, direction, remote_number, text, status, created_at,
                   provider_message_id, provider_group_id, provider_file_id,
                   document_url, document_path
            FROM fax_event
            WHERE id = ?
            """,
            (event_id,),
        ).fetchone()
    return build_fax_event_response(row) if row else None


def get_fax_event_by_provider_file_id(
    provider_file_id: str,
) -> FaxEventResponse | None:
    if not FAX_DATABASE_PATH.exists():
        return None
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_event_table(connection)
        row = connection.execute(
            """
            SELECT id, direction, remote_number, text, status, created_at,
                   provider_message_id, provider_group_id, provider_file_id,
                   document_url, document_path
            FROM fax_event
            WHERE provider_file_id = ?
            """,
            (provider_file_id,),
        ).fetchone()
    return build_fax_event_response(row) if row else None


def save_provider_fax_event(
    direction: FaxDirection,
    remote_number: str,
    text: str,
    event_status: str,
    created_at: datetime,
    *,
    provider_file_id: str,
    document_url: str | None = None,
) -> bool:
    FAX_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_event_table(connection)
        existing = connection.execute(
            "SELECT id FROM fax_event WHERE provider_file_id = ?",
            (provider_file_id,),
        ).fetchone()
        if existing:
            if document_url:
                connection.execute(
                    """
                    UPDATE fax_event
                    SET document_url = COALESCE(document_url, ?)
                    WHERE id = ?
                    """,
                    (document_url, existing[0]),
                )
            return False
    save_fax_event(
        direction=direction,
        remote_number=remote_number,
        text=text,
        event_status=event_status,
        created_at=created_at,
        provider_file_id=provider_file_id,
        document_url=document_url,
    )
    return True


def update_fax_event_status(provider_message_id: str, event_status: str) -> bool:
    if not FAX_DATABASE_PATH.exists():
        return False
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_event_table(connection)
        cursor = connection.execute(
            "UPDATE fax_event SET status = ? WHERE provider_message_id = ?",
            (event_status, provider_message_id),
        )
        return cursor.rowcount > 0


def update_fax_event_document_path(provider_file_id: str, document_path: str) -> bool:
    if not FAX_DATABASE_PATH.exists():
        return False
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_event_table(connection)
        cursor = connection.execute(
            "UPDATE fax_event SET document_path = ? WHERE provider_file_id = ?",
            (document_path, provider_file_id),
        )
        return cursor.rowcount > 0


def create_fax_auto_reply_table(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS fax_auto_reply (
            provider_file_id TEXT PRIMARY KEY,
            incoming_event_id INTEGER,
            status TEXT NOT NULL,
            recipient_number TEXT,
            run_id TEXT,
            outgoing_event_id INTEGER,
            error_message TEXT,
            updated_at TEXT NOT NULL
        )
        """
    )


def _build_auto_reply_record(row: tuple) -> AutoReplyRecord:
    return AutoReplyRecord(
        provider_file_id=row[0],
        incoming_event_id=row[1],
        status=row[2],
        recipient_number=row[3],
        run_id=row[4],
        outgoing_event_id=row[5],
        error_message=row[6],
        updated_at=datetime.fromisoformat(row[7]),
    )


def claim_auto_reply(
    provider_file_id: str,
    *,
    status: str,
    incoming_event_id: int | None = None,
    recipient_number: str | None = None,
    updated_at: datetime | None = None,
) -> bool:
    """같은 provider_file_id를 단 한 번만 선점해 중복 자동 회신을 원천 차단한다."""
    FAX_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    timestamp = (updated_at or datetime.now(timezone.utc)).isoformat()
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_auto_reply_table(connection)
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO fax_auto_reply (
                provider_file_id,
                incoming_event_id,
                status,
                recipient_number,
                updated_at
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (provider_file_id, incoming_event_id, status, recipient_number, timestamp),
        )
        return cursor.rowcount > 0


def get_auto_reply(provider_file_id: str) -> AutoReplyRecord | None:
    if not FAX_DATABASE_PATH.exists():
        return None
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_auto_reply_table(connection)
        row = connection.execute(
            """
            SELECT provider_file_id, incoming_event_id, status, recipient_number,
                   run_id, outgoing_event_id, error_message, updated_at
            FROM fax_auto_reply
            WHERE provider_file_id = ?
            """,
            (provider_file_id,),
        ).fetchone()
    return _build_auto_reply_record(row) if row else None


def update_auto_reply(
    provider_file_id: str,
    *,
    status: str,
    recipient_number: str | None = None,
    run_id: str | None = None,
    outgoing_event_id: int | None = None,
    error_message: str | None = None,
    updated_at: datetime | None = None,
) -> None:
    FAX_DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    timestamp = (updated_at or datetime.now(timezone.utc)).isoformat()
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_auto_reply_table(connection)
        connection.execute(
            """
            UPDATE fax_auto_reply
            SET status = ?,
                recipient_number = COALESCE(?, recipient_number),
                run_id = COALESCE(?, run_id),
                outgoing_event_id = COALESCE(?, outgoing_event_id),
                error_message = ?,
                updated_at = ?
            WHERE provider_file_id = ?
            """,
            (
                status,
                recipient_number,
                run_id,
                outgoing_event_id,
                error_message,
                timestamp,
                provider_file_id,
            ),
        )


def list_auto_replies(limit: int = 20) -> list[AutoReplyRecord]:
    if not FAX_DATABASE_PATH.exists():
        return []
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_auto_reply_table(connection)
        rows = connection.execute(
            """
            SELECT provider_file_id, incoming_event_id, status, recipient_number,
                   run_id, outgoing_event_id, error_message, updated_at
            FROM fax_auto_reply
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [_build_auto_reply_record(row) for row in rows]


def delete_auto_reply(provider_file_id: str) -> bool:
    """실패한 자동 회신 기록을 지워 다음 폴링에서 다시 시도할 수 있게 한다."""
    if not FAX_DATABASE_PATH.exists():
        return False
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_auto_reply_table(connection)
        cursor = connection.execute(
            "DELETE FROM fax_auto_reply WHERE provider_file_id = ?",
            (provider_file_id,),
        )
        return cursor.rowcount > 0


def mark_existing_incoming_as_skipped(updated_at: datetime | None = None) -> int:
    """이미 로컬 DB에 저장된 기존 수신 팩스들은 자동 회신 대상에서 제외한다."""
    if not FAX_DATABASE_PATH.exists():
        return 0
    timestamp = (updated_at or datetime.now(timezone.utc)).isoformat()
    with sqlite3.connect(FAX_DATABASE_PATH) as connection:
        create_fax_event_table(connection)
        create_fax_auto_reply_table(connection)
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO fax_auto_reply (
                provider_file_id,
                incoming_event_id,
                status,
                updated_at
            )
            SELECT provider_file_id, id, 'skipped_existing', ?
            FROM fax_event
            WHERE direction = 'incoming' AND provider_file_id IS NOT NULL
            """,
            (timestamp,),
        )
        return max(0, cursor.rowcount)


# (2026-11-25) @Gomchiiii 실제 인터넷 팩스 API를 연동할 때 이 Mock 발송 함수의 구현만 변경합니다.
def send_with_mock_provider(recipient_number: str, text: str) -> str:
    return "mock_sent"


@router.post(
    "/send",
    response_model=FaxEventResponse,
    status_code=status.HTTP_201_CREATED,
)
def send_mock_fax(outgoing_fax: OutgoingFaxInput) -> FaxEventResponse:
    try:
        provider_status = send_with_mock_provider(
            outgoing_fax.recipient_number,
            outgoing_fax.text,
        )
    except Exception:
        provider_status = "failed"
    created_at = datetime.now(timezone.utc)
    event_id = save_fax_event(
        direction=FaxDirection.outgoing,
        remote_number=outgoing_fax.recipient_number,
        text=outgoing_fax.text,
        event_status=provider_status,
        created_at=created_at,
    )
    return FaxEventResponse(
        id=event_id,
        direction=FaxDirection.outgoing,
        remote_number=outgoing_fax.recipient_number,
        text=outgoing_fax.text,
        status=provider_status,
        created_at=created_at,
    )


@status_router.get("/events", response_model=list[FaxEventResponse])
def get_fax_events() -> list[FaxEventResponse]:
    return list_fax_events()
