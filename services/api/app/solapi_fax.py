# (2026-11-30) @Gomchiiii SOLAPI 실발송·수신함 동기화와 수신 TIFF의 PDF 변환을 제공하는 FastAPI 라우터 파일입니다.

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request, status
from PIL import Image, ImageSequence, UnidentifiedImageError
from pydantic import BaseModel
from starlette.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app import fax
from app.solapi import (
    MAX_FAX_FILE_SIZE,
    SolapiApiError,
    SolapiClient,
    SolapiConfigurationError,
    SolapiSettings,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]
RECEIVED_FAX_DIRECTORY = PROJECT_ROOT / "data" / "faxes" / "incoming"
INKBACK_RUNS_DIRECTORY = PROJECT_ROOT / "inkback" / "out" / "runs"
GENERATED_REPLY_FILE_NAMES = ("fax_out.tiff", "reply.jpg")
WEBHOOK_TOLERANCE_SECONDS = 300

router = APIRouter(prefix="/fax", tags=["solapi-fax"])


class SolapiConfigurationResponse(BaseModel):
    api_key_configured: bool
    api_secret_configured: bool
    fax_number_configured: bool
    webhook_secret_configured: bool
    webhook_path: str


class SolapiFaxSendResponse(BaseModel):
    event: fax.FaxEventResponse
    provider_group_id: str
    provider_message_id: str


class GeneratedFaxDocumentResponse(BaseModel):
    run_id: str
    file_name: str
    size: int
    generated_at: datetime


class SolapiWebhookResponse(BaseModel):
    accepted: int


class SolapiInboxSyncResponse(BaseModel):
    scanned: int
    added: int
    existing: int
    skipped: int
    downloads_queued: int


def list_generated_fax_documents() -> list[GeneratedFaxDocumentResponse]:
    if not INKBACK_RUNS_DIRECTORY.is_dir():
        return []

    documents: list[GeneratedFaxDocumentResponse] = []
    for run_directory in INKBACK_RUNS_DIRECTORY.iterdir():
        if not run_directory.is_dir():
            continue
        document_path = next(
            (run_directory / name for name in GENERATED_REPLY_FILE_NAMES if (run_directory / name).is_file()),
            None,
        )
        if document_path is None:
            continue
        stat = document_path.stat()
        documents.append(
            GeneratedFaxDocumentResponse(
                run_id=run_directory.name,
                file_name=document_path.name,
                size=stat.st_size,
                generated_at=datetime.fromtimestamp(stat.st_mtime, timezone.utc),
            )
        )
    return sorted(documents, key=lambda item: item.generated_at, reverse=True)


def get_generated_fax_document(run_id: str) -> Path:
    if not run_id or Path(run_id).name != run_id or run_id in {".", ".."}:
        raise HTTPException(status_code=404, detail="생성된 답장 이미지를 찾지 못했습니다.")

    expected_parent = (INKBACK_RUNS_DIRECTORY / run_id).resolve()
    runs_directory = INKBACK_RUNS_DIRECTORY.resolve()
    if expected_parent.parent != runs_directory:
        raise HTTPException(status_code=404, detail="생성된 답장 이미지를 찾지 못했습니다.")
    for file_name in GENERATED_REPLY_FILE_NAMES:
        document_path = (expected_parent / file_name).resolve()
        if document_path.parent == expected_parent and document_path.is_file():
            return document_path
    raise HTTPException(status_code=404, detail="생성된 답장 이미지를 찾지 못했습니다.")


def verify_solapi_webhook_signature(
    secret: str,
    signature_header: str,
    raw_body: bytes,
    *,
    now: float | None = None,
) -> bool:
    parts: dict[str, str] = {}
    for item in signature_header.split(","):
        key, separator, value = item.partition("=")
        if separator:
            parts[key.strip()] = value.strip()

    try:
        timestamp = int(parts.get("t", ""))
    except ValueError:
        return False
    current_time = now if now is not None else time.time()
    if abs(current_time - timestamp) > WEBHOOK_TOLERANCE_SECONDS:
        return False

    signing_key = hashlib.sha1(secret.encode("utf-8")).hexdigest().encode("ascii")
    expected = hmac.new(
        signing_key,
        f"{timestamp}.".encode("ascii") + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, parts.get("v1", ""))


