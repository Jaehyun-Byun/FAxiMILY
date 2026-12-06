# (2026-12-06) SOLAPI 수신함을 주기적으로 폴링해 새 손글씨 팩스가 도착하면 Inkback 답장을 생성하고 자동 회신하는 워커 모듈입니다.

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app import fax, letter, solapi_fax
from app.solapi import (
    SolapiApiError,
    SolapiClient,
    SolapiConfigurationError,
    SolapiSettings,
    normalize_solapi_fax_recipient,
    normalize_solapi_number,
)

logger = logging.getLogger("faxai.auto_reply")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

router = APIRouter(prefix="/fax/auto-reply", tags=["fax-auto-reply"])


@dataclass(frozen=True)
class AutoReplySettings:
    enabled: bool = False
    poll_seconds: float = 10.0
    recipient_override: str = ""
    family_id: str = "p01"
    child_age: int = 25
    inbox_limit: int = 100

    @classmethod
    def from_environment(cls) -> "AutoReplySettings":
        enabled = os.getenv("FAX_AUTO_REPLY_ENABLED", "").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        try:
            poll_seconds = max(5.0, float(os.getenv("FAX_AUTO_REPLY_POLL_SECONDS", "10").strip() or "10"))
        except ValueError:
            poll_seconds = 10.0
        recipient_override = os.getenv("FAX_AUTO_REPLY_RECIPIENT", "").strip()
        family_id = os.getenv("FAX_AUTO_REPLY_FAMILY_ID", "p01").strip() or "p01"
        try:
            child_age = int(os.getenv("FAX_AUTO_REPLY_CHILD_AGE", "25").strip() or "25")
            if not 1 <= child_age <= 130:
                child_age = 25
        except ValueError:
            child_age = 25
        try:
            inbox_limit = min(500, max(1, int(os.getenv("FAX_AUTO_REPLY_INBOX_LIMIT", "100").strip() or "100")))
        except ValueError:
            inbox_limit = 100
        return cls(
            enabled=enabled,
            poll_seconds=poll_seconds,
            recipient_override=recipient_override,
            family_id=family_id,
            child_age=child_age,
            inbox_limit=inbox_limit,
        )


class AutoReplySettingsResponse(BaseModel):
    enabled: bool
    poll_seconds: float
    recipient_override: str
    family_id: str
    child_age: int


class AutoReplyStatusResponse(BaseModel):
    running: bool
    baseline_ready: bool
    last_polled_at: datetime | None = None
    last_error: str = ""
    settings: AutoReplySettingsResponse
    recent: list[fax.AutoReplyRecord]


class AutoReplyPollSummary(BaseModel):
    scanned: int
    baseline_skipped: int
    processed: int
    sent: int
    failed: int


def resolve_reply_recipient(
    sender_number: str,
    solapi_settings: SolapiSettings,
    auto_settings: AutoReplySettings,
) -> str:
    """자동 회신 수신번호를 결정한다.

    FAX_AUTO_REPLY_RECIPIENT가 설정되어 있으면 해당 번호(예: 테스트 팩스기 042-350-4594)로 회신하고,
    비어 있으면 수신 팩스의 발신번호로 회신한다. 자기 번호나 050X 대역은 차단한다.
    """
    candidate = (auto_settings.recipient_override or sender_number or "").strip()
    if not candidate or candidate == "알 수 없음":
        raise ValueError("회신할 수신 팩스번호를 알 수 없습니다. FAX_AUTO_REPLY_RECIPIENT를 설정해 주세요.")
    validated = fax.validate_fax_number(candidate)
    recipient_digits = normalize_solapi_fax_recipient(validated)
    sender_digits = normalize_solapi_number(solapi_settings.fax_number)
    if recipient_digits == sender_digits:
        raise ValueError("발신번호와 수신번호가 같아 무한 루프 방지를 위해 자동 회신을 중단했습니다.")
    return validated


