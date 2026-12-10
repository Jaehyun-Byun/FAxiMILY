# (2026-11-29) @Jaehyun-Byun 실행 폴더를 만들고, 그 안의 파일을 모양 검사와 함께 읽고 쓰며, 단계를 실행해 run.json에 기록하는 파일입니다.

"""
실행 폴더 다루기

create()     새 실행 폴더에 주문서, 가족 사본, 지난 편지(history.json), 들어온 편지를 넣는다 (simulate, studio, 서버가 쓴다)
read()       파일을 읽고 schemas의 모양으로 확인한다
write()      모양을 확인한 뒤 파일을 쓴다
run_step()   단계 하나를 실행하고 결과(상태, 걸린 시간, 토큰, 대역 여부)를 run.json에 남긴다
output_of()  단계가 만든 파일을 찾는다 (대역이 다른 이름으로 만든 파일도)
summary()    실행 기록 한 줄: 걸린 시간, 토큰, 지시서, 생각 깊이, 대역이 돈 단계

서버처럼 이 파일을 못 쓰는 쪽은 같은 이름과 모양으로 파일을 직접 넣은 뒤 run_engine.py를 부르면 된다.
"""

import inspect
import json
import re
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from pydantic import BaseModel, ValidationError

import claude_api
import config
import data_shapes
import letter_thread

RUNS_DIR = config.OUT_DIR / "runs"


@dataclass
class StepResult:
    status: str  # "done" | "not_built" | "missing_input" | "error"
    message: str
    seconds: float = 0.0
    calls: list[dict] = field(default_factory=list)
    output: str = ""  # 만든 파일 이름
    stand_in: bool = False  # 진짜 단계 대신 대역이 돌았나


def create(
    request: data_shapes.Request,
    family: data_shapes.Family,
    *,
    letter_text: str | None = None,
    fax: tuple[str, bytes] | None = None,
    history: data_shapes.History | None = None,
) -> Path:
    """새 실행 폴더를 만들고 주문서(request.json), 가족 사본(family.json), 지난 편지(history.json), 들어온 편지를 넣는다.

    편지는 글(letter_text)이나 사진(fax: 파일 이름과 내용) 중 하나만 넣는다.
    history를 주지 않으면 주문서의 편지 묶음(thread)에서 읽는다 (letter_thread.load). 묶음이 비면 빈 기록이다.
    """
    if (letter_text is None) == (fax is None):
        raise ValueError("편지는 글이나 사진 중 하나만 넣는다")
    if letter_text is not None and not letter_text.strip():
        raise ValueError("편지 내용이 비어 있다")
    if fax is not None and Path(fax[0]).suffix.lower() not in data_shapes.FAX_SUFFIXES:
        raise ValueError(f"사진 편지는 {', '.join(data_shapes.FAX_SUFFIXES)} 파일만 받는다")
    if request.family_id != family.family_id:
        raise ValueError(f"주문서의 가족({request.family_id})과 가족 데이터({family.family_id})가 다르다")
    if history is None:
        history = letter_thread.load(request.thread)
    if history.family_id and history.family_id != family.family_id:
        raise ValueError(
            f"편지 묶음 {request.thread}은(는) 가족 {history.family_id}의 묶음이다. "
            f"가족 {family.family_id}의 편지는 다른 묶음 이름으로 보낸다"
        )

    run_dir = _new_folder(request)
    write(run_dir, "request.json", request)
    write(run_dir, "family.json", family)
    write(run_dir, "history.json", history)
    if letter_text is not None:
        write(run_dir, "letter_in.txt", letter_text.strip() + "\n")
    else:
        filename, data = fax
        (run_dir / f"fax_in{Path(filename).suffix.lower()}").write_bytes(data)
    write(run_dir, "run.json", data_shapes.RunLog(run_id=run_dir.name, created_at=datetime.now()))
    return run_dir


def list_runs() -> list[Path]:
    """최근 실행이 먼저 오도록 실행 폴더 목록을 돌려준다."""
    if not RUNS_DIR.exists():
        return []
    return sorted((d for d in RUNS_DIR.iterdir() if d.is_dir()), reverse=True)


def find(run_dir: Path, pattern: str) -> Path | None:
    """실행 폴더에서 이름이나 패턴(fax_in.*)에 맞는 파일을 찾는다. "a|b"는 둘 중 먼저 있는 것."""
    for one in pattern.split("|"):
        matches = sorted(run_dir.glob(one))
        if matches:
            return matches[0]
    return None