def parse_received_at(value: object) -> datetime:
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            pass
    return datetime.now(timezone.utc)


def is_pdf_document(content: bytes) -> bool:
    return content.startswith(b"%PDF-")


def is_tiff_document(content: bytes) -> bool:
    return content.startswith((b"II*\x00", b"MM\x00*"))


def _normalize_tiff_aspect(frame: Image.Image, default_dpi: tuple[float, float]) -> tuple[Image.Image, float]:
    """표준 팩스(204x98 dpi)처럼 가로·세로 DPI가 다른 TIFF를 정배율 A4로 편다."""
    raw_dpi = frame.info.get("dpi") or default_dpi
    try:
        dpi_x, dpi_y = float(raw_dpi[0] or 200), float(raw_dpi[1] or 200)
    except (TypeError, ValueError, IndexError):
        dpi_x, dpi_y = 200.0, 200.0
    rgb = frame.copy().convert("RGB")
    if dpi_x > 0 and dpi_y > 0 and abs(dpi_x - dpi_y) / max(dpi_x, dpi_y) > 0.15:
        if dpi_x > dpi_y:
            new_height = max(1, round(rgb.height * (dpi_x / dpi_y)))
            rgb = rgb.resize((rgb.width, new_height), Image.Resampling.LANCZOS)
        else:
            new_width = max(1, round(rgb.width * (dpi_y / dpi_x)))
            rgb = rgb.resize((new_width, rgb.height), Image.Resampling.LANCZOS)
    return rgb, max(dpi_x, dpi_y, 72.0)


def convert_tiff_to_pdf(content: bytes) -> bytes:
    if not is_tiff_document(content):
        raise ValueError("TIFF 문서가 아닙니다.")

    with Image.open(io.BytesIO(content)) as source:
        default_dpi = source.info.get("dpi", (200, 200))
        frames: list[Image.Image] = []
        resolution = 200.0
        for frame in ImageSequence.Iterator(source):
            normalized, frame_res = _normalize_tiff_aspect(frame, default_dpi)
            frames.append(normalized)
            resolution = frame_res
        if not frames:
            raise ValueError("TIFF 문서에 페이지가 없습니다.")

    output = io.BytesIO()
    first_page, *remaining_pages = frames
    first_page.save(
        output,
        format="PDF",
        save_all=True,
        append_images=remaining_pages,
        resolution=float(resolution),
    )
    return output.getvalue()


def save_received_fax_document(content: bytes, file_id: str) -> Path:
    safe_file_id = "".join(
        character if character.isalnum() or character in "-_" else "_"
        for character in file_id
    )[:120]
    RECEIVED_FAX_DIRECTORY.mkdir(parents=True, exist_ok=True)
    destination = RECEIVED_FAX_DIRECTORY / f"{safe_file_id}.pdf"

    if is_pdf_document(content):
        destination.write_bytes(content)
        return destination
    if is_tiff_document(content):
        (RECEIVED_FAX_DIRECTORY / f"{safe_file_id}.tif").write_bytes(content)
        destination.write_bytes(convert_tiff_to_pdf(content))
        return destination
    raise ValueError("지원하지 않는 수신 팩스 파일 형식입니다.")


def ensure_received_fax_pdf(document_path: Path) -> Path:
    content = document_path.read_bytes()
    if is_pdf_document(content):
        return document_path
    if not is_tiff_document(content):
        raise ValueError("저장된 수신 팩스가 PDF 또는 TIFF 형식이 아닙니다.")

    backup_path = document_path.with_suffix(".tif")
    if not backup_path.exists():
        backup_path.write_bytes(content)
    document_path.write_bytes(convert_tiff_to_pdf(content))
    return document_path


