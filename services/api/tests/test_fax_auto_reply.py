# (2026-12-06) 자동 폴링 팩스 회신 워커의 기준선 건너뛰기, 중복 방지, 가짜 모드 차단, 무한 루프 방지를 네트워크 없이 검증하는 테스트입니다.

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import fax, fax_auto_reply, letter, solapi_fax
from app.main import app
from app.solapi import SolapiSendResult, SolapiSettings


client = TestClient(app)


def _setup_isolated_env(monkeypatch, tmp_path: Path) -> Path:
    runs_dir = tmp_path / "runs"
    incoming_dir = tmp_path / "incoming"
    runs_dir.mkdir()
    incoming_dir.mkdir()
    monkeypatch.setattr(fax, "FAX_DATABASE_PATH", tmp_path / "fax.db")
    monkeypatch.setattr(letter, "LETTER_DATABASE_PATH", tmp_path / "archive.db")
    monkeypatch.setattr(solapi_fax, "INKBACK_RUNS_DIRECTORY", runs_dir)
    monkeypatch.setattr(solapi_fax, "RECEIVED_FAX_DIRECTORY", incoming_dir)
    monkeypatch.setattr(
        SolapiSettings,
        "from_environment",
        classmethod(lambda cls: SolapiSettings("key", "secret", "030309322146")),
    )
    monkeypatch.setenv("FAX_AUTO_REPLY_ENABLED", "1")
    monkeypatch.setenv("FAX_AUTO_REPLY_RECIPIENT", "042-350-4594")
    monkeypatch.setenv("FAX_AUTO_REPLY_FAMILY_ID", "p01")
    monkeypatch.setenv("FAX_AUTO_REPLY_CHILD_AGE", "25")
    return runs_dir


def test_baseline_skips_existing_and_replies_once_to_new_fax(monkeypatch, tmp_path) -> None:
    runs_dir = _setup_isolated_env(monkeypatch, tmp_path)
    inbox_items: list[dict[str, object]] = [
        {
            "fileId": "F_OLD_1",
            "from": "0211112222",
            "url": "https://api.solapi.com/fax/old.pdf",
            "pageCount": 1,
            "dateReceived": "2026-12-06T01:00:00.000Z",
        }
    ]
    monkeypatch.setattr(solapi_fax, "fetch_solapi_inbox", lambda settings, limit=100: list(inbox_items))

    def fake_download(url: str, file_id: str) -> Path:
        dest = solapi_fax.RECEIVED_FAX_DIRECTORY / f"{file_id}.pdf"
        dest.write_bytes(b"%PDF-handwritten")
        fax.update_fax_event_document_path(file_id, str(dest))
        return dest

    monkeypatch.setattr(solapi_fax, "download_received_fax_sync", fake_download)

    inkback_calls: list[dict[str, object]] = []

    def fake_run_inkback(payload: dict[str, object]) -> dict[str, object]:
        inkback_calls.append(payload)
        run_dir = runs_dir / "20261206-214000_p01_v4"
        run_dir.mkdir(exist_ok=True)
        (run_dir / "fax_out.tiff").write_bytes(b"II*\x00fake-tiff")
        (run_dir / "reply.jpg").write_bytes(b"fake-jpg")
        return {
            "run_id": run_dir.name,
            "content": "민지야, 네 편지 잘 받았어.",
            "image_file": "reply.jpg",
            "fax_file": "fax_out.tiff",
            "fake": False,
        }

    monkeypatch.setattr(letter, "run_inkback", fake_run_inkback)

    sent_faxes: list[tuple[str, bytes, str]] = []

    class FakeSolapiClient:
        def __init__(self, settings: SolapiSettings) -> None:
            self.settings = settings

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback) -> None:
            return None

        def send_fax(self, recipient_number, document, file_name, *, request_id):
            sent_faxes.append((recipient_number, document, file_name))
            return SolapiSendResult(
                file_id="OUT_FILE_1",
                group_id="OUT_GROUP_1",
                message_id="OUT_MSG_1",
                status="SENDING",
            )

    monkeypatch.setattr(fax_auto_reply, "SolapiClient", FakeSolapiClient)

    worker = fax_auto_reply.FaxAutoReplyWorker()

    # 1차 폴링(기준선): 기존 수신함 팩스는 건너뛰고 발송하지 않는다
    first = worker.poll_once()
    assert first.baseline_skipped == 1
    assert first.sent == 0
    assert sent_faxes == []
    assert fax.get_auto_reply("F_OLD_1").status == "skipped_existing"

    # 새 손글씨 팩스 도착
    inbox_items.insert(
        0,
        {
            "fileId": "F_NEW_2",
            "from": "0423502114",
            "url": "https://api.solapi.com/fax/new.pdf",
            "pageCount": 1,
            "dateReceived": "2026-12-06T12:40:00.000Z",
        },
    )

    # 2차 폴링: 새 팩스만 OCR -> Inkback -> 042-350-4594 자동 발송
    second = worker.poll_once()
    assert (second.processed, second.sent, second.failed) == (1, 1, 0)
    assert len(inkback_calls) == 1
    assert inkback_calls[0]["require_real_api"] is True
    assert inkback_calls[0]["family_id"] == "p01"
    assert inkback_calls[0]["child_age"] == 25
    assert sent_faxes == [
        ("042-350-4594", b"II*\x00fake-tiff", "20261206-214000_p01_v4_fax_out.tiff")
    ]
    record = fax.get_auto_reply("F_NEW_2")
    assert record is not None and record.status == "sent"
    assert record.run_id == "20261206-214000_p01_v4"
    assert len(letter.list_archived_replies()) == 1

    # 3차 폴링: 이미 보낸 팩스는 절대 재발송하지 않는다
    third = worker.poll_once()
    assert (third.processed, third.sent, third.failed) == (0, 0, 0)
    assert len(sent_faxes) == 1


