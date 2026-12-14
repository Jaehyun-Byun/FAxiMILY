# (2026-12-04) @Jaehyun-Byun 사람이 쓰고 고치는 재료(Data_families(demo)/의 가족, Sample_input_letters/의 시험 편지)를 읽어 정해 둔 모양으로 돌려주는 파일입니다.

"""
재료 읽기

Data_families(demo)/<id>_<이름>/     profile.json, voice.json, memories.json  ->  data_shapes.Family
                                     있으면 snapshots.json(나이 스냅샷), people.json(사람)도 Family에 합친다
                                     hindsight.json(지금 돌아본 생각), raw/(원문)는 기억 DB에만 들어간다
Data_families(real)/<id>_<이름>/      진짜 가족. 모양은 같고 Git에 올라가지 않는다
Data_era/                            era_events.json, era_terms.json  ->  data_shapes.EraEvent, EraTerm
                                     era_speech.json(그 무렵 또래 말)  ->  data_shapes.EraSpeech
                                     era_songs.json(가요 순위 1위), era_culture.json(라디오, 텔레비전, 영화, 물건)  ->  data_shapes.EraCulture
Sample_input_letters/<id>_<제목>.txt   머리말(family, age, avoid), --- 줄, 본문  ->  data_shapes.LetterFile
                                     같은 이름의 사진(<id>_<제목>.jpg 등)을 두면 손글씨 사진 편지가 되고, 본문은 사진 속 글의 정답이 된다
prompting/                           Claude에게 주는 지시문 (prompting/README.md)
                                     reply_*.txt 답장 지시서  ->  prompt_template() (4단계가 {{ }} 자리를 채운다)
                                     채울 자리가 없는 지시문  ->  prompt_text() (1단계 읽기 규칙, 6단계 검증 규칙)

family_label()  화면과 터미널에 보일 가족 이름 한 줄
start_run()     시험 편지 한 통으로 새 실행 폴더를 만든다 (simulate, studio가 쓴다)
"""

import json
import re
from datetime import date
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, Template, meta
from pydantic import ValidationError

import config
import run_folder
import data_shapes

FAMILY_DIRS = (config.DEMO_FAMILIES_DIR, config.REAL_FAMILIES_DIR)
LETTER_KEYS = ("family", "age", "avoid")


def family_folders() -> dict[str, Path]:
    """가족 id와 폴더를 짝지어 돌려준다. 폴더 이름 "p01_김미정"에서 "_" 앞이 id다."""
    found: dict[str, Path] = {}
    for base in FAMILY_DIRS:
        if not base.is_dir():
            continue
        for folder in sorted(base.iterdir()):
            if not (folder / "profile.json").is_file():
                continue
            family_id = folder.name.split("_", 1)[0]
            if family_id in found:
                raise ValueError(f"가족 id {family_id}가 두 폴더에 있다: {found[family_id].name}, {folder.name}")
            found[family_id] = folder
    return found


def list_families() -> list[str]:
    """가족 id 목록."""
    return list(family_folders())


def family_folder(family_id: str) -> Path:
    """가족 id의 폴더. 없으면 있는 가족을 알려 주며 멈춘다."""
    folders = family_folders()
    if family_id not in folders:
        have = ", ".join(folders) or "없음"
        raise FileNotFoundError(f"가족 {family_id}이(가) 없다 (있는 가족: {have})")
    return folders[family_id]


def load_family(family_id: str) -> data_shapes.Family:
    """가족 폴더의 파일을 합치고 모양을 확인해 돌려준다."""
    folder = family_folder(family_id)
    profile = _read_json(folder / "profile.json")
    if profile.get("family_id", family_id) != family_id:
        raise ValueError(f"{folder.name}/profile.json의 family_id가 폴더 이름과 다르다")
    data = {
        **profile,
        "family_id": family_id,
        "voice": _read_json(folder / "voice.json"),
        "memories": _read_optional(folder / "memories.json"),
        "snapshots": _read_optional(folder / "snapshots.json"),
        "people": _read_optional(folder / "people.json"),
    }
    try:
        return data_shapes.Family.model_validate(data)
    except ValidationError as error:
        raise ValueError(data_shapes.explain(f"{folder.parent.name}/{folder.name}", error)) from None


def load_reflections(family_id: str) -> list[data_shapes.Reflection]:
    """지금 돌아본 생각 (hindsight.json). 없으면 빈 목록. 답장 지시문에는 넣지 않고 기억 DB에만 보관한다."""
    folder = family_folder(family_id)
    return _validate_list(data_shapes.Reflection, _read_optional(folder / "hindsight.json"), f"{folder.name}/hindsight.json")


