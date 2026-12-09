# (2026-12-09) @Jaehyun-Byun 팩스 서버의 입구(api_generate.py)가 표준 입력으로 받은 편지로 답장을 끝까지 만들고, 결과 JSON에 편지 묶음과 몇 번째 편지인지, 사진 파일을 담는지 확인하는 테스트입니다. 서버처럼 따로 띄우지 않고 같은 프로세스에서 표준 입력만 바꿔 부릅니다 (API 키가 없으니 가짜 모드, 돈이 들지 않는다).

import io
import json
import sys

import pytest

import api_generate
import config
import letter_thread
import run_folder
from steps import step9_remember_letters


@pytest.fixture(autouse=True)
def v5(monkeypatch):
    """.env의 지시서가 무엇이든 v5(사진 칸이 있는 지시서)로 돈다."""
    monkeypatch.setattr(config, "PROMPT_TEMPLATE", "reply_v5.txt")


def call(monkeypatch, capsys, **payload) -> tuple[dict, str]:
    """api_generate.main()에 payload를 표준 입력으로 넣고 (결과 JSON, 표준 오류에 남은 글)을 돌려준다."""
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"family_id": "p01", "child_age": 25, **payload}, ensure_ascii=False)))
    assert api_generate.main() == 0
    captured = capsys.readouterr()
    return json.loads(captured.out.strip().splitlines()[-1]), captured.err


def test_same_family_faxes_become_one_thread(runs_dir, threads_dir, monkeypatch, capsys):
    """같은 가족의 팩스는 가족 id 묶음으로 이어진다. 키가 없어 가짜 모드라 묶음 이름은 "p01_가짜"다.
    사진을 늘 붙이게 하면 결과에 photo_file이 붙는다."""
    first, _ = call(monkeypatch, capsys, content="엄마, 나 이사했어.", photo="always")
    run_dir = runs_dir / first["run_id"]
    assert (first["image_file"], first["fax_file"], first["fake"]) == ("reply.jpg", "fax_out.tiff", True)
    assert (first["thread"], first["letter_no"], first["remembered"], first["photo_file"]) == ("p01_가짜", 1, True, "photo.jpg")
    assert first["content"] == run_folder.read(run_dir, "reply.json").body
    assert (run_dir / "reply.jpg").is_file() and (run_dir / "photo.jpg").is_file()

    second, _ = call(monkeypatch, capsys, content="엄마, 이사한 집 좋아.", photo="never")
    assert (second["thread"], second["letter_no"]) == ("p01_가짜", 2) and "photo_file" not in second
    assert len(letter_thread.load("p01_가짜").exchanges) == 2 and not (threads_dir / "p01").exists()


def test_empty_thread_is_a_one_off_letter(runs_dir, threads_dir, monkeypatch, capsys):
    """thread에 빈 글자를 주면 쌓지 않는 한 번짜리 편지다."""
    result, _ = call(monkeypatch, capsys, content="엄마, 안녕.", thread="", photo="never")
    assert (result["thread"], result["letter_no"], result["remembered"]) == ("", 1, True)
    assert letter_thread.names() == []


def test_letter_memory_failure_still_sends_the_reply(runs_dir, threads_dir, monkeypatch, capsys):
    """9단계(편지 기억)만 실패하면 답장은 다 만들어졌으니 보낸다. remembered가 false이고, 까닭은 서버 기록(표준 오류)에 남는다."""

    def broken(run_dir):
        raise RuntimeError("묶음 파일을 쓰지 못했다")

    monkeypatch.setattr(step9_remember_letters, "run", broken)
    result, err = call(monkeypatch, capsys, content="엄마, 안녕.", photo="never")
    assert (result["thread"], result["letter_no"], result["remembered"]) == ("p01_가짜", 1, False)
    assert "편지 기억(9단계)을 하지 못했다: RuntimeError: 묶음 파일을 쓰지 못했다" in err
    assert letter_thread.names() == []


def test_bad_thread_name_stops_before_any_run(runs_dir, monkeypatch):
    """묶음 이름에는 한글, 영문, 숫자, _, -만 쓴다 (폴더 밖으로 나가지 않게). 실행 폴더를 만들기 전에 멈춘다."""
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"family_id": "p01", "content": "안녕", "thread": "../밖"})))
    with pytest.raises(ValueError):
        api_generate.main()
    assert not runs_dir.exists() or not any(runs_dir.iterdir())
