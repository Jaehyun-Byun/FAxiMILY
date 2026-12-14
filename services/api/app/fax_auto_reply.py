# (2026-12-06) SOLAPI 수신함을 주기적으로 폴링해 새 손글씨 팩스가 도착하면 Inkback 답장을 생성하고 자동 회신하는 워커 모듈입니다.

from __future__ import annotations

import logging
import os
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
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
monitor_router = APIRouter(tags=["fax-monitor"])
MONITOR_HTML_PATH = Path(__file__).resolve().parent / "fax_monitor.html"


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


class AutoReplyLogEntry(BaseModel):
    at: datetime
    level: str
    stage: str
    message: str
    file_id: str | None = None


class SimulateFaxRequest(BaseModel):
    content: str
    family_id: str = "p01"
    child_age: int = 27
    sender_number: str = "042-350-4594"
    thread: str = ""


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


def _call_run_inkback(payload: dict[str, object], cancel_event: threading.Event) -> dict[str, object]:
    """실제 letter.run_inkback에는 cancel_event를 전달하고, 1인자 목(mock) 함수도 그대로 호환한다."""
    import inspect

    fn = letter.run_inkback
    if "cancel_event" in inspect.signature(fn).parameters:
        return fn(payload, cancel_event=cancel_event)
    return fn(payload)


