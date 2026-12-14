# (2026-11-29) @Jaehyun-Byun 8단계 손글씨 렌더: 답장을 그 시절 편지지에 쓴 손글씨 그림과 팩스 파일로 만든다. 2026-12-08에 7단계에서 8단계로 옮기고(앞에 사진 부록이 들어왔다), 대역 대신 시대별 편지지 렌더(letter_paper.py)를 붙였습니다. 2026-12-09에 동봉한 사진을 편지 뒤에 따로 붙이지 않고 편지지 위 글 사이에 테이프로 붙이도록 바꿨습니다.

"""
8. 손글씨 렌더

하는 일: 답장을 그 시절 편지지에 쓴 손글씨 그림과 팩스 파일로 만든다
도구:    Pillow + 손글씨 글꼴 (letter_paper.py: 1980년대, 1990년대, 2000년대 편지지와 펜과 글씨체)
받는 것: 실행 폴더의 family.json (부모 이름), persona.json (그해, 그 나이, 답장 시점),
         reply.json (본문, P.S., 사진 장면 photo_scene, 사진 밑 글 photo_caption),
         photo.json (동봉한 사진. 7단계가 그렸으면 photo.jpg도 읽는다)
서명:    "1996년, 스물둘의 미정이가"처럼 그해, 그 나이, 부모 이름으로 쓴다. 지시서 v4부터 부모는 편지를 쓴 사람이
         자기 자녀인 줄 모르므로 "엄마가"로 서명하지 않는다 (2026-12-05에 바꿨다. 그 전에는 "스물둘의 엄마가")
사진:    photo.jpg가 있으면 편지지 위 글 사이에 테이프로 붙인다. 사진 장면과 가장 닮은 문단의 첫 줄 옆, 글 칸 오른쪽에
         붙고, 그 옆 줄은 사진 왼쪽까지만 쓴다. 사진 밑에는 photo_caption을 작은 글씨로 적고 사진을 가리키는 화살표를 긋는다 (letter_paper.py의 "동봉한 사진").
         2026-12-09 전에는 편지 뒤에 사진을 따로 한 장으로 크게 붙였다
만드는 것: 실행 폴더의 reply.jpg (편지지 여러 장을 위아래로 이은 그림)
          그리고 reply.md (편지 모양 글), fax_out.tiff (팩스로 보낼 흑백 페이지. 사진은 같은 자리에 점으로 찍힌다)

편지지는 답장을 쓰는 해(persona.year)로 고른다: 1990년 전은 1980년대 편지지, 1990년대는 줄 노트, 2000년부터는 2000년대 편지지.
날짜는 답장 시점(as_of)이 있을 때만 쓴다 (1980년대와 2000년대는 서명 위, 1990년대 노트는 맨 위 Date. 칸).
같은 실행 폴더는 늘 같은 그림이 나온다 (글자 흔들림을 실행 이름으로 정한다).
2026-12-10부터: Gemini가 그린 그 시대 빈 편지지(letter_papers/) 위에 쓰고(config.PAPER), Gemini 키가 있으면
다 쓴 장을 Gemini로 볼펜 손글씨처럼 다듬은 뒤 글자가 그대로인지 다시 읽어 확인한다(paper_restyle.py, 결과 restyle.json).
팩스는 다 그린 편지지에서 글씨만 남긴다.

compose()는 편지의 순서(본문, 서명, P.S.)를 정한다. reply.md, simulate, studio가 같이 쓰고, 그림도 이 순서를 따른다.
"""

import json
from pathlib import Path

from PIL import Image

import config
import data_shapes
import fax_tiff
import letter_paper
import paper_restyle
import reply_jpg
import run_folder

STEP = 8
NAME = "손글씨 렌더"
DOES = "답장을 그 시절 편지지에 쓴 손글씨 그림과 팩스 파일로 만든다"
TOOL = "Pillow + 손글씨 글꼴"
INPUTS = ("family.json", "persona.json", "reply.json", "photo.json")
OUTPUT = reply_jpg.FILENAME  # reply.jpg
PAPER_FILE = "paper.json"  # 이번에 쓴 편지지 (2026-12-10). 9단계가 묶음에 남긴다
PHASE = 5  # 개발 몇 단계에서 만드는지

