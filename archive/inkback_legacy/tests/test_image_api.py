# (2026-12-09) @Jaehyun-Byun 이미지 모델 연결(image_api.py)이 키가 없으면 부르지 않고, 요청을 문서대로 만들고, 답에서 그림을 꺼내고, 막힌 요청과 빈 답과 접속 실패를 알아듣게 알리는지 확인하는 테스트입니다. 진짜 이미지 모델은 부르지 않습니다 (httpx.post를 바꿔 끼운다).

import base64
import re

import httpx
import pytest

import config
import image_api

PNG = b"\x89PNG fake picture"


def answer_with(part: dict) -> dict:
    """그림 조각 하나가 든 generateContent 답 (앞에 글 조각이 하나 있다)."""
    return {"candidates": [{"content": {"parts": [{"text": "여기 있어요"}, part]}, "finishReason": "STOP"}]}


def test_needs_a_key():
    """키(.env의 GEMINI_API_KEY)가 없으면 부르지 않는다."""
    with pytest.raises(image_api.ImageError, match="GEMINI_API_KEY가 없다"):
        image_api.generate("장면")


@pytest.mark.parametrize(
    "part",
    [
        {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(PNG).decode()}},
        {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(PNG).decode()}},
    ],
)
def test_picture_reads_both_spellings(part):
    """문서의 예시는 inlineData와 inline_data 두 가지로 적는다. 둘 다 받고, 글 조각은 건너뛴다."""
    assert image_api.picture(answer_with(part)) == (PNG, "image/png")


@pytest.mark.parametrize(
    "answer, message",
    [
        ({"promptFeedback": {"blockReason": "SAFETY"}}, "요청이 막혔다 (SAFETY)"),
        ({"candidates": [{"content": {"parts": []}, "finishReason": "IMAGE_SAFETY"}]}, "그림이 오지 않았다 (IMAGE_SAFETY)"),
        ({}, "그림이 오지 않았다 (빈 답)"),
    ],
)
def test_no_picture_is_explained(answer, message):
    with pytest.raises(image_api.ImageError, match=re.escape(message)):
        image_api.picture(answer)


def test_request_follows_the_docs(monkeypatch):
    """generateContent 요청: 키는 머리말(x-goog-api-key)에만, 그림만 달라고(responseModalities IMAGE) 3:2로. 참고 사진은 base64로 붙인다."""
    sent = {}

    def post(url, *, json, headers, timeout):
        sent.update(url=url, json=json, headers=headers, timeout=timeout)
        return httpx.Response(200, json=answer_with({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(PNG).decode()}}))

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(image_api.httpx, "post", post)
    assert image_api.generate("자취방 창가", reference=(b"old photo", "image/jpeg")) == (PNG, "image/jpeg")
    assert sent["url"] == image_api.ENDPOINT.format(model=config.IMAGE_MODEL)
    assert sent["headers"] == {"x-goog-api-key": "test-key"} and "test-key" not in sent["url"]
    assert sent["timeout"] == image_api.TIMEOUT
    reference = {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(b"old photo").decode()}}
    assert sent["json"]["contents"] == [{"role": "user", "parts": [{"text": "자취방 창가"}, reference]}]
    assert sent["json"]["generationConfig"] == {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "3:2"}}


def test_errors_are_explained_without_the_key(monkeypatch):
    """오류 답은 상태 번호와 사람이 읽을 까닭으로, 접속 실패는 오류 종류로 알린다. 키는 어디에도 나오지 않는다."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(image_api.httpx, "post", lambda *args, **kwargs: httpx.Response(429, json={"error": {"message": "Resource exhausted"}}))
    with pytest.raises(image_api.ImageError, match="이미지 모델이 429로 답했다: Resource exhausted") as error:
        image_api.generate("장면")
    assert "test-key" not in str(error.value)

    def unreachable(*args, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(image_api.httpx, "post", unreachable)
    with pytest.raises(image_api.ImageError, match="이미지 모델에 닿지 못했다: ConnectError"):
        image_api.generate("장면")