class FaxAutoReplyWorker:
    """SOLAPI 수신함을 주기적으로 확인해 새로 도착한 팩스에 자동 회신하는 워커."""

    def __init__(self) -> None:
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._state_lock = threading.RLock()
        self._cycle_lock = threading.Lock()
        self._baseline_ready = False
        self._last_polled_at: datetime | None = None
        self._last_error: str = ""
        self._session_started_at: datetime | None = None
        self._logs: deque[AutoReplyLogEntry] = deque(maxlen=300)
        self._live_jobs: dict[str, dict[str, object]] = {}
        self._cancel_events: dict[str, threading.Event] = {}

    def _set_live_stage(
        self,
        file_id: str,
        stage: str,
        label: str,
        *,
        progress_file: Path | None = None,
    ) -> None:
        with self._state_lock:
            current = self._live_jobs.get(file_id, {})
            current["stage"] = stage
            current["label"] = label
            if progress_file is not None:
                current["progress_file"] = str(progress_file)
            self._live_jobs[file_id] = current

    def _clear_live_stage(self, file_id: str) -> None:
        with self._state_lock:
            self._live_jobs.pop(file_id, None)

    def get_live_progress(self, file_id: str) -> dict[str, object] | None:
        with self._state_lock:
            info = dict(self._live_jobs.get(file_id, {}))
        if not info:
            return None
        progress_path = info.get("progress_file")
        if isinstance(progress_path, str) and Path(progress_path).is_file():
            try:
                disk = json.loads(Path(progress_path).read_text(encoding="utf-8"))
                info.update(disk)
            except (OSError, ValueError):
                pass

        # 단계가 바뀔 때마다 실시간 이벤트 로그에 세부 진행 내역을 자동 기록한다
        cur_step = int(info.get("current_step") or 0)
        done_step = int(info.get("last_done_step") or 0)
        run_id = str(info.get("run_id") or "")
        step_labels = {
            1: "1단계 · 손글씨 VLM 전사(OCR)",
            2: "2단계 · 호칭·날짜 기반 시점(as_of) 판정",
            3: "3단계 · 1,024-D pgvector 기억·공유 기억 검색",
            4: "4단계 · 시대 자료·말투 지시서(v5) 프롬프트 조립",
            5: "5단계 · Claude 부모 말투 답장 초안 작성",
            6: "6단계 · Haiku 출처·타임라인 근거 검증 및 수정",
            7: "7단계 · Gemini 그 시절 필름 사진 생성",
            8: "8단계 · 손글씨 렌더 및 흑백 팩스 TIFF 변환",
            9: "9단계 · 대화 카드 추출 및 기억 DB 저장",
        }
        prev_logged_done = int(info.get("_logged_done") or 0)
        prev_logged_cur = int(info.get("_logged_cur") or 0)
        step_secs: dict[int, float] = {}
        if run_id:
            run_data = _read_json_safe(solapi_fax.INKBACK_RUNS_DIRECTORY / run_id / "run.json")
            if run_data and isinstance(run_data.get("steps"), dict):
                for k, v in run_data["steps"].items():
                    if str(k).isdigit() and isinstance(v, dict):
                        step_secs[int(k)] = float(v.get("seconds") or 0)

        if done_step > prev_logged_done:
            for s in range(prev_logged_done + 1, done_step + 1):
                sec_str = f" ({step_secs[s]:.1f}s)" if s in step_secs else ""
                self._emit(
                    "INFO",
                    "inkback",
                    f"[완료 {s}/9] {step_labels.get(s, f'{s}단계')} 완료{sec_str}",
                    file_id=file_id,
                )
            with self._state_lock:
                if file_id in self._live_jobs:
                    self._live_jobs[file_id]["_logged_done"] = done_step

        if 1 <= cur_step <= 9 and cur_step > prev_logged_cur:
            self._emit(
                "INFO",
                "inkback",
                f"[진행 {cur_step}/9] {step_labels.get(cur_step, f'{cur_step}단계')} 시작...",
                file_id=file_id,
            )
            with self._state_lock:
                if file_id in self._live_jobs:
                    self._live_jobs[file_id]["_logged_cur"] = cur_step

        return info

    def _emit(
        self,
        level: str,
        stage: str,
        message: str,
        *,
        file_id: str | None = None,
    ) -> None:
        entry = AutoReplyLogEntry(
            at=datetime.now(timezone.utc),
            level=level,
            stage=stage,
            message=message,
            file_id=file_id,
        )
        with self._state_lock:
            self._logs.append(entry)
        log_fn = getattr(logger, level.lower(), logger.info)
        log_fn("[auto-reply] %s", message)

    def recent_logs(self, limit: int = 120) -> list[AutoReplyLogEntry]:
        with self._state_lock:
            items = list(self._logs)[-limit:]
        items.reverse()
        return items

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
        self._emit("INFO", "system", "자동 폴링 워커 시작")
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
        self._emit("INFO", "system", "자동 폴링 워커 중지")

    def reset_baseline(self) -> None:
        with self._state_lock:
            self._baseline_ready = False

    def cleanup_stale_processing(self) -> int:
        """서버 재시작 등으로 실제 워커 스레드가 사라진 좀비 processing 레코드를 정리한다."""
        cleaned = 0
        with self._state_lock:
            active_ids = set(self._live_jobs.keys())
        for record in fax.list_auto_replies(limit=50):
            if record.status == "processing" and record.provider_file_id not in active_ids:
                fax.update_auto_reply(
                    record.provider_file_id,
                    status="failed",
                    run_id=record.run_id,
                    error_message="서버 재시작 또는 중단으로 처리가 종료되었습니다.",
                )
                cleaned += 1
        return cleaned

    def reset_display(self) -> dict[str, object]:
        """진행 중인 작업이 있으면 즉시 중단하고, 화면과 로그를 초기화해 새 팩스를 받을 준비를 한다."""
        cancelled = 0
        with self._state_lock:
            for ev in self._cancel_events.values():
                if not ev.is_set():
                    ev.set()
                    cancelled += 1
            self._live_jobs.clear()
        cleaned = self.cleanup_stale_processing()
        now = datetime.now(timezone.utc)
        with self._state_lock:
            self._last_error = ""
            self._logs.clear()
            self._session_started_at = now
        if not self.running:
            self.start()
        msg = (
            f"진행 중 작업 {cancelled}건 중단 및 리셋 완료 · 새 팩스 수신 대기 중"
            if cancelled
            else "화면 리셋 완료 · 새 팩스 수신 대기 중"
        )
        self._emit("INFO", "system", msg)
        return {
            "reset": True,
            "cancelled": cancelled,
            "cleaned_stale": cleaned,
            "session_started_at": now.isoformat(),
        }

    def prepare_new_session(self) -> AutoReplyPollSummary:
        """기존 수신함을 기준선으로 정리하고 새 팩스 입력 대기 세션을 깔끔하게 시작한다."""
        with self._state_lock:
            self._baseline_ready = False
            self._last_error = ""
            self._logs.clear()
            self._session_started_at = datetime.now(timezone.utc)
        summary = self.poll_once(skip_existing_on_first_poll=True)
        self.start()
        self._emit(
            "INFO",
            "system",
            "새 팩스 다시 넣기 준비 완료! 지금 팩스기에 A4 편지를 넣고 0303-0932-2146으로 보내세요.",
        )
        return summary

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
                self._emit("WARNING", "poll", f"폴링 중 오류: {message}")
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
                self._emit(
                    "INFO",
                    "system",
                    f"기준선 설정 완료 (기존 수신함 {skipped}건 건너뜀). 새 팩스 대기 중 "
                    f"(대상={auto_settings.recipient_override or '발신번호'}, 가족={auto_settings.family_id}/{auto_settings.child_age}세)",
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
        progress_file = (
            solapi_fax.RECEIVED_FAX_DIRECTORY / f".progress_{uuid.uuid4().hex[:12]}.json"
        )
        cancel_event = threading.Event()
        with self._state_lock:
            self._cancel_events[provider_file_id] = cancel_event
        try:
            self._set_live_stage(provider_file_id, "receive", "팩스 들어감 · 워커가 인식함")
            self._emit(
                "INFO",
                "receive",
                f"팩스 들어감 · 워커가 인식함 (발신={sender_number or '알 수 없음'})",
                file_id=provider_file_id,
            )
            if has_local_file and stored_event and stored_event.document_path:
                doc_path = solapi_fax.ensure_received_fax_pdf(Path(stored_event.document_path))
            else:
                assert document_url is not None
                doc_path = solapi_fax.download_received_fax_sync(document_url, provider_file_id)
            # 원본 TIFF가 있으면 Inkback 1단계에 넘겨 비대칭 DPI 보정과 180도 자동 회전 재시도를 활용한다
            tif_backup = doc_path.with_suffix(".tif")
            ocr_source_path = tif_backup if tif_backup.is_file() else doc_path
            self._set_live_stage(
                provider_file_id,
                "inkback",
                "글자를 전사하고 있습니다 (1단계 OCR)",
                progress_file=progress_file,
            )
            self._emit(
                "INFO",
                "download",
                f"수신 문서 저장 완료 ({ocr_source_path.name}) → 글자 전사(OCR) 시작",
                file_id=provider_file_id,
            )

            recipient = resolve_reply_recipient(sender_number, solapi_settings, auto_settings)
            self._emit(
                "INFO",
                "inkback",
                f"Inkback 실행 중 (가족={auto_settings.family_id}/{auto_settings.child_age}세, 회신대상={recipient})",
                file_id=provider_file_id,
            )
            generated = _call_run_inkback(
                {
                    "fax_path": str(ocr_source_path),
                    "family_id": auto_settings.family_id,
                    "child_age": auto_settings.child_age,
                    "require_real_api": True,
                    "progress_file": str(progress_file),
                },
                cancel_event,
            )
            if cancel_event.is_set():
                raise RuntimeError("사용자 리셋 요청으로 발송이 중단되었습니다.")
            if generated.get("fake"):
                raise RuntimeError("가짜 모드로 생성된 답장은 자동 팩스 발송을 중단합니다.")

            now = datetime.now(timezone.utc)
            letter_id = letter.save_generated_reply(generated["content"], now)
            run_id = generated["run_id"]
            self._set_live_stage(provider_file_id, "sending", f"보관함 #{letter_id} 저장 완료 · 팩스 발송 중")
            self._emit(
                "INFO",
                "archive",
                f"답장 생성 완료 · 보관함 #{letter_id}에 들어감 (run_id={run_id})",
                file_id=provider_file_id,
            )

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
            self._emit(
                "INFO",
                "send",
                f"팩스 발송 접수 완료! {recipient}로 전송 중 (message_id={send_result.message_id})",
                file_id=provider_file_id,
            )
            return "sent"
        except Exception as error:
            failed_run_id: str | None = None
            if progress_file.is_file():
                try:
                    failed_run_id = str(json.loads(progress_file.read_text(encoding="utf-8")).get("run_id") or "") or None
                except (OSError, ValueError):
                    failed_run_id = None
            message = str(error)[:500]
            fax.update_auto_reply(
                provider_file_id,
                status="failed",
                run_id=failed_run_id,
                error_message=message,
            )
            self._emit("ERROR", "error", f"자동 회신 실패: {message}", file_id=provider_file_id)
            return "failed"
        finally:
            with self._state_lock:
                self._cancel_events.pop(provider_file_id, None)
            self._clear_live_stage(provider_file_id)
            try:
                if progress_file.is_file():
                    progress_file.unlink()
            except OSError:
                pass


    def start_simulated_fax(self, req: SimulateFaxRequest) -> dict[str, object]:
        """실제 팩스기 없이 가상 손편지를 투입해 실제 Inkback 파이프라인을 실시간 실행한다 (SOLAPI 유료 발송만 생략)."""
        content = req.content.strip()
        if not content:
            raise ValueError("편지 내용을 입력해 주세요.")

        provider_file_id = f"SIM_{uuid.uuid4().hex[:10].upper()}"
        now = datetime.now(timezone.utc)
        incoming_event_id = fax.save_fax_event(
            direction=fax.FaxDirection.incoming,
            remote_number=req.sender_number or "042-350-4594",
            text=f"가상 팩스 ({len(content)}자)",
            event_status="received",
            created_at=now,
            provider_file_id=provider_file_id,
        )
        fax.claim_auto_reply(
            provider_file_id,
            status="processing",
            incoming_event_id=incoming_event_id,
        )
        self._set_live_stage(provider_file_id, "receive", "가상 팩스 투입됨 · 처리 시작")
        self._emit(
            "INFO",
            "receive",
            f"가상 팩스 투입됨 (발신={req.sender_number}, {len(content)}자)",
            file_id=provider_file_id,
        )

        thread = threading.Thread(
            target=self._run_simulated_fax,
            args=(provider_file_id, req),
            name=f"sim-fax-{provider_file_id}",
            daemon=True,
        )
        thread.start()
        return {
            "provider_file_id": provider_file_id,
            "incoming_event_id": incoming_event_id,
            "status": "processing",
        }

    def _run_simulated_fax(self, provider_file_id: str, req: SimulateFaxRequest) -> None:
        progress_file = (
            solapi_fax.RECEIVED_FAX_DIRECTORY / f".progress_{uuid.uuid4().hex[:12]}.json"
        )
        cancel_event = threading.Event()
        with self._state_lock:
            self._cancel_events[provider_file_id] = cancel_event
        try:
            self._set_live_stage(
                provider_file_id,
                "inkback",
                "실제 Inkback 엔진 실행 중",
                progress_file=progress_file,
            )
            self._emit(
                "INFO",
                "inkback",
                f"실제 Inkback 파이프라인 시작 (기본={req.family_id}/{req.child_age}세)",
                file_id=provider_file_id,
            )
            payload: dict[str, object] = {
                "content": req.content.strip(),
                "family_id": req.family_id,
                "child_age": req.child_age,
                "require_real_api": True,
                "progress_file": str(progress_file),
            }
            if req.thread:
                payload["thread"] = req.thread
            generated = _call_run_inkback(payload, cancel_event)
            if cancel_event.is_set():
                raise RuntimeError("사용자 리셋 요청으로 처리가 중단되었습니다.")
            if generated.get("fake"):
                raise RuntimeError("가짜 모드로 생성되어 중단했습니다.")

            now = datetime.now(timezone.utc)
            letter_id = letter.save_generated_reply(generated["content"], now)
            run_id = generated["run_id"]
            self._set_live_stage(provider_file_id, "sending", f"보관함 #{letter_id} 저장 완료 · 가상 발송 마무리")
            self._emit(
                "INFO",
                "archive",
                f"답장 생성 완료 · 보관함 #{letter_id} 저장 (run_id={run_id})",
                file_id=provider_file_id,
            )
            outgoing_event_id = fax.save_fax_event(
                direction=fax.FaxDirection.outgoing,
                remote_number=req.sender_number or "042-350-4594",
                text=f"{run_id}_fax_out.tiff (가상 발송)",
                event_status="simulated",
                created_at=datetime.now(timezone.utc),
                provider_message_id="SIMULATED",
            )
            fax.update_auto_reply(
                provider_file_id,
                status="sent",
                recipient_number=req.sender_number or "042-350-4594",
                run_id=run_id,
                outgoing_event_id=outgoing_event_id,
                error_message=None,
            )
            self._emit(
                "INFO",
                "send",
                f"가상 팩스 시연 완료 (run_id={run_id}, SOLAPI 실발송 생략)",
                file_id=provider_file_id,
            )
        except Exception as error:
            failed_run_id: str | None = None
            if progress_file.is_file():
                try:
                    failed_run_id = (
                        str(json.loads(progress_file.read_text(encoding="utf-8")).get("run_id") or "")
                        or None
                    )
                except (OSError, ValueError):
                    failed_run_id = None
            message = str(error)[:500]
            fax.update_auto_reply(
                provider_file_id,
                status="failed",
                run_id=failed_run_id,
                error_message=message,
            )
            self._emit("ERROR", "error", f"가상 팩스 처리 실패: {message}", file_id=provider_file_id)
        finally:
            with self._state_lock:
                self._cancel_events.pop(provider_file_id, None)
            self._clear_live_stage(provider_file_id)
            try:
                if progress_file.is_file():
                    progress_file.unlink()
            except OSError:
                pass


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


def _read_json_safe(path: Path) -> dict[str, object] | None:
    if not path.is_file():
        return None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else None
    except (OSError, ValueError):
        return None


def _resolve_run_asset(run_id: str, filename: str) -> Path | None:
    if not run_id or Path(run_id).name != run_id or run_id in {".", ".."}:
        return None
    run_dir = (solapi_fax.INKBACK_RUNS_DIRECTORY / run_id).resolve()
    runs_root = solapi_fax.INKBACK_RUNS_DIRECTORY.resolve()
    asset_path = (run_dir / filename).resolve()
    if run_dir.parent != runs_root or asset_path.parent != run_dir or not asset_path.is_file():
        return None
    return asset_path


def _inspect_inkback_run(run_id: str | None) -> dict[str, object] | None:
    if not run_id or Path(run_id).name != run_id or run_id in {".", ".."}:
        return None
    run_dir = (solapi_fax.INKBACK_RUNS_DIRECTORY / run_id).resolve()
    runs_root = solapi_fax.INKBACK_RUNS_DIRECTORY.resolve()
    if run_dir.parent != runs_root or not run_dir.is_dir():
        return None

    steps: list[dict[str, object]] = []
    run_data = _read_json_safe(run_dir / "run.json")
    if run_data:
        raw_steps = run_data.get("steps")
        if isinstance(raw_steps, dict):
            for key in sorted(raw_steps, key=lambda k: int(k) if str(k).isdigit() else 99):
                entry = raw_steps[key]
                if not isinstance(entry, dict):
                    continue
                calls = entry.get("calls") or []
                tokens = sum(
                    int(c.get("input_tokens") or 0) + int(c.get("output_tokens") or 0)
                    for c in calls
                    if isinstance(c, dict)
                )
                models = [
                    str(c.get("model"))
                    for c in calls
                    if isinstance(c, dict) and c.get("model")
                ]
                steps.append(
                    {
                        "step": key,
                        "name": entry.get("name", ""),
                        "status": entry.get("status", ""),
                        "seconds": entry.get("seconds", 0),
                        "at": entry.get("at", ""),
                        "stand_in": bool(entry.get("stand_in", False)),
                        "message": entry.get("message", ""),
                        "tokens": tokens,
                        "models": models,
                    }
                )

    request_data = _read_json_safe(run_dir / "request.json")
    request_info = None
    if request_data:
        settings_raw = request_data.get("settings")
        settings_dict = settings_raw if isinstance(settings_raw, dict) else {}
        request_info = {
            "family_id": str(request_data.get("family_id") or ""),
            "child_age": request_data.get("child_age"),
            "sent_on": request_data.get("sent_on"),
            "written_on": request_data.get("written_on"),
            "thread": str(request_data.get("thread") or ""),
            "reply_prompt": str(settings_dict.get("reply_prompt") or ""),
            "effort": str(settings_dict.get("effort") or ""),
            "photo_mode": str(settings_dict.get("photo") or ""),
            "fake": bool(settings_dict.get("fake", False)),
        }

    family_data = _read_json_safe(run_dir / "family.json")
    family_info = None
    if family_data:
        birth_raw = str(family_data.get("parent_birth_date") or "")
        birth_year = int(birth_raw[:4]) if len(birth_raw) >= 4 and birth_raw[:4].isdigit() else None
        family_info = {
            "family_id": str(family_data.get("family_id") or ""),
            "parent_name": str(family_data.get("parent_name") or ""),
            "relation": str(family_data.get("relation") or ""),
            "child_name": str(family_data.get("child_name") or ""),
            "parent_birth_year": birth_year,
        }

    letter_data = _read_json_safe(run_dir / "letter.json")
    ocr_text = ""
    letter_info = None
    if letter_data:
        ocr_text = str(letter_data.get("text") or "")
        non_empty_lines = [line.strip() for line in ocr_text.splitlines() if line.strip()]
        salutation_line = non_empty_lines[0] if non_empty_lines else ""
        unclear = letter_data.get("unclear")
        letter_info = {
            "method": str(letter_data.get("method") or "ocr"),
            "unclear": unclear if isinstance(unclear, list) else [],
            "salutation_line": salutation_line[:60],
        }

    persona_data = _read_json_safe(run_dir / "persona.json")
    persona_info = None
    if persona_data:
        snap_extra: dict[str, object] = {}
        if family_data and isinstance(family_data.get("snapshots"), list):
            p_age = persona_data.get("parent_age")
            for sn in family_data["snapshots"]:
                if isinstance(sn, dict) and sn.get("age") == p_age:
                    snap_extra = {
                        "home": str(sn.get("home") or ""),
                        "doing": str(sn.get("doing") or ""),
                        "writing_scene": str(sn.get("writing_scene") or ""),
                        "on_mind": sn.get("on_mind") if isinstance(sn.get("on_mind"), list) else [],
                        "holding_on": sn.get("holding_on") if isinstance(sn.get("holding_on"), list) else [],
                        "listening": sn.get("listening") if isinstance(sn.get("listening"), list) else [],
                    }
                    break
        persona_info = {
            "family_id": str(persona_data.get("family_id") or ""),
            "child_name": str(persona_data.get("child_name") or ""),
            "child_age": persona_data.get("child_age"),
            "parent_age": persona_data.get("parent_age"),
            "year": persona_data.get("year"),
            "mode": str(persona_data.get("mode") or ""),
            "as_of": persona_data.get("as_of"),
            "moment": str(persona_data.get("moment") or ""),
            **snap_extra,
        }

    memories_data = _read_json_safe(run_dir / "memories.json")
    memories_info = None
    if memories_data:
        raw_top_k = memories_data.get("top_k")
        top_k_list = []
        if isinstance(raw_top_k, list):
            for card in raw_top_k[:8]:
                if not isinstance(card, dict):
                    continue
                top_k_list.append(
                    {
                        "id": str(card.get("id") or ""),
                        "age": card.get("age"),
                        "occurred_on": card.get("occurred_on"),
                        "kind": str(card.get("kind") or ""),
                        "event": str(card.get("event") or ""),
                        "score": card.get("score"),
                        "tags": card.get("tags") if isinstance(card.get("tags"), list) else [],
                    }
                )
        raw_talk = memories_data.get("talk")
        talk_list = []
        if isinstance(raw_talk, list):
            for item in raw_talk[:8]:
                if not isinstance(item, dict):
                    continue
                talk_list.append(
                    {
                        "id": str(item.get("id") or ""),
                        "n": item.get("n"),
                        "who": str(item.get("who") or ""),
                        "kind": str(item.get("kind") or ""),
                        "text": str(item.get("text") or ""),
                        "open": bool(item.get("open", False)),
                        "score": item.get("score"),
                    }
                )
        memories_info = {
            "method": str(memories_data.get("method") or ""),
            "talk_method": str(memories_data.get("talk_method") or ""),
            "top_k": top_k_list,
            "talk": talk_list,
        }

    reply_data = _read_json_safe(run_dir / "reply.json")
    reply_text = ""
    verification_info = None
    if reply_data:
        reply_text = str(reply_data.get("body") or "")
        cited = reply_data.get("cited") if isinstance(reply_data.get("cited"), list) else []
        raw_fixes = reply_data.get("fixes") if isinstance(reply_data.get("fixes"), list) else []
        fixes_list = [
            {
                "before": str(f.get("before") or ""),
                "after": str(f.get("after") or ""),
                "why": str(f.get("why") or ""),
            }
            for f in raw_fixes
            if isinstance(f, dict)
        ]
        removed = reply_data.get("removed") if isinstance(reply_data.get("removed"), list) else []
        warnings = [str(w) for w in (reply_data.get("warnings") or [])] if isinstance(reply_data.get("warnings"), list) else []
        verification_info = {
            "cited": [str(c) for c in cited],
            "fixes": fixes_list,
            "removed_count": len(removed),
            "warnings": warnings,
            "passed_sources": not any("근거" in w or "넘기지 않은 카드" in w for w in warnings),
            "passed_timeline": not any("시대에 없던 말" in w or "앞날" in w or "모르는 사람" in w for w in warnings),
        }

    photo_data = _read_json_safe(run_dir / "photo.json")
    photo_info = None
    if photo_data:
        photo_info = {
            "wanted": bool(photo_data.get("wanted", False)),
            "caption": str(photo_data.get("caption") or ""),
            "date_stamp": str(photo_data.get("date_stamp") or ""),
            "made_by": str(photo_data.get("made_by") or ""),
            "file": str(photo_data.get("file") or ""),
        }

    paper_data = _read_json_safe(run_dir / "paper.json")
    paper_info = None
    if paper_data:
        paper_info = {
            "paper": str(paper_data.get("paper") or ""),
            "label": str(paper_data.get("label") or ""),
            "who": str(paper_data.get("who") or ""),
            "kept": bool(paper_data.get("kept", False)),
        }

    restyle_data = _read_json_safe(run_dir / "restyle.json")
    restyle_info = None
    if restyle_data:
        restyle_info = {
            "used": bool(restyle_data.get("used", False)),
            "min_match": restyle_data.get("min_match"),
            "pages": len(restyle_data.get("pages") or []) if isinstance(restyle_data.get("pages"), list) else 0,
        }

    talk_data = _read_json_safe(run_dir / "talk.json")
    talk_info = None
    if talk_data:
        ex = talk_data.get("exchange") if isinstance(talk_data.get("exchange"), dict) else {}
        cards = ex.get("cards") if isinstance(ex.get("cards"), list) else []
        closed = talk_data.get("closed") if isinstance(talk_data.get("closed"), list) else []
        talk_info = {
            "thread": str(talk_data.get("thread") or ""),
            "letter_no": ex.get("n"),
            "cards_count": len(cards),
            "closed_count": len(closed),
            "in_db": bool(talk_data.get("in_db", False)),
        }

    total_seconds = round(sum(float(s.get("seconds") or 0) for s in steps), 2)
    total_tokens = sum(int(s.get("tokens") or 0) for s in steps)

    return {
        "run_id": run_id,
        "steps": steps,
        "total_seconds": total_seconds,
        "total_tokens": total_tokens,
        "ocr_text": ocr_text,
        "reply_text": reply_text,
        "request": request_info,
        "family": family_info,
        "letter": letter_info,
        "persona": persona_info,
        "memories": memories_info,
        "verification": verification_info,
        "photo": photo_info,
        "paper": paper_info,
        "restyle": restyle_info,
        "talk": talk_info,
        "has_preview_jpg": (run_dir / "reply.jpg").is_file(),
        "has_photo_jpg": (run_dir / "photo.jpg").is_file(),
        "has_reply_pdf": (run_dir / "reply.pdf").is_file(),
        "has_fax_tiff": (run_dir / "fax_out.tiff").is_file(),
    }


def build_monitor_data() -> dict[str, object]:
    status_info = worker.status()
    records = fax.list_auto_replies(limit=40)
    enriched_items: list[dict[str, object]] = []
    for record in records:
        incoming = (
            fax.get_fax_event(record.incoming_event_id)
            if record.incoming_event_id is not None
            else fax.get_fax_event_by_provider_file_id(record.provider_file_id)
        )
        outgoing = (
            fax.get_fax_event(record.outgoing_event_id)
            if record.outgoing_event_id is not None
            else None
        )
        live = worker.get_live_progress(record.provider_file_id)
        effective_run_id = record.run_id or (
            str(live["run_id"]) if live and isinstance(live.get("run_id"), str) else None
        )
        enriched_items.append(
            {
                "provider_file_id": record.provider_file_id,
                "status": record.status,
                "recipient_number": record.recipient_number,
                "run_id": effective_run_id,
                "error_message": record.error_message,
                "updated_at": record.updated_at.isoformat(),
                "live": live,
                "incoming": (
                    {
                        "id": incoming.id,
                        "remote_number": incoming.remote_number,
                        "text": incoming.text,
                        "created_at": incoming.created_at.isoformat(),
                        "has_document": bool(incoming.document_path),
                        "document_url": f"/fax/events/{incoming.id}/document"
                        if incoming.document_path
                        else None,
                    }
                    if incoming
                    else None
                ),
                "outgoing": (
                    {
                        "id": outgoing.id,
                        "remote_number": outgoing.remote_number,
                        "status": outgoing.status,
                        "text": outgoing.text,
                        "provider_message_id": outgoing.provider_message_id,
                        "created_at": outgoing.created_at.isoformat(),
                    }
                    if outgoing
                    else None
                ),
                "inkback": _inspect_inkback_run(effective_run_id),
            }
        )

    with worker._state_lock:
        session_started_at = (
            worker._session_started_at.isoformat() if worker._session_started_at else None
        )
    return {
        "worker": status_info.model_dump(mode="json", exclude={"recent"}),
        "session_started_at": session_started_at,
        "logs": [entry.model_dump(mode="json") for entry in worker.recent_logs(150)],
        "items": enriched_items,
    }


@router.get("/monitor-data")
def get_monitor_data() -> dict[str, object]:
    return build_monitor_data()


@router.get("/runs/{run_id}/preview.jpg", response_class=FileResponse)
def get_run_preview_image(run_id: str) -> FileResponse:
    preview_path = _resolve_run_asset(run_id, "reply.jpg")
    if preview_path is None:
        raise HTTPException(status_code=404, detail="미리보기 이미지를 찾지 못했습니다.")
    return FileResponse(preview_path, media_type="image/jpeg")


@router.get("/runs/{run_id}/photo.jpg", response_class=FileResponse)
def get_run_photo_image(run_id: str) -> FileResponse:
    photo_path = _resolve_run_asset(run_id, "photo.jpg")
    if photo_path is None:
        raise HTTPException(status_code=404, detail="동봉 사진을 찾지 못했습니다.")
    return FileResponse(photo_path, media_type="image/jpeg")


@router.get("/runs/{run_id}/reply.pdf", response_class=FileResponse)
def get_run_reply_pdf(run_id: str) -> FileResponse:
    pdf_path = _resolve_run_asset(run_id, "reply.pdf")
    if pdf_path is None:
        raise HTTPException(status_code=404, detail="답장 PDF를 찾지 못했습니다.")
    return FileResponse(pdf_path, media_type="application/pdf")


@router.post("/simulate-fax")
def simulate_incoming_fax(req: SimulateFaxRequest) -> dict[str, object]:
    try:
        return worker.start_simulated_fax(req)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/reset-display")
def reset_monitor_display() -> dict[str, object]:
    return worker.reset_display()


@router.post("/prepare-new", response_model=AutoReplyPollSummary)
async def prepare_new_fax_session() -> AutoReplyPollSummary:
    try:
        return await run_in_threadpool(worker.prepare_new_session)
    except SolapiConfigurationError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except SolapiApiError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@router.post("/retry/{provider_file_id}")
def retry_auto_reply(provider_file_id: str) -> dict[str, object]:
    record = fax.get_auto_reply(provider_file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="해당 자동 회신 기록을 찾지 못했습니다.")
    if record.status == "processing":
        raise HTTPException(status_code=409, detail="현재 처리 중인 팩스입니다.")
    fax.delete_auto_reply(provider_file_id)
    worker._emit("INFO", "system", "사용자 요청으로 재시도 대기열에 복귀", file_id=provider_file_id)
    return {"reset": True, "provider_file_id": provider_file_id}


@monitor_router.get("/fax-monitor", response_class=HTMLResponse)
@router.get("/monitor", response_class=HTMLResponse)
def serve_fax_monitor() -> HTMLResponse:
    if not MONITOR_HTML_PATH.is_file():
        raise HTTPException(status_code=404, detail="모니터링 화면 파일이 없습니다.")
    return HTMLResponse(MONITOR_HTML_PATH.read_text(encoding="utf-8"))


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