# 아직 없는 단계를 대신할 결과 예시 (studio의 "예시로 채우기")
EXAMPLE = None  # 이미지 결과라 예시 텍스트가 없다



PDF_FILE = "reply.pdf"  # 답장 PDF (2026-12-11)

def run(run_dir: Path) -> Path:
    """INPUTS를 읽어 OUTPUT을 만들고 그 경로를 돌려준다."""
    family = run_folder.read(run_dir, "family.json")
    persona = run_folder.read(run_dir, "persona.json")
    reply = run_folder.read(run_dir, "reply.json")
    photo = run_folder.read(run_dir, "photo.json")
    run_folder.write(run_dir, "reply.md", compose(run_dir) + "\n")

    seed = letter_paper.seed_of(run_dir.name)
    who = "man" if family.relation == "아빠" else "woman"
    # 엄마는 꽃 그림 편지지, 아빠는 무늬 없는 편지지. 한 사람은 늘 같은 글씨체 (2026-12-10)
    paper = letter_paper.with_hand(letter_paper.paper_for(persona.year, who), family.family_id)
    last, keep = last_paper(run_dir, persona.as_of)
    if config.PAPER == "blank":
        paper = letter_paper.on_blank(paper)  # 종이 결도 접힌 자국도 없는 완전 백지 (2026-12-10)
    elif config.PAPER == "plain":
        paper = letter_paper.on_plain(paper)  # 편지지 없이 흰 종이에 (2026-12-10)
    elif config.PAPER == "sheet":
        paper = letter_paper.on_sheet(paper, seed, last=last, keep=keep)  # Gemini가 그린 그 시대 빈 편지지 (2026-12-10)
    # keep: 텀이 짧아 이어 쓰기로 했는가. kept: 실제로 같은 편지지인가 (바꾸기로 했어도 고를 편지지가 한 장뿐이면 같다)
    used = {"paper": paper.name, "label": paper.label, "who": who, "last": last, "keep": keep, "kept": bool(last) and paper.name == last}
    (run_dir / PAPER_FILE).write_text(json.dumps(used, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    picture = enclosed_photo(run_dir, photo)
    snapshot = None
    if picture is not None:
        snapshot = letter_paper.Snapshot(picture, caption=photo.caption.strip(), scene=reply.photo_scene.strip())
    letter = letter_paper.Letter(
        body=reply.body.strip(),
        sign=signature(family, persona),
        ps=f"P.S. {reply.ps.strip()}" if reply.ps.strip() else "",
        # 날짜는 끝 서명 줄("1997년 12월 미정이가")에 들어가므로, 맨 위 Date. 칸이 있는 편지지(1990년대 노트)에만 따로 쓴다
        date=letter_paper.date_text(persona.as_of, paper) if persona.as_of and paper.date_at == "header" else "",
        photo=snapshot,
    )
    path = run_dir / OUTPUT
    pages, texts, spot = letter_paper.draw(letter, paper, seed)
    settings = run_folder.read(run_dir, "request.json").settings if (run_dir / "request.json").exists() else data_shapes.Settings()
    if paper_restyle.wanted(settings):
        pages, report = paper_restyle.restyle_pages(pages, texts, year=persona.year, age=persona.parent_age, who=who)
        (run_dir / "restyle.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    picture_out = letter_paper.stack(pages)
    if config.REPLY_COLOR != "color":  # 팩스가 흑백으로만 뽑으므로 답장 그림도 흑백으로 (2026-12-10)
        picture_out = picture_out.convert("L")
    picture_out.save(path, format="JPEG", quality=90)
    save_pdf(pages, run_dir / PDF_FILE)  # 답장을 PDF로도 남긴다 (2026-12-11). 쪽마다 한 쪽씩
    if paper.sheet:  # 팩스도 다 그린(다듬은) 편지지에서 글씨만 남긴다
        fax = [letter_paper.fax_of(page, spot if spot is not None and spot.page == number else None, paper) for number, page in enumerate(pages)]
    else:
        fax = letter_paper.fax_pages(letter, paper, seed)
    fax_tiff.save_pages(run_dir, fax)
    return path


def save_pdf(pages: list[Image.Image], path: Path) -> Path:
    """답장 쪽들을 PDF 한 파일로 쓴다 (2026-12-11). 흑백 설정이면 흑백으로, 쪽마다 한 쪽씩 들어간다."""
    gray = config.REPLY_COLOR != "color"
    images = [page.convert("L") if gray else page.convert("RGB") for page in pages]
    images[0].save(path, format="PDF", save_all=True, append_images=images[1:], resolution=150.0)
    return path


def last_paper(run_dir: Path, as_of) -> tuple[str, bool]:
    """같은 묶음의 지난 답장이 쓴 편지지 이름과, 이번에도 그것을 이어 쓸지 (2026-12-10).

    사람은 편지지 한 묶음을 사서 한동안 그것만 쓴다. 지난 답장과 이번 답장 사이(부모 쪽 날짜)가
    config.PAPER_KEEP_DAYS일 안이면 이어 쓰고, 그보다 길면 다른 편지지로 바꾼다. 지난 편지가 없으면 ("", False).
    """
    path = run_dir / "history.json"
    if not path.is_file():
        return "", False
    history = data_shapes.History.model_validate_json(path.read_text(encoding="utf-8"))
    past = [exchange for exchange in history.exchanges if exchange.paper and exchange.run_id != run_dir.name]
    if not past:
        return "", False
    return past[-1].paper, letter_paper.keeps_paper(past[-1].as_of, as_of, config.PAPER_KEEP_DAYS)


def enclosed_photo(run_dir: Path, photo: data_shapes.Photo) -> Image.Image | None:
    """7단계가 그린 사진. 사진을 붙이지 않는 답장이거나 파일이 없으면 None ("예시로 채우기"의 photo.json은 파일이 없다)."""
    if not (photo.wanted and photo.file and (run_dir / photo.file).is_file()):
        return None
    with Image.open(run_dir / photo.file) as image:
        return image.convert("RGB")


def compose(run_dir: Path) -> str:
    """답장을 편지 모양 글로 놓는다: 본문("서윤에게"로 시작), 끝 줄("1997년 12월 미정이가"), P.S."""
    family = run_folder.read(run_dir, "family.json")
    persona = run_folder.read(run_dir, "persona.json")
    reply = run_folder.read(run_dir, "reply.json")
    text = f"{reply.body.strip()}\n\n{signature(family, persona)}"
    # 지시서 v4부터 P.S.를 쓰지 않는다 (2026-12-05). ps가 비어 있으면 서명으로 끝난다
    return f"{text}\n\nP.S. {reply.ps.strip()}" if reply.ps.strip() else text


def signature(family: data_shapes.Family, persona: data_shapes.Persona) -> str:
    """끝 줄: 그해 그달과 성을 뗀 이름. "1997년 12월 미정이가" (2026-12-10에 "1990년, 스물다섯의 선영이가"에서 바꿈).
    답장 시점의 날(as_of)이 없는 가족은 그해만 쓴다: "1990년 선영이가"."""
    when = f"{persona.year}년 {persona.as_of.month}월" if persona.as_of else f"{persona.year}년"
    return f"{when} {_signed_name(family.parent_name)}"


def _signed_name(full_name: str) -> str:
    """친구 편지의 서명처럼 성을 떼고 부른다: 김미정 -> 미정이가, 이수지 -> 수지가.

    세 글자 이름만 성(첫 글자)을 뗀다. 두 글자나 네 글자 이상은 성이 어디까지인지 몰라 그대로 쓴다.
    받침이 있으면 "이가"(미정이가), 없으면 "가"(수지가). 한글이 아닌 이름은 "가"만 붙인다.
    """
    name = full_name.strip()
    given = name[1:] if len(name) == 3 else name
    last = given[-1]
    has_final = "가" <= last <= "힣" and (ord(last) - ord("가")) % 28 > 0
    return given + ("이가" if has_final else "가")