def test_blocks_fake_reply_from_auto_sending(monkeypatch, tmp_path) -> None:
    runs_dir = _setup_isolated_env(monkeypatch, tmp_path)
    items = [{"fileId": "F_FAKE_TEST", "from": "0423504594", "url": "https://api.solapi.com/fax/f.pdf"}]
    monkeypatch.setattr(solapi_fax, "fetch_solapi_inbox", lambda settings, limit=100: items)
    monkeypatch.setattr(
        solapi_fax,
        "download_received_fax_sync",
        lambda url, file_id: (tmp_path / "incoming" / f"{file_id}.pdf").write_bytes(b"%PDF-1.4")
        and (tmp_path / "incoming" / f"{file_id}.pdf"),
    )
    monkeypatch.setattr(
        letter,
        "run_inkback",
        lambda payload: {"run_id": "fake-run", "content": "가짜", "image_file": "reply.jpg", "fake": True},
    )

    called_send = False

    class FailIfCalledClient:
        def __init__(self, settings):
            nonlocal called_send
            called_send = True

    monkeypatch.setattr(fax_auto_reply, "SolapiClient", FailIfCalledClient)

    worker = fax_auto_reply.FaxAutoReplyWorker()
    summary = worker.poll_once(skip_existing_on_first_poll=False)
    assert (summary.processed, summary.sent, summary.failed) == (1, 0, 1)
    assert called_send is False
    record = fax.get_auto_reply("F_FAKE_TEST")
    assert record is not None and record.status == "failed"
    assert "가짜 모드" in (record.error_message or "")
    assert runs_dir.exists()


def test_resolve_reply_recipient_prevents_self_loop_and_050() -> None:
    solapi_settings = SolapiSettings("key", "secret", "0303-0932-2146")

    with pytest.raises(ValueError, match="무한 루프"):
        fax_auto_reply.resolve_reply_recipient(
            "030309322146",
            solapi_settings,
            fax_auto_reply.AutoReplySettings(recipient_override=""),
        )

    with pytest.raises(ValueError, match="050X"):
        fax_auto_reply.resolve_reply_recipient(
            "0504-123-4567",
            solapi_settings,
            fax_auto_reply.AutoReplySettings(recipient_override=""),
        )

    assert (
        fax_auto_reply.resolve_reply_recipient(
            "알 수 없음",
            solapi_settings,
            fax_auto_reply.AutoReplySettings(recipient_override="042-350-4594"),
        )
        == "042-350-4594"
    )


def test_status_endpoint_returns_worker_state(monkeypatch, tmp_path) -> None:
    _setup_isolated_env(monkeypatch, tmp_path)
    response = client.get("/fax/auto-reply/status")
    assert response.status_code == 200
    body = response.json()
    assert body["settings"]["recipient_override"] == "042-350-4594"
    assert body["settings"]["family_id"] == "p01"
    assert body["settings"]["child_age"] == 25


def test_monitor_page_and_data_and_retry(monkeypatch, tmp_path) -> None:
    runs_dir = _setup_isolated_env(monkeypatch, tmp_path)
    run_dir = runs_dir / "20261206-221000_p01_v4"
    run_dir.mkdir()
    (run_dir / "reply.jpg").write_bytes(b"\xff\xd8\xff\xe0fake-jpeg")
    (run_dir / "letter.json").write_text('{"text": "엄마 안녕"}', encoding="utf-8")
    (run_dir / "reply.json").write_text('{"body": "민지야 안녕"}', encoding="utf-8")

    fax.claim_auto_reply("F_MON_1", status="failed")
    fax.update_auto_reply("F_MON_1", status="failed", run_id=run_dir.name, error_message="OCR 오류")

    html_res = client.get("/fax-monitor")
    assert html_res.status_code == 200
    assert "FAXAI 실팩스 자동 회신 전용 모니터" in html_res.text

    data_res = client.get("/fax/auto-reply/monitor-data")
    assert data_res.status_code == 200
    payload = data_res.json()
    assert len(payload["items"]) == 1
    assert payload["items"][0]["inkback"]["ocr_text"] == "엄마 안녕"
    assert payload["items"][0]["inkback"]["reply_text"] == "민지야 안녕"
    assert payload["items"][0]["inkback"]["has_preview_jpg"] is True

    img_res = client.get(f"/fax/auto-reply/runs/{run_dir.name}/preview.jpg")
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/jpeg"

    retry_res = client.post("/fax/auto-reply/retry/F_MON_1")
    assert retry_res.status_code == 200
    assert fax.get_auto_reply("F_MON_1") is None


