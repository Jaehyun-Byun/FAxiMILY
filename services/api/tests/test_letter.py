# (2026-11-25) @Gomchiiii 임의 한국어 답장의 생성·자동 보관·목록·상세 조회 API를 확인하는 파일입니다.

import sqlite3
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app import fax, letter, solapi_fax
from app.main import app


client = TestClient(app)


def test_generate_random_reply_from_allowed_sentences(monkeypatch) -> None:
    expected_reply = letter.RANDOM_REPLIES[0]
    monkeypatch.setattr(
        letter.secrets,
        "choice",
        lambda replies: replies[0],
    )

    assert letter.generate_random_reply() == expected_reply


def test_generate_and_archive_reply(monkeypatch, tmp_path) -> None:
    database_path = tmp_path / "archive.db"
    expected_reply = "테스트용 한국어 답장입니다."
    monkeypatch.setattr(letter, "LETTER_DATABASE_PATH", database_path)
    monkeypatch.setattr(letter, "generate_random_reply", lambda: expected_reply)

    response = client.post("/letters")

    assert response.status_code == 201
    assert response.json()["content"] == expected_reply
    assert response.json()["id"] == 1

    with sqlite3.connect(database_path) as connection:
        stored_letter = connection.execute(
            "SELECT content FROM generated_letter WHERE id = 1"
        ).fetchone()

    assert stored_letter == (expected_reply,)


def test_generate_inkback_reply_and_archive(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(letter, "LETTER_DATABASE_PATH", tmp_path / "archive.db")
    received: list[letter.InkbackLetterInput] = []

    def fake_generate(request: letter.InkbackLetterInput) -> dict[str, str]:
        received.append(request)
        return {
            "run_id": "run-p01-25",
            "content": "Inkback이 만든 답장",
            "image_file": "reply.jpg",
        }

    monkeypatch.setattr(letter, "generate_inkback_reply", fake_generate)

    response = client.post(
        "/letters/inkback",
        json={"content": "엄마, 잘 지내?", "family_id": "p01", "child_age": 25},
    )

    assert response.status_code == 201
    assert response.json()["run_id"] == "run-p01-25"
    assert response.json()["image_file"] == "reply.jpg"
    assert response.json()["content"] == "Inkback이 만든 답장"
    assert received[0].family_id == "p01"
    assert received[0].child_age == 25


def test_generate_inkback_reply_rejects_empty_content() -> None:
    response = client.post("/letters/inkback", json={"content": "   "})

    assert response.status_code == 422


def test_generate_inkback_reply_from_received_fax(monkeypatch, tmp_path) -> None:
    incoming_directory = tmp_path / "incoming"
    incoming_directory.mkdir()
    document_path = incoming_directory / "received.pdf"
    document_path.write_bytes(b"%PDF-received-letter")
    monkeypatch.setattr(fax, "FAX_DATABASE_PATH", tmp_path / "fax.db")
    monkeypatch.setattr(letter, "LETTER_DATABASE_PATH", tmp_path / "archive.db")
    monkeypatch.setattr(solapi_fax, "RECEIVED_FAX_DIRECTORY", incoming_directory)
    event_id = fax.save_fax_event(
        direction=fax.FaxDirection.incoming,
        remote_number="02-1234-5678",
        text="수신 팩스 1페이지",
        event_status="received",
        created_at=datetime.now(timezone.utc),
        document_path=str(document_path),
    )
    received: list[tuple[letter.InkbackFaxInput, object]] = []

    def fake_generate(request, path):
        received.append((request, path))
        return {"run_id": "fax-run", "content": "팩스를 읽고 만든 답장", "image_file": "reply.jpg"}

    monkeypatch.setattr(letter, "generate_inkback_fax_reply", fake_generate)

    response = client.post(
        "/letters/inkback/from-fax",
        json={"event_id": event_id, "family_id": "p01", "child_age": 25},
    )

    assert response.status_code == 201
    assert response.json()["run_id"] == "fax-run"
    assert received[0][0].event_id == event_id
    assert received[0][1] == document_path.resolve()


def test_generate_inkback_reply_rejects_unstored_fax_path(monkeypatch, tmp_path) -> None:
    incoming_directory = tmp_path / "incoming"
    incoming_directory.mkdir()
    outside_document = tmp_path / "outside.pdf"
    outside_document.write_bytes(b"%PDF-outside")
    monkeypatch.setattr(fax, "FAX_DATABASE_PATH", tmp_path / "fax.db")
    monkeypatch.setattr(solapi_fax, "RECEIVED_FAX_DIRECTORY", incoming_directory)
    event_id = fax.save_fax_event(
        direction=fax.FaxDirection.incoming,
        remote_number="02-1234-5678",
        text="잘못된 경로",
        event_status="received",
        created_at=datetime.now(timezone.utc),
        document_path=str(outside_document),
    )

    response = client.post("/letters/inkback/from-fax", json={"event_id": event_id})

    assert response.status_code == 404


def test_list_archived_replies_newest_first(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(
        letter,
        "LETTER_DATABASE_PATH",
        tmp_path / "archive.db",
    )
    letter.save_generated_reply(
        "먼저 생성된 편지",
        datetime(2026, 11, 24, 9, 0, tzinfo=timezone.utc),
    )
    letter.save_generated_reply(
        "나중에 생성된 편지",
        datetime(2026, 11, 25, 9, 0, tzinfo=timezone.utc),
    )

    response = client.get("/letters")

    assert response.status_code == 200
    assert [item["content_preview"] for item in response.json()] == [
        "나중에 생성된 편지",
        "먼저 생성된 편지",
    ]


def test_get_archived_reply_detail(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(
        letter,
        "LETTER_DATABASE_PATH",
        tmp_path / "archive.db",
    )
    letter_id = letter.save_generated_reply(
        "상세 조회할 편지",
        datetime(2026, 11, 25, 9, 0, tzinfo=timezone.utc),
    )

    response = client.get(f"/letters/{letter_id}")

    assert response.status_code == 200
    assert response.json()["content"] == "상세 조회할 편지"
    assert client.get("/letters/9999").status_code == 404