def load_raw(family_id: str) -> list[tuple[data_shapes.RawItem, str]]:
    """원문 목록 (raw/index.json)과 각 원문 파일의 글. 없으면 빈 목록."""
    folder = family_folder(family_id) / "raw"
    items = _validate_list(data_shapes.RawItem, _read_optional(folder / "index.json"), "raw/index.json")
    found = []
    for item in items:
        path = folder / item.file
        if not path.is_file():
            raise FileNotFoundError(f"{folder.parent.name}/raw/{item.file}이(가) 없다 (raw/index.json의 {item.id})")
        found.append((item, path.read_text(encoding="utf-8")))
    return found


def load_era() -> tuple[list[data_shapes.EraEvent], list[data_shapes.EraTerm]]:
    """시대 사건과 시대 말 (Data_era/). 날짜 순으로 돌려준다."""
    events = _validate_list(data_shapes.EraEvent, _read_optional(config.ERA_DIR / "era_events.json"), "era_events.json")
    terms = _validate_list(data_shapes.EraTerm, _read_optional(config.ERA_DIR / "era_terms.json"), "era_terms.json")
    for name, ids in (("시대 사건", [event.id for event in events]), ("시대 말", [term.term for term in terms])):
        repeated = sorted({one for one in ids if ids.count(one) > 1})
        if repeated:
            raise ValueError(f"{name} 이름이 겹친다: {', '.join(repeated)}")
    return sorted(events, key=lambda event: event.occurred_on), sorted(terms, key=lambda term: term.since)


def load_era_speech() -> list[data_shapes.EraSpeech]:
    """그 무렵 또래가 쓰던 말 (Data_era/era_speech.json). 날짜 순으로 돌려준다. 파일이 없으면 빈 목록."""
    speech = _validate_list(data_shapes.EraSpeech, _read_optional(config.ERA_DIR / "era_speech.json"), "era_speech.json")
    texts = [item.text for item in speech]
    repeated = sorted({text for text in texts if texts.count(text) > 1})
    if repeated:
        raise ValueError(f"또래 말이 겹친다: {', '.join(repeated)}")
    return sorted(speech, key=lambda item: item.since)


def load_era_culture() -> list[data_shapes.EraCulture]:
    """그 무렵 노래와 방송 (Data_era/era_songs.json, era_culture.json). 날짜 순으로 돌려준다. 파일이 없으면 빈 목록.

    era_songs.json은 scripts/era_songs_from_wiki.py가 위키백과의 가요 순위 1위 목록으로 만들고,
    era_culture.json(라디오, 텔레비전, 영화, 물건, 장소)은 사람이 출처와 함께 적는다.
    """
    items = []
    for name in ("era_songs.json", "era_culture.json"):
        items += _validate_list(data_shapes.EraCulture, _read_optional(config.ERA_DIR / name), name)
    keys = [(item.kind, item.name, item.by, item.since) for item in items]
    repeated = sorted({f"{kind} {name} ({by}, {since})" for kind, name, by, since in keys if keys.count((kind, name, by, since)) > 1})
    if repeated:
        raise ValueError(f"노래와 방송이 겹친다: {', '.join(repeated)}")
    return sorted(items, key=lambda item: item.since)


def given_name(full_name: str) -> str:
    """성을 뗀 이름 (세 글자 이름만): 김미정 -> 미정. 두 글자나 네 글자 이상은 그대로."""
    name = full_name.strip()
    return name[1:] if len(name) == 3 else name


def addressee_pattern(full_name: str) -> re.Pattern:
    """편지 첫머리에서 받는 사람을 부르는 말: "미정이에게", "미정에게", "미정아", "Dear 미정", "To. 김미정"."""
    names = "|".join(re.escape(name) for name in dict.fromkeys((full_name.strip(), given_name(full_name))))
    return re.compile(rf"(?:dear|to\.?)\s*(?:{names})|(?:{names})\s*(?:이)?\s*(?:에게|께|아|야)(?![가-힣])", re.IGNORECASE)


def family_for_letter(text: str, lines: int = 3) -> str | None:
    """편지 첫머리(빈 줄을 뺀 앞 세 줄)에서 부른 부모의 가족 id. "미정이에게"면 김미정의 가족.

    (2026-12-10) 자녀는 받는 부모의 이름을 적어 보낸다. 부른 부모가 꼭 한 가족일 때만 돌려주고,
    아무도 부르지 않았거나 두 가족 이상이 걸리면 None (부르는 쪽이 고른 가족을 그대로 쓴다).
    """
    head = "\n".join([line for line in text.splitlines() if line.strip()][:lines])
    found = []
    for family_id in list_families():
        try:
            name = _read_json(family_folder(family_id) / "profile.json").get("parent_name", "")
        except (OSError, ValueError):
            continue
        if name and addressee_pattern(name).search(head):
            found.append(family_id)
    return found[0] if len(found) == 1 else None