def download_received_fax_sync(url: str, file_id: str) -> Path:
    parsed_url = urlparse(url)
    if parsed_url.scheme != "https":
        raise ValueError("수신 팩스 다운로드 URL은 HTTPS여야 합니다.")
    response = httpx.get(url, timeout=30.0, follow_redirects=True)
    response.raise_for_status()
    destination = save_received_fax_document(response.content, file_id)
    fax.update_fax_event_document_path(file_id, str(destination))
    return destination


def download_received_fax(url: str, file_id: str) -> None:
    try:
        download_received_fax_sync(url, file_id)
    except (httpx.HTTPError, OSError, UnidentifiedImageError, ValueError):
        return


def extract_provider_file_id(event: dict[str, object]) -> str | None:
    file_id = first_string(event, "fileId", "faxFileId")
    received_fax_id = first_string(event, "receivedFaxId", "id", "_id")
    return file_id or (f"received:{received_fax_id}" if received_fax_id else None)


def fetch_solapi_inbox(
    settings: SolapiSettings,
    *,
    limit: int = 500,
) -> list[dict[str, object]]:
    received_items: list[dict[str, object]] = []
    start_key: str | None = None
    with SolapiClient(settings) as client:
        while len(received_items) < limit:
            page = client.list_received_faxes(
                limit=min(100, limit - len(received_items)),
                start_key=start_key,
            )
            for raw_item in page.items:
                item: dict[str, object] = dict(raw_item)
                if not received_fax_document_url(item):
                    received_fax_id = first_string(
                        item,
                        "receivedFaxId",
                        "id",
                        "_id",
                    )
                    if received_fax_id:
                        try:
                            detail = client.get_received_fax(received_fax_id)
                        except SolapiApiError:
                            detail = {}
                        if isinstance(detail, dict):
                            item.update(detail)
                received_items.append(item)
                if len(received_items) >= limit:
                    break
            if not page.next_key or page.next_key == start_key or not page.items:
                break
            start_key = page.next_key
    return received_items


def first_string(event: dict[str, object], *keys: str) -> str | None:
    for key in keys:
        value = event.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def received_fax_document_url(event: dict[str, object]) -> str | None:
    direct_url = first_string(event, "url", "fileUrl", "downloadUrl")
    if direct_url:
        return direct_url
    file_value = event.get("file")
    if isinstance(file_value, dict):
        return first_string(file_value, "url", "fileUrl", "downloadUrl")
    return None


def save_received_fax_event(event: dict[str, object]) -> tuple[bool, str | None, str | None]:
    provider_file_id = extract_provider_file_id(event)
    if not provider_file_id:
        return False, None, None

    page_count = event.get("pageCount", event.get("pages"))
    try:
        normalized_page_count = int(page_count) if page_count is not None else None
    except (TypeError, ValueError):
        normalized_page_count = None
    page_label = (
        f"{normalized_page_count}페이지"
        if normalized_page_count is not None
        else "문서"
    )
    sender_number = first_string(
        event,
        "from",
        "fromNumber",
        "senderNumber",
        "sender",
    ) or "알 수 없음"
    document_url = received_fax_document_url(event)
    created = fax.save_provider_fax_event(
        direction=fax.FaxDirection.incoming,
        remote_number=sender_number,
        text=f"수신 팩스 {page_label}",
        event_status="received",
        created_at=parse_received_at(
            event.get("dateReceived")
            or event.get("receivedAt")
            or event.get("dateCreated")
            or event.get("createdAt")
        ),
        provider_file_id=provider_file_id,
        document_url=document_url,
    )
    return created, document_url, provider_file_id


