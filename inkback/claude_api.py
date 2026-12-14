# (2026-12-04) @Jaehyun-Byun Claude API를 부르는 곳을 한곳에 모은 파일입니다. 1, 5, 6단계가 같이 쓰고, 거절, 길이 초과, 토큰 기록, 가짜 모드를 여기서 한 번만 처리합니다.

"""
Claude 부르기

parse()    지시문(과 사진)을 보내고, 정해 둔 모양(data_shapes의 pydantic 모양)으로 검사된 답을 받는다
track()    그동안 부른 모델과 토큰 수를 모은다 (run_folder.run_step이 run.json에 남긴다)
faking()   이 안에서는 Claude 대신 단계가 건넨 예시 답을 돌려준다 (가짜 모드: API 키, 비용 없이 흐름 시험)
"""

from contextlib import contextmanager
from contextvars import ContextVar

from pydantic import ValidationError

import config


class _AnthropicModule:
    """가짜 모드에서는 SDK를 불러오지 않고, 실제 호출 직전에만 불러온다."""

    def Anthropic(self):
        import anthropic as sdk

        return sdk.Anthropic()


anthropic = _AnthropicModule()

# 안전 분류기가 드물게 거절하면, 서버가 같은 요청을 대체 모델로 다시 돌린다
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# 대체 모델이 없는 모델 (이름의 앞부분). Haiku 5.5는 서버 대체를 받지 않아서 fallbacks를 붙이지 않는다.
# 거절하면 그대로 거절로 끝나고, 아래 parse()가 "거절했다"고 알린다
NO_FALLBACK = ("claude-haiku",)
FAKE_MODEL = "가짜"  # 가짜 모드의 호출은 이 이름으로 run.json에 남는다

_calls: ContextVar[list | None] = ContextVar("claude_calls", default=None)
_fake: ContextVar[bool] = ContextVar("claude_fake", default=False)


@contextmanager
def track():
    """이 블록 안에서 부른 Claude 호출의 모델과 토큰 수를 목록으로 모은다."""
    calls: list[dict] = []
    token = _calls.set(calls)
    try:
        yield calls
    finally:
        _calls.reset(token)


@contextmanager
def faking(on: bool = True):
    """on이면 이 블록 안의 parse()가 Claude를 부르지 않고 example을 돌려준다."""
    token = _fake.set(on)
    try:
        yield
    finally:
        _fake.reset(token)


def parse(
    *,
    model: str,
    system: str,
    user: str | list[dict],
    output_format,
    example=None,
    effort: str | None = None,
    max_tokens: int = 16000,
):
    """system 지시문과 user 메시지를 보내고, output_format 모양으로 검사된 답을 돌려준다.

    user는 글자 하나, 또는 사진과 글을 함께 보낼 때는 내용 묶음 목록이다.
      [{"type": "image", "source": {...}}, {"type": "text", "text": "..."}]
    example은 가짜 모드에서 Claude 대신 돌려줄 답이다. 단계의 EXAMPLE을 넘긴다.
    """
    if _fake.get():
        if example is None:
            raise RuntimeError("가짜 모드인데 돌려줄 예시 답(example)이 없다")
        _record(FAKE_MODEL, 0, 0)
        return output_format.model_validate(example)

    if not config.has_api_key():
        raise RuntimeError("API 키가 없다. inkback\\.env의 ANTHROPIC_API_KEY에 키를 넣거나, 가짜 모드로 돌린다")

    request = {
        "model": model,
        "max_tokens": max_tokens,
        "system": system,
        "messages": [{"role": "user", "content": user}],
        "output_format": output_format,
    }
    if not model.startswith(NO_FALLBACK):
        request["betas"] = [FALLBACK_BETA]
        request["fallbacks"] = "default"
    if effort:
        request["output_config"] = {"effort": effort}

    client = anthropic.Anthropic()
    last_error: Exception | None = None
    for attempt in range(2):
        req = dict(request)
        if attempt == 1:
            # 1차 시도에서 thinking 과다 등으로 JSON이 잘렸을 때(json_invalid) effort를 낮춰 안전하게 1회 재시도한다
            if req.get("output_config", {}).get("effort") in (None, "high", "max"):
                req["output_config"] = {"effort": "medium"}
        try:
            response = client.beta.messages.parse(**req)
        except ValidationError as exc:
            last_error = exc
            if attempt == 0:
                continue
            raise
        usage = getattr(response, "usage", None)
        # 대체 모델로 넘어갔으면 실제로 답한 모델이 남는다
        _record(getattr(response, "model", "") or "", getattr(usage, "input_tokens", 0), getattr(usage, "output_tokens", 0))

        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            raise RuntimeError(f"AI가 응답을 거절했습니다 (분류: {category}). 편지나 지시문을 확인해 주세요")
        if response.stop_reason == "max_tokens":
            if attempt == 0:
                continue
            raise RuntimeError("답이 길이 제한(max_tokens)에서 잘렸습니다")
        if response.parsed_output is None:
            if attempt == 0:
                continue
            raise RuntimeError("답을 정해 둔 JSON 형식으로 읽지 못했습니다")
        return response.parsed_output
    assert last_error is not None
    raise last_error


def _record(model: str, input_tokens: int | None, output_tokens: int | None) -> None:
    """track() 안이면 이번 호출을 적는다."""
    calls = _calls.get()
    if calls is not None:
        calls.append({"model": model, "input_tokens": input_tokens or 0, "output_tokens": output_tokens or 0})