DATE_PATTERN = re.compile(r"(\d{4})\s*(?:년|[.\-/])\s*(\d{1,2})\s*(?:월|[.\-/])\s*(\d{1,2})\s*(?:일)?")
YEAR_MONTH_PATTERN = re.compile(r"(\d{4})\s*(?:년|[.\-/])\s*(\d{1,2})\s*(?:월|\.)?(?!\s*\d)")
YEAR_ONLY_PATTERN = re.compile(r"(\d{4})\s*년")


def writer_age_on(day: date) -> int:
    """편지를 쓰는 자녀의 그날 한국 나이 (임시 데모 세팅: 연도 - 생년 + 1)."""
    born = date.fromisoformat(config.WRITER_BIRTH_DATE)
    return day.year - born.year + 1


def letter_date(text: str, lines: int = 3) -> date | None:
    """편지 끝(빈 줄을 뺀 마지막 세 줄)에 자녀가 적은 날:
    "2019년 3월 15일", "2019년 3월", "2019. 3.", "2019년" 모두 인식한다.
    여러 개면 마지막 것. 없거나 있을 수 없는 날이면 None.
    """
    tail = "\n".join([line for line in text.splitlines() if line.strip()][-lines:])
    found = None
    for match in DATE_PATTERN.finditer(tail):
        try:
            found = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            continue
    if found is not None:
        return found
    for match in YEAR_MONTH_PATTERN.finditer(tail):
        try:
            found = date(int(match.group(1)), int(match.group(2)), 15)
        except ValueError:
            continue
    if found is not None:
        return found
    for match in YEAR_ONLY_PATTERN.finditer(tail):
        try:
            found = date(int(match.group(1)), 6, 15)
        except ValueError:
            continue
    return found


def family_label(family_id: str) -> str:
    """"p01 김미정(엄마), 서윤". 가족을 읽지 못하면 그렇다고 붙인다."""
    try:
        family = load_family(family_id)
    except (OSError, ValueError):
        return f"{family_id} (읽기 오류)"
    return f"{family_id} {family.parent_name}({family.relation}), {family.child_name}"


def list_letters() -> list[Path]:
    """Sample_input_letters/ 안의 시험 편지 파일(.txt) 목록."""
    if not config.SAMPLE_LETTERS_DIR.is_dir():
        return []
    return sorted(config.SAMPLE_LETTERS_DIR.glob("*.txt"))


def find_letter(key: str) -> Path:
    """파일 경로나 편지 id("s01")로 시험 편지 파일을 찾는다. 사진 경로를 주면 같은 이름의 머리말 파일(.txt)을 찾는다."""
    path = Path(key)
    if path.is_file():
        if path.suffix.lower() == ".txt":
            return path
        header = path.with_suffix(".txt")
        if not header.is_file():
            raise FileNotFoundError(f"{path.name}의 머리말 파일 {header.name}이(가) 없다 (family, age를 적어 같은 이름으로 만든다)")
        return header
    matches = [path for path in list_letters() if path.stem.split("_", 1)[0] == key]
    if not matches:
        have = ", ".join(path.stem for path in list_letters()) or "없음"
        raise FileNotFoundError(f"시험 편지 {key}이(가) 없다 (있는 편지: {have})")
    return matches[0]