def process_solapi_event(
    event: dict[str, object],
    background_tasks: BackgroundTasks,
) -> None:
    if first_string(event, "fileId", "faxFileId"):
        created, document_url, provider_file_id = save_received_fax_event(event)
        if created and document_url and provider_file_id:
            background_tasks.add_task(
                download_received_fax,
                document_url,
                provider_file_id,
            )
        return

    message_id = event.get("messageId")
    if event.get("type") == "FAX" and isinstance(message_id, str):
        status_code = str(event.get("statusCode", ""))
        event_status = {
            "4000": "sent",
            "5000": "failed",
        }.get(status_code, "processing")
        fax.update_fax_event_status(message_id, event_status)


@router.get("/solapi/status", response_model=SolapiConfigurationResponse)
def get_solapi_configuration_status() -> SolapiConfigurationResponse:
    return SolapiConfigurationResponse(
        api_key_configured=bool(os.getenv("SOLAPI_API_KEY", "").strip()),
        api_secret_configured=bool(os.getenv("SOLAPI_API_SECRET", "").strip()),
        fax_number_configured=bool(os.getenv("SOLAPI_FAX_NUMBER", "").strip()),
        webhook_secret_configured=bool(
            os.getenv("SOLAPI_WEBHOOK_SECRET", "").strip()
        ),
        webhook_path="/fax/webhooks/solapi",
    )


@router.post("/solapi/sync-inbox", response_model=SolapiInboxSyncResponse)
async def sync_solapi_inbox(
    background_tasks: BackgroundTasks,
    limit: int = Query(default=500, ge=1, le=500),
) -> SolapiInboxSyncResponse:
    try:
        settings = SolapiSettings.from_environment()
    except SolapiConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    try:
        items = await run_in_threadpool(fetch_solapi_inbox, settings, limit=limit)
    except SolapiApiError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    added = 0
    existing = 0
    skipped = 0
    downloads_queued = 0
    for item in items:
        created, document_url, provider_file_id = save_received_fax_event(item)
        if not provider_file_id:
            skipped += 1
            continue
        if not created:
            existing += 1
            stored_event = fax.get_fax_event_by_provider_file_id(provider_file_id)
            if document_url and stored_event and not stored_event.document_path:
                background_tasks.add_task(
                    download_received_fax,
                    document_url,
                    provider_file_id,
                )
                downloads_queued += 1
            continue
        added += 1
        if document_url:
            background_tasks.add_task(
                download_received_fax,
                document_url,
                provider_file_id,
            )
            downloads_queued += 1

    return SolapiInboxSyncResponse(
        scanned=len(items),
        added=added,
        existing=existing,
        skipped=skipped,
        downloads_queued=downloads_queued,
    )


@router.get("/events/{event_id}/document", response_class=FileResponse)
def get_received_fax_document(event_id: int) -> FileResponse:
    event = fax.get_fax_event(event_id)
    if event is None or event.direction != fax.FaxDirection.incoming:
        raise HTTPException(status_code=404, detail="수신 팩스를 찾지 못했습니다.")
    if not event.document_path:
        raise HTTPException(status_code=404, detail="저장된 팩스 문서가 없습니다.")

    document_path = Path(event.document_path).resolve()
    allowed_directory = RECEIVED_FAX_DIRECTORY.resolve()
    if not document_path.is_relative_to(allowed_directory) or not document_path.is_file():
        raise HTTPException(status_code=404, detail="저장된 팩스 문서가 없습니다.")
    try:
        document_path = ensure_received_fax_pdf(document_path)
    except (OSError, UnidentifiedImageError, ValueError) as error:
        raise HTTPException(
            status_code=422,
            detail="수신 팩스를 PDF로 변환하지 못했습니다.",
        ) from error
    return FileResponse(
        document_path,
        media_type="application/pdf",
        filename=f"received-fax-{event.id}.pdf",
    )


