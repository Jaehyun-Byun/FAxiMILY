# (2026-12-08) @Jaehyun-Byun 그 시절 사진 부록(7단계)이 쓰는 이미지 모델(Google Gemini API)을 부르는 곳을 한곳에 모은 파일입니다. 키가 없으면 부르지 않고, 부를 때마다 한 장에 돈이 듭니다.

"""
이미지 모델 부르기 (Google Gemini API)

generate(prompt, reference=None)  글(과 참고 사진 한 장)을 보내고 그림 한 장을 (바이트, 형식)으로 받는다
picture(answer)                   API의 답(JSON)에서 그림을 꺼낸다. 막혔거나 그림이 없으면 까닭과 함께 ImageError

부르는 법 (REST, 2026-12-08에 공식 문서로 확인)
    POST https://generativelanguage.googleapis.com/v1beta/models/<모델>:generateContent
    머리말 x-goog-api-key: .env의 GEMINI_API_KEY (주소에 키를 넣지 않아 기록에 남지 않는다)
    본문   contents[0].parts = [{"text": 장면 글}, {"inlineData": 참고 사진}]
           generationConfig = {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "3:2"}}
    답     candidates[0].content.parts[i].inlineData.data (base64) / 막히면 promptFeedback.blockReason
    문서   https://aistudio.google.com/docs/image-generation
           https://aistudio.google.com/api-reference/generate-content

비용: 한 장에 약 0.034달러 (gemini-nano-banana-2.1, 1K 크기, 2026년 12월 가격표 https://aistudio.google.com/docs/pricing).
만든 그림에는 Google의 보이지 않는 워터마크(SynthID)가 들어간다.
이 파일은 키 값을 출력하지 않는다. 가짜 모드와 테스트에서는 7단계가 이 파일을 부르지 않는다.
"""

import base64
import os

import httpx

import config

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
ASPECT = "3:2"  # 그 시절 사진관 인화지(4x6인치, 10x15cm)의 비율. 편지지 다듬기(paper_restyle)는 aspect="3:4"를 따로 준다
TIMEOUT = 90  # 초. 그림 한 장은 보통 10~30초 걸린다. 팩스 서버가 엔진 전체를 300초까지 기다리므로 길게 두지 않는다


class ImageError(RuntimeError):
    """이미지 모델이 그림을 주지 않았다 (키 없음, 요청이 막힘, 빈 답, 접속 문제)."""


def generate(
    prompt: str, *, reference: tuple[bytes, str] | list[tuple[bytes, str]] | None = None, model: str | None = None, aspect: str | None = None
) -> tuple[bytes, str]:
    """장면 글(과 참고 사진)을 보내고 그림 한 장의 (바이트, 형식)을 돌려준다. reference는 (사진 바이트, "image/jpeg").

    참고 사진이 여럿이면 목록으로 준다 (보낸 순서대로 첫째, 둘째 그림. 편지지 다듬기가 1장을 함께 보낸다).
    """
    key = os.getenv("GEMINI_API_KEY", "")
    if not key:
        raise ImageError("GEMINI_API_KEY가 없다 (.env)")
    parts: list[dict] = [{"text": prompt}]
    for data, mime in [reference] if isinstance(reference, tuple) else reference or []:
        parts.append({"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode("ascii")}})
    body = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect or ASPECT}},
    }
    try:
        response = httpx.post(
            ENDPOINT.format(model=model or config.IMAGE_MODEL),
            json=body,
            headers={"x-goog-api-key": key},
            timeout=TIMEOUT,
        )
    except httpx.HTTPError as error:
        raise ImageError(f"이미지 모델에 닿지 못했다: {type(error).__name__}") from None
    if response.status_code != 200:
        raise ImageError(f"이미지 모델이 {response.status_code}로 답했다: {_error_text(response)}")
    return picture(response.json())


def picture(answer: dict) -> tuple[bytes, str]:
    """generateContent의 답에서 첫 그림의 (바이트, 형식)을 꺼낸다.

    문서의 예시는 inlineData와 inline_data 두 가지 표기를 다 쓰므로 둘 다 받는다.
    """
    blocked = (answer.get("promptFeedback") or {}).get("blockReason")
    if blocked:
        raise ImageError(f"요청이 막혔다 ({blocked}). 장면 글을 바꿔 다시 시도한다")
    candidates = answer.get("candidates") or []
    for candidate in candidates:
        for part in (candidate.get("content") or {}).get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                return base64.b64decode(inline["data"]), mime
    reasons = [candidate.get("finishReason", "") for candidate in candidates]
    raise ImageError(f"그림이 오지 않았다 ({', '.join(reason for reason in reasons if reason) or '빈 답'})")


def _error_text(response: httpx.Response) -> str:
    """오류 답의 사람이 읽을 부분 (300자까지). 키는 요청 머리말에만 있어 여기 나오지 않는다."""
    try:
        return str(response.json().get("error", {}).get("message", ""))[:300]
    except ValueError:
        return response.text[:300]