def load_letter(path: Path) -> data_shapes.LetterFile:
    """머리말과 본문을 읽는다. 같은 이름의 사진(s05_사진.jpg 등)이 있으면 함께 묶는다.

    (2026-12-10) --- 줄이 없으면 파일 전체가 편지 글이다 (진짜 편지처럼 넣는 시험). 그때 받을 가족은 첫머리에서 부른 부모
    ("미정이에게"), 자녀 나이는 끝에 적은 날("2026년 12월 10일 서윤이가")의 서윤 나이로 정한다. 부르지 않았으면 기본 가족,
    날짜가 없으면 서윤의 오늘 나이.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    if "---" not in lines:
        text = "\n".join(lines).strip()
        day = letter_date(text)
        lines = [
            f"family: {family_for_letter(text) or config.DEFAULT_FAMILY_ID}",
            f"age: {writer_age_on(day or date.today())}",
            "---",
            *lines,
        ]
    cut = lines.index("---")

    header: dict[str, str] = {}
    for line in lines[:cut]:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, colon, value = line.partition(":")
        key = key.strip()
        if not colon or key not in LETTER_KEYS:
            raise ValueError(f"{path.name}: 머리말 줄 {line!r}을(를) 읽지 못했다 (쓸 수 있는 칸: {', '.join(LETTER_KEYS)})")
        header[key] = value.strip()

    letter_id, _, title = path.stem.partition("_")
    photo = next((path.with_suffix(s) for s in data_shapes.FAX_SUFFIXES if path.with_suffix(s).exists()), None)
    data = {
        "letter_id": letter_id,
        "title": title,
        "family_id": header.get("family", ""),
        "child_age": header.get("age"),
        "avoid": [word.strip() for word in header.get("avoid", "").split(",") if word.strip()],
        "text": "\n".join(lines[cut + 1 :]).strip(),
        "photo": photo,
    }
    try:
        return data_shapes.LetterFile.model_validate(data)
    except ValidationError as error:
        raise ValueError(data_shapes.explain(path.name, error)) from None


def start_run(
    letter: data_shapes.LetterFile,
    *,
    child_age: int | None = None,
    settings: data_shapes.Settings | None = None,
    photo: bool = False,
    source: str = "sim",
    thread: str = "",
    known: int = 0,
) -> Path:
    """시험 편지로 새 실행 폴더를 만든다. 자녀 나이는 바꿔 볼 수 있고, photo=True면 글 대신 사진을 넣는다.
    편지의 avoid(답장에 나오면 안 되는 말)는 주문서에 옮겨 자동 점검이 쓴다.
    thread(편지 묶음 이름)를 주면 같은 묶음의 앞 편지를 이어 받는다 (지시서 v5). 비우면 한 번짜리 편지다."""
    request = data_shapes.Request(
        family_id=letter.family_id,
        child_age=child_age or letter.child_age,
        source=source,
        letter_id=letter.letter_id,
        avoid=letter.avoid,
        settings=settings or data_shapes.Settings(),
        thread=thread,
        known=known,
    )
    family = load_family(letter.family_id)
    if photo or not letter.text:
        if letter.photo is None:
            raise ValueError(f"{letter.letter_id}에는 사진이 없다")
        return run_folder.create(request, family, fax=(letter.photo.name, letter.photo.read_bytes()))
    return run_folder.create(request, family, letter_text=letter.text)


def reply_prompts() -> list[str]:
    """고를 수 있는 답장 지시서 이름: prompting/ 안의 reply_*.txt (reply_v1.txt ~ reply_v5.txt)."""
    return sorted(path.name for path in config.PROMPTING_DIR.glob("reply_*.txt"))


def prompt_template(name: str) -> Template:
    """prompting/ 안의 지시문을 Jinja2 템플릿으로 연다. 없는 파일이나, 지시서가 부르는({% include %}) 없는 부품은 바로 알린다.

    StrictUndefined: 4단계가 넘기지 않은 이름을 쓰면 빈칸으로 넘어가지 않고 바로 오류를 낸다.
    trim_blocks, lstrip_blocks: {% %}와 {# #}만 있는 줄은 줄째 사라진다. 그래서 사람이 읽을 설명({# #})은 Claude에게 가지 않는다.
    """
    path = config.PROMPTING_DIR / name
    if not path.is_file():
        have = reply_prompts() if name.startswith("reply_") else sorted(file.name for file in config.PROMPTING_DIR.glob("*.txt"))
        raise FileNotFoundError(f"지시서 prompting/{name}이(가) 없다 (있는 지시서: {', '.join(have) or '없음'})")
    env = Environment(
        loader=FileSystemLoader(config.PROMPTING_DIR),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )
    for part in meta.find_referenced_templates(env.parse(path.read_text(encoding="utf-8"))):
        if part and not (config.PROMPTING_DIR / part).is_file():
            raise FileNotFoundError(f"지시서 {name}이(가) 부르는 부품 prompting/{part}이(가) 없다 (파일 이름을 확인한다)")
    return env.get_template(name)


def prompt_text(name: str) -> str:
    """채울 자리가 없는 지시문을 Claude에게 보낼 글자로 (1단계 읽기 규칙, 6단계 검증 규칙). 실행할 때마다 읽으므로 고치면 바로 쓴다."""
    return prompt_template(name).render().strip()


def _read_json(path: Path):
    if not path.exists():
        raise FileNotFoundError(f"{path.parent.name}/{path.name}이(가) 없다")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path.parent.name}/{path.name}의 JSON 형식이 틀렸다 ({error.lineno}번째 줄): {error.msg}") from None


def _read_optional(path: Path) -> list:
    """있으면 읽고, 없으면 빈 목록 (memories.json, snapshots.json 같은 목록 파일)."""
    return _read_json(path) if path.exists() else []


def _validate_list(shape, items: list, name: str) -> list:
    try:
        return [shape.model_validate(item) for item in items]
    except ValidationError as error:
        raise ValueError(data_shapes.explain(name, error)) from None