def test_monitor_data_exposes_v5_pipeline_metadata_and_assets(monkeypatch, tmp_path) -> None:
    runs_dir = _setup_isolated_env(monkeypatch, tmp_path)
    run_dir = runs_dir / "20261211-232858_p03_v5"
    run_dir.mkdir()
    (run_dir / "reply.jpg").write_bytes(b"\xff\xd8\xff\xe0reply-jpeg")
    (run_dir / "photo.jpg").write_bytes(b"\xff\xd8\xff\xe0photo-jpeg")
    (run_dir / "reply.pdf").write_bytes(b"%PDF-1.4 reply")
    (run_dir / "fax_out.tiff").write_bytes(b"II*\x00tiff")
    (run_dir / "letter.json").write_text(
        '{"text": "은정이에게\\n요즘 조금 힘들어.", "method": "ocr", "unclear": []}',
        encoding="utf-8",
    )
    (run_dir / "family.json").write_text(
        '{"family_id": "p03", "parent_name": "최은정", "relation": "엄마", "child_name": "유나", "parent_birth_date": "1968-05-01"}',
        encoding="utf-8",
    )
    (run_dir / "persona.json").write_text(
        '{"family_id": "p03", "child_name": "유나", "child_age": 24, "parent_age": 24, "year": 1992, "mode": "기억", "as_of": "1992-11-20", "moment": "면접 가는 날 아침"}',
        encoding="utf-8",
    )
    (run_dir / "memories.json").write_text(
        '{"method": "기억 DB (pgvector, BAAI/bge-m3)", "top_k": [{"id": "m_028", "age": 23, "occurred_on": "1991-09-15", "kind": "사건", "event": "화장실에서 울었다", "score": 0.63}], "talk": [{"id": "t01_5", "n": 1, "who": "parent", "kind": "질문", "text": "웃기지?", "open": true}]}',
        encoding="utf-8",
    )
    (run_dir / "reply.json").write_text(
        '{"body": "유나에게\\n힘내.", "cited": ["m_028"], "removed": [], "fixes": [{"before": "물 틀어 놓고 울었어.", "after": "화장실에서 울었어.", "why": "근거 없음"}], "warnings": []}',
        encoding="utf-8",
    )
    (run_dir / "photo.json").write_text(
        '{"wanted": true, "caption": "신문 사러 가던 길", "date_stamp": "\'92 11 18", "made_by": "gemini-nano-banana-2.1", "file": "photo.jpg"}',
        encoding="utf-8",
    )
    (run_dir / "paper.json").write_text(
        '{"paper": "blank", "label": "완전 백지 (새하얀 종이, 검정 젤펜)", "who": "woman", "kept": false}',
        encoding="utf-8",
    )
    (run_dir / "talk.json").write_text(
        '{"thread": "p03", "exchange": {"n": 2, "cards": [{"id": "t02_1"}]}, "closed": ["t01_5"], "in_db": true}',
        encoding="utf-8",
    )

    fax.claim_auto_reply("F_V5_1", status="sent")
    fax.update_auto_reply("F_V5_1", status="sent", run_id=run_dir.name, recipient_number="042-350-4594")

    data_res = client.get("/fax/auto-reply/monitor-data")
    assert data_res.status_code == 200
    ib = data_res.json()["items"][0]["inkback"]
    assert ib["family"]["parent_name"] == "최은정"
    assert ib["letter"]["salutation_line"] == "은정이에게"
    assert ib["persona"]["as_of"] == "1992-11-20"
    assert ib["memories"]["top_k"][0]["id"] == "m_028"
    assert ib["memories"]["talk"][0]["id"] == "t01_5"
    assert ib["verification"]["passed_sources"] is True
    assert ib["verification"]["passed_timeline"] is True
    assert len(ib["verification"]["fixes"]) == 1
    assert ib["photo"]["date_stamp"] == "'92 11 18"
    assert ib["paper"]["paper"] == "blank"
    assert ib["talk"]["letter_no"] == 2
    assert ib["has_photo_jpg"] is True
    assert ib["has_reply_pdf"] is True

    photo_res = client.get(f"/fax/auto-reply/runs/{run_dir.name}/photo.jpg")
    assert photo_res.status_code == 200
    assert photo_res.headers["content-type"] == "image/jpeg"

    pdf_res = client.get(f"/fax/auto-reply/runs/{run_dir.name}/reply.pdf")
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