def read(run_dir: Path, name: str):
    """실행 폴더의 파일을 읽는다. JSON이면 schemas의 모양으로 확인해 돌려주고, 아니면 글자 그대로 돌려준다."""
    path = run_dir / name
    if not path.exists():
        raise FileNotFoundError(f"{name}이(가) 없다. {_how_to_get(name)}")
    text = path.read_text(encoding="utf-8")
    shape = data_shapes.RUN_FILES.get(name)
    if shape is None:
        return text
    try:
        return shape.model_validate_json(text)
    except ValidationError as error:
        raise ValueError(data_shapes.explain(name, error)) from None


def write(run_dir: Path, name: str, data) -> Path:
    """모양을 확인한 뒤 실행 폴더에 쓰고 그 경로를 돌려준다. data는 모양 객체, dict, JSON 글자 모두 된다."""
    path = run_dir / name
    shape = data_shapes.RUN_FILES.get(name)
    if shape is None:
        path.write_text(str(data), encoding="utf-8")
        return path
    try:
        if isinstance(data, str):
            obj = shape.model_validate_json(data)
        elif type(data) is shape:
            obj = data
        else:
            obj = shape.model_validate(data.model_dump() if isinstance(data, BaseModel) else data)
    except ValidationError as error:
        raise ValueError(data_shapes.explain(name, error)) from None
    path.write_text(json.dumps(obj.model_dump(mode="json"), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def run_step(step, run_dir: Path) -> StepResult:
    """단계 하나를 실행하고, 결과를 사람이 읽을 수 있는 상태로 돌려주며 run.json에 남긴다.

    진짜 단계가 아직 없으면(NotImplementedError) 그 단계 파일의 대역(stand_in)이 대신 돈다.
    주문서가 가짜 모드면 Claude 대신 단계의 예시 답을 쓴다.
    """
    started = time.perf_counter()
    calls: list[dict] = []
    missing = [name for name in step.INPUTS if find(run_dir, name) is None]
    if missing:
        names = ", ".join(name.replace("|", " 또는 ") for name in missing)
        result = StepResult("missing_input", f"{names}이(가) 없다. {_how_to_get(missing[0])}")
    else:
        try:
            with claude_api.track() as calls, claude_api.faking(_is_fake(run_dir)):
                out, stand_in = _run(step, run_dir)
            note = f" (대역: {stand_in_note(step)})" if stand_in else ""
            result = StepResult("done", f"{Path(out).name} 생성{note}", output=Path(out).name, stand_in=stand_in)
        except NotImplementedError as error:
            result = StepResult("not_built", str(error))
        except Exception:
            result = StepResult("error", traceback.format_exc())
    result.seconds = round(time.perf_counter() - started, 2)
    result.calls = list(calls)
    _record(run_dir, step, result)
    return result


def stand_in_note(step) -> str:
    """대역이 하는 일 한 줄 (대역 함수 설명의 첫 줄). 대역이 없으면 빈 글자."""
    func = getattr(step, "stand_in", None)
    doc = inspect.getdoc(func) if func else None
    return doc.splitlines()[0] if doc else ""


def output_of(step, run_dir: Path) -> Path | None:
    """단계가 만든 파일. 없으면 None. 대역이 OUTPUT과 다른 이름(reply.md 등)으로 만들었으면 run.json에 남은 이름으로 찾는다."""
    path = find(run_dir, step.OUTPUT)
    if path is None:
        entry = _log(run_dir).steps.get(str(step.STEP))
        if entry and entry.status == "done" and entry.output:
            path = find(run_dir, entry.output)
    return path


def summary(run_dir: Path) -> str:
    """실행 기록 한 줄: "22초, 토큰 3,456, 지시서 v1, 깊이 high, 대역 3 6 7"."""
    settings = read(run_dir, "request.json").settings
    entries = sorted(_log(run_dir).steps.items(), key=lambda item: int(item[0]))
    seconds = sum(entry.seconds for _, entry in entries)
    tokens = sum(call.input_tokens + call.output_tokens for _, entry in entries for call in entry.calls)
    parts = [f"{seconds:.1f}초" if seconds < 10 else f"{seconds:.0f}초"]
    if settings.fake:
        parts += ["가짜 모드", f"지시서 {_version(settings.reply_prompt)}"]
    else:
        parts += [f"토큰 {tokens:,}"] if tokens else []
        parts += [f"지시서 {_version(settings.reply_prompt)}", f"깊이 {settings.effort}"]
    stand_ins = [key for key, entry in entries if entry.status == "done" and entry.stand_in]
    if stand_ins:
        parts.append("대역 " + " ".join(stand_ins))
    return ", ".join(parts)


def _run(step, run_dir: Path) -> tuple[Path, bool]:
    """진짜 단계를 돌리고, 아직 없으면 대역을 돌린다. (만든 파일, 대역이었나)를 돌려준다."""
    try:
        return step.run(run_dir), False
    except NotImplementedError:
        if not hasattr(step, "stand_in"):
            raise
    return step.stand_in(run_dir), True


def _is_fake(run_dir: Path) -> bool:
    """주문서가 가짜 모드를 골랐나. 주문서가 없거나 깨졌으면 진짜로 본다 (주문서를 읽는 단계가 따로 알린다)."""
    try:
        return read(run_dir, "request.json").settings.fake
    except (FileNotFoundError, ValueError):
        return False


def _log(run_dir: Path) -> data_shapes.RunLog:
    """run.json을 읽는다. 없거나 깨졌으면 빈 기록으로 새로 시작한다."""
    try:
        return read(run_dir, "run.json")
    except (FileNotFoundError, ValueError):
        return data_shapes.RunLog(run_id=run_dir.name, created_at=datetime.now())


def _version(reply_prompt: str) -> str:
    """지시서 파일 이름에서 버전만: reply_v1.txt -> v1."""
    return Path(reply_prompt).stem.removeprefix("reply_")


def _how_to_get(name: str) -> str:
    if any(name in option.split("|") or name == option for option in data_shapes.CALLER_FILES):
        return "실행을 만들 때 함께 넣는다"
    return "앞 단계를 먼저 실행한다"


def _record(run_dir: Path, step, result: StepResult) -> None:
    """run.json에 이 단계의 마지막 결과를 남긴다. run.json이 없거나 깨졌으면 새로 시작한다."""
    log = _log(run_dir)
    log.steps[str(step.STEP)] = data_shapes.StepLog(
        name=step.NAME,
        status=result.status,
        message=_last_line(result.message),
        output=result.output,
        stand_in=result.stand_in,
        seconds=result.seconds,
        at=datetime.now(),
        calls=[data_shapes.Call(**call) for call in result.calls],
    )
    write(run_dir, "run.json", log)


def _last_line(message: str) -> str:
    """오류 추적처럼 긴 글은 마지막 줄만 남긴다."""
    lines = [line for line in message.strip().splitlines() if line.strip()]
    return lines[-1][:500] if lines else ""



def retarget(run_dir: Path, family: data_shapes.Family) -> str:
    """실행 폴더를 다른 가족에게 보낸다 (2026-12-10): 1단계가 읽은 편지가 "순영이에게"로 시작하면 이순영의 가족으로.

    request.json의 가족과 편지 묶음, family.json, history.json을 새 가족 것으로 바꾼다.
    묶음이 옛 가족의 기본 묶음(p01, p01_가짜)이었거나 다른 가족의 묶음이면 새 가족의 기본 묶음으로 옮긴다.
    부모마다 묶음이 따로라, 미정과 주고받은 편지와 순영과 주고받은 편지는 섞이지 않는다. 바꾼 묶음 이름을 돌려준다.
    """
    request = read(run_dir, "request.json")
    fake = request.settings.fake
    thread = request.thread
    if thread:
        if thread == letter_thread.default_name(request.family_id, fake):
            thread = letter_thread.default_name(family.family_id, fake)
        owner = letter_thread.load(thread).family_id
        if owner and owner != family.family_id:
            thread = letter_thread.default_name(family.family_id, fake)
    write(run_dir, "request.json", request.model_copy(update={"family_id": family.family_id, "thread": thread}))
    write(run_dir, "family.json", family)
    write(run_dir, "history.json", letter_thread.load(thread))
    return thread


def _new_folder(request: data_shapes.Request) -> Path:
    """이름만 보고 무엇을 돌렸는지 알 수 있게 짓는다: 날짜-시각_시험편지_가족_지시서버전."""
    parts = [
        datetime.now().strftime("%Y%m%d-%H%M%S"),
        request.letter_id,
        request.family_id,
        _version(request.settings.reply_prompt),
    ]
    name = "_".join(re.sub(r"[^\w-]", "-", part) for part in parts if part)
    run_dir, count = RUNS_DIR / name, 1
    while run_dir.exists():
        count += 1
        run_dir = RUNS_DIR / f"{name}-{count}"
    run_dir.mkdir(parents=True)
    return run_dir