class FaxAutoReplyWorker:
    """SOLAPI 수신함을 주기적으로 확인해 새로 도착한 팩스에 자동 회신하는 워커."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._state_lock = threading.Lock()
        self._cycle_lock = threading.Lock()
        self._baseline_ready = False
        self._last_polled_at: datetime | None = None
        self._last_error: str = ""

    @property
    def running(self) -> bool:
        with self._state_lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        with self._state_lock:
            if self._thread is not None and self._thread.is_alive():
                return False
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="fax-auto-reply-worker",
                daemon=True,
            )
            self._thread.start()
            logger.info("[auto-reply] 자동 폴링 워커 시작")
            return True

    def stop(self, *, timeout: float = 3.0) -> None:
        with self._state_lock:
            thread = self._thread
            self._stop_event.set()
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)
        with self._state_lock:
            if self._thread is thread and not thread.is_alive():
                self._thread = None
        logger.info("[auto-reply] 자동 폴링 워커 중지")

    def reset_baseline(self) -> None:
        with self._state_lock:
            self._baseline_ready = False

    def status(self) -> AutoReplyStatusResponse:
        settings = AutoReplySettings.from_environment()
        with self._state_lock:
            running = self._thread is not None and self._thread.is_alive()
            baseline_ready = self._baseline_ready
            last_polled_at = self._last_polled_at
            last_error = self._last_error
        return AutoReplyStatusResponse(
            running=running,
            baseline_ready=baseline_ready,
            last_polled_at=last_polled_at,
            last_error=last_error,
            settings=AutoReplySettingsResponse(
                enabled=settings.enabled,
                poll_seconds=settings.poll_seconds,
                recipient_override=settings.recipient_override,
                family_id=settings.family_id,
                child_age=settings.child_age,
            ),
            recent=fax.list_auto_replies(limit=20),
        )

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.poll_once()
            except Exception as error:
                message = str(error)
                with self._state_lock:
                    self._last_error = message
                    self._last_polled_at = datetime.now(timezone.utc)
                logger.warning("[auto-reply] 폴링 중 오류: %s", message)
            wait_seconds = AutoReplySettings.from_environment().poll_seconds
            self._stop_event.wait(wait_seconds)

    def poll_once(self, *, skip_existing_on_first_poll: bool = True) -> AutoReplyPollSummary:
        """수신함을 한 번 조회해 새로 도착한 팩스를 처리한다."""
        with self._cycle_lock:
            auto_settings = AutoReplySettings.from_environment()
            try:
                solapi_settings = SolapiSettings.from_environment()
                items = solapi_fax.fetch_solapi_inbox(
                    solapi_settings,
                    limit=auto_settings.inbox_limit,
                )
            except (SolapiConfigurationError, SolapiApiError) as error:
                with self._state_lock:
                    self._last_error = str(error)
                    self._last_polled_at = datetime.now(timezone.utc)
                raise

            with self._state_lock:
                need_baseline = skip_existing_on_first_poll and not self._baseline_ready

            if need_baseline:
                skipped = fax.mark_existing_incoming_as_skipped()
                for item in items:
                    provider_file_id = solapi_fax.extract_provider_file_id(item)
                    if provider_file_id and fax.claim_auto_reply(
                        provider_file_id,
                        status="skipped_existing",
                    ):
                        skipped += 1
                with self._state_lock:
                    self._baseline_ready = True
                    self._last_error = ""
                    self._last_polled_at = datetime.now(timezone.utc)
                logger.info(
                    "[auto-reply] 기준선 설정 완료 (기존 수신함 %d건 건너뜀). 새 팩스 대기 중 (대상=%s, 가족=%s/%d세)",
                    skipped,
                    auto_settings.recipient_override or "발신번호",
                    auto_settings.family_id,
                    auto_settings.child_age,
                )
                return AutoReplyPollSummary(
                    scanned=len(items),
                    baseline_skipped=skipped,
                    processed=0,
                    sent=0,
                    failed=0,
                )

            processed = 0
            sent = 0
            failed = 0
            # 먼저 도착한 팩스부터 순서대로 처리
            for item in reversed(items):
                outcome = self._handle_item(item, solapi_settings, auto_settings)
                if outcome == "sent":
                    processed += 1
                    sent += 1
                elif outcome == "failed":
                    processed += 1
                    failed += 1

            with self._state_lock:
                self._baseline_ready = True
                self._last_error = ""
                self._last_polled_at = datetime.now(timezone.utc)
            return AutoReplyPollSummary(
                scanned=len(items),
                baseline_skipped=0,
                processed=processed,
                sent=sent,
                failed=failed,
            )

    def _handle_item(
        self,
        item: dict[str, object],
        solapi_settings: SolapiSettings,
        auto_settings: AutoReplySettings,
    ) -> str:
        provider_file_id = solapi_fax.extract_provider_file_id(item)
        if not provider_file_id:
            return "ignored"
        if fax.get_auto_reply(provider_file_id) is not None:
            return "ignored"

        _, document_url, _ = solapi_fax.save_received_fax_event(item)
        stored_event = fax.get_fax_event_by_provider_file_id(provider_file_id)
        has_local_file = bool(
            stored_event
            and stored_event.document_path
            and Path(stored_event.document_path).is_file()
        )
        if not has_local_file and not document_url:
            # SOLAPI가 아직 파일 URL을 준비하지 않은 경우 다음 폴링에서 다시 확인
            return "waiting"

        claimed = fax.claim_auto_reply(
            provider_file_id,
            status="processing",
            incoming_event_id=stored_event.id if stored_event else None,
        )
        if not claimed:
            return "ignored"

        sender_number = stored_event.remote_number if stored_event else ""
        try:
            if has_local_file and stored_event and stored_event.document_path:
                doc_path = solapi_fax.ensure_received_fax_pdf(Path(stored_event.document_path))
            else:
                assert document_url is not None
                doc_path = solapi_fax.download_received_fax_sync(document_url, provider_file_id)

            recipient = resolve_reply_recipient(sender_number, solapi_settings, auto_settings)
            logger.info(
                "[auto-reply] 새 팩스 감지 (file_id=%s, from=%s) -> Inkback 생성 시작 (family=%s, age=%d)",
                provider_file_id,
                sender_number or "알 수 없음",
                auto_settings.family_id,
                auto_settings.child_age,
            )
            generated = letter.run_inkback(
                {
                    "fax_path": str(doc_path),
                    "family_id": auto_settings.family_id,
                    "child_age": auto_settings.child_age,
                    "require_real_api": True,
                }
            )
            if generated.get("fake"):
                raise RuntimeError("가짜 모드로 생성된 답장은 자동 팩스 발송을 중단합니다.")

            now = datetime.now(timezone.utc)
            letter.save_generated_reply(generated["content"], now)

            run_id = generated["run_id"]
            reply_file = solapi_fax.get_generated_fax_document(run_id)
            send_file_name = f"{run_id}_{reply_file.name}"
            with SolapiClient(solapi_settings) as client:
                send_result = client.send_fax(
                    recipient,
                    reply_file.read_bytes(),
                    send_file_name,
                    request_id=uuid.uuid4().hex,
                )

            outgoing_event_id = fax.save_fax_event(
                direction=fax.FaxDirection.outgoing,
                remote_number=recipient,
                text=send_file_name,
                event_status="queued",
                created_at=datetime.now(timezone.utc),
                provider_message_id=send_result.message_id,
                provider_group_id=send_result.group_id,
                provider_file_id=send_result.file_id,
            )
            fax.update_auto_reply(
                provider_file_id,
                status="sent",
                recipient_number=recipient,
                run_id=run_id,
                outgoing_event_id=outgoing_event_id,
                error_message=None,
            )
            logger.info(
                "[auto-reply] 자동 회신 발송 완료! file_id=%s run_id=%s -> %s (message_id=%s)",
                provider_file_id,
                run_id,
                recipient,
                send_result.message_id,
            )
            return "sent"
        except Exception as error:
            message = str(error)[:500]
            fax.update_auto_reply(
                provider_file_id,
                status="failed",
                error_message=message,
            )
            logger.error("[auto-reply] 자동 회신 실패 (file_id=%s): %s", provider_file_id, message)
            return "failed"


worker = FaxAutoReplyWorker()


@router.get("/status", response_model=AutoReplyStatusResponse)
def get_auto_reply_status() -> AutoReplyStatusResponse:
    return worker.status()


@router.post("/start", response_model=AutoReplyStatusResponse)
def start_auto_reply_worker() -> AutoReplyStatusResponse:
    worker.start()
    return worker.status()


@router.post("/stop", response_model=AutoReplyStatusResponse)
def stop_auto_reply_worker() -> AutoReplyStatusResponse:
    worker.stop()
    return worker.status()


@router.post("/poll-once", response_model=AutoReplyPollSummary)
async def trigger_auto_reply_poll_once() -> AutoReplyPollSummary:
    try:
        return await run_in_threadpool(worker.poll_once)
    except SolapiConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except SolapiApiError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


if __name__ == "__main__":
    from dotenv import load_dotenv

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    project_root = Path(__file__).resolve().parents[3]
    load_dotenv(project_root / ".env")
    load_dotenv(project_root / "solapi.env", override=False)
    worker.start()
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        worker.stop()