@router.post(
    "/send",
    response_model=SolapiFaxSendResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_solapi_fax(
    request: Request,
    recipient_number: str = Query(min_length=3, max_length=30),
    file_name: str = Query(min_length=1, max_length=255),
) -> SolapiFaxSendResponse:
    try:
        normalized_recipient = fax.validate_fax_number(recipient_number)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    document = await request.body()
    return await send_fax_document(document, file_name, normalized_recipient)


async def send_fax_document(
    document: bytes,
    file_name: str,
    normalized_recipient: str,
) -> SolapiFaxSendResponse:
    if not document:
        raise HTTPException(status_code=422, detail="발송할 문서가 비어 있습니다.")
    if len(document) > MAX_FAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="팩스 문서는 20MB 이하여야 합니다.")

    try:
        settings = SolapiSettings.from_environment()
    except SolapiConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    request_id = uuid.uuid4().hex

    def send() -> object:
        with SolapiClient(settings) as client:
            return client.send_fax(
                normalized_recipient,
                document,
                file_name,
                request_id=request_id,
            )

    try:
        result = await run_in_threadpool(send)
    except (SolapiApiError, ValueError) as error:
        fax.save_fax_event(
            direction=fax.FaxDirection.outgoing,
            remote_number=normalized_recipient,
            text=file_name,
            event_status="failed",
            created_at=datetime.now(timezone.utc),
        )
        raise HTTPException(status_code=502, detail=str(error)) from error

    created_at = datetime.now(timezone.utc)
    event_id = fax.save_fax_event(
        direction=fax.FaxDirection.outgoing,
        remote_number=normalized_recipient,
        text=file_name,
        event_status="queued",
        created_at=created_at,
        provider_message_id=result.message_id,
        provider_group_id=result.group_id,
        provider_file_id=result.file_id,
    )
    event = fax.get_fax_event(event_id)
    if event is None:
        raise HTTPException(status_code=500, detail="팩스 이벤트를 저장하지 못했습니다.")
    return SolapiFaxSendResponse(
        event=event,
        provider_group_id=result.group_id,
        provider_message_id=result.message_id,
    )


@router.get(
    "/generated-documents",
    response_model=list[GeneratedFaxDocumentResponse],
)
def get_generated_fax_documents() -> list[GeneratedFaxDocumentResponse]:
    return list_generated_fax_documents()


@router.post(
    "/generated-documents/{run_id}/send",
    response_model=SolapiFaxSendResponse,
    status_code=status.HTTP_201_CREATED,
)
async def send_generated_fax(
    run_id: str,
    recipient_number: str = Query(min_length=3, max_length=30),
) -> SolapiFaxSendResponse:
    try:
        normalized_recipient = fax.validate_fax_number(recipient_number)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    document_path = get_generated_fax_document(run_id)
    document = await run_in_threadpool(document_path.read_bytes)
    return await send_fax_document(document, document_path.name, normalized_recipient)


@router.post(
    "/webhooks/solapi",
    response_model=SolapiWebhookResponse,
)
async def receive_solapi_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
) -> SolapiWebhookResponse:
    webhook_secret = os.getenv("SOLAPI_WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        raise HTTPException(
            status_code=503,
            detail="SOLAPI_WEBHOOK_SECRET이 설정되지 않았습니다.",
        )

    raw_body = await request.body()
    signature_header = request.headers.get("X-Solapi-Signature", "")
    if not verify_solapi_webhook_signature(
        webhook_secret,
        signature_header,
        raw_body,
    ):
        raise HTTPException(status_code=401, detail="웹훅 서명이 올바르지 않습니다.")

    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=400, detail="웹훅 JSON이 올바르지 않습니다.") from error
    if not isinstance(payload, list):
        raise HTTPException(status_code=400, detail="웹훅 본문은 배열이어야 합니다.")

    accepted = 0
    for event in payload:
        if isinstance(event, dict):
            process_solapi_event(event, background_tasks)
            accepted += 1
    return SolapiWebhookResponse(accepted=accepted)
