# (2026-12-08) @Jaehyun-Byun 그해 가요 순위 1위 노래(1981~2009)를 한국어 위키백과에서 가져와 Data_era/era_songs.json으로 만드는 스크립트입니다. KBS 가요톱10(1981~1998년 1월)과 SBS 인기가요(1998~2009) 역대 1위 목록을 노래별로 묶습니다.

"""
그해 1위 노래 만들기

    python scripts/era_songs_from_wiki.py            위키백과에서 받아 Data_era/era_songs.json을 새로 쓴다
    python scripts/era_songs_from_wiki.py --offline  받아 둔 사본(out/wiki_cache/)만 쓴다 (네트워크 없이)
    python scripts/era_songs_from_wiki.py --cache 폴더  사본을 둘 폴더를 바꾼다

가져오는 문서 (한국어 위키백과, 위키 원문)
    가요톱10                       == 역대 1위 수상자 == 문단. "* 2월 10일 - [[조용필]] 촛불 (5주)" 같은 줄
    SBS 인기가요의 역대 수상자 목록   1998~2009년 문단. "* 6월 24일 (164회) - [[god]] / 거짓말" 같은 줄 (2003년부터는 뮤티즌송)

노래 한 곡은 data_shapes.EraCulture 한 칸이 된다.
    name     노래 제목              since       처음 1위를 한 방송 날 (그날부터 그 노래를 안다)
    by       가수                   importance  1위를 한 주 수로 매긴다 (아래 IMPORTANCE)
    detail   "KBS 가요톱10 1위 5주, 골든컵"   source, url  가져온 위키백과 문서

answer_moment.culture()는 답장 시점 전 1년 사이에 1위를 한 노래를 [그 무렵 노래와 방송]에 넣는다.
위키 문서의 표기를 그대로 옮기므로, 문서가 고쳐지면 다시 돌려 새로 만든다. 사람이 고친 것은 DROP에 적는다.
위키백과 글은 CC BY-SA 4.0이다. 여기서는 사실(가수, 제목, 날짜, 주 수)만 옮기고 출처를 칸마다 남긴다.
"""

import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config  # noqa: E402

API = "https://ko.wikipedia.org/w/api.php"
USER_AGENT = "inkback-era-research/1.0 (school design project)"  # 위키미디어는 누가 받는지 밝히라고 한다
GAYO = "가요톱10"
SBS = "SBS 인기가요의 역대 수상자 목록"
OUT = config.ERA_DIR / "era_songs.json"

# 1위 주 수 -> 중요도(1~5). 가요톱10은 5주 1위면 골든컵, SBS 인기가요는 3주 1위면 트리플 크라운으로 물러난다
IMPORTANCE = {GAYO: {1: 2, 2: 3, 3: 4, 4: 4}, SBS: {1: 3, 2: 4}}

# 옮기지 않는 줄: (가수, 제목에 든 말, 까닭)
DROP = (
    ("", "결산", "그해 결산 특집이라 그 주의 1위가 아니다"),
    ("싸이", "끝", "2001년 6월 24일 줄. 같은 문서의 샤크라 '끝'(2001년 4월 29일)과 겹쳐 잘못 적힌 것으로 보인다"),
)


def fetch(title: str, cache: Path, offline: bool) -> str:
    """위키 원문. 사본이 있으면 그것을 쓴다. 너무 잦은 요청(429)이면 기다렸다 다시."""
    path = cache / f"{title}.txt"
    if path.is_file():
        return path.read_text(encoding="utf-8")
    if offline:
        raise SystemExit(f"사본이 없다: {path} (--offline을 빼고 한 번 받는다)")
    query = urllib.parse.urlencode({"action": "parse", "page": title, "prop": "wikitext", "format": "json", "formatversion": 2})
    request = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": USER_AGENT})
    wait = 5
    for _ in range(6):
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                text = json.load(response)["parse"]["wikitext"]
            break
        except urllib.error.HTTPError as error:
            if error.code not in (429, 503):
                raise
            time.sleep(int(error.headers.get("Retry-After") or wait))
            wait *= 2
    else:
        raise SystemExit(f"{title}: 여러 번 기다려도 받지 못했다")
    cache.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    time.sleep(2)  # 다음 요청 전에 쉰다
    return text


def clean(text: str) -> str:
    """위키 표시를 걷어 낸 글자: [[조용필]] -> 조용필, '''굵게''' -> 굵게, 각주와 태그는 지운다."""
    text = re.sub(r"<ref[^>]*>.*?</ref>|<ref[^/]*/>", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", text)
    return text.replace("'''", "").replace("''", "").strip()


def dropped(artist: str, title: str) -> bool:
    return any((not who or who == artist) and word in title for who, word, _ in DROP)


def gayo_songs(text: str) -> list[dict]:
    """가요톱10 역대 1위: '* 2월 10일 - [[조용필]] 촛불 (5주)'. 가수는 줄의 첫 링크다."""
    body = text[text.find("== 역대 1위 수상자") : text.find("== 방송 사고")]
    rows, year = [], None
    for line in body.splitlines():
        found = re.match(r"=+\s*(\d{4})년\s*=+", line)
        if found:
            year = int(found.group(1))
            continue
        found = re.match(r"\*\s*(\d{1,2})월\s*(\d{1,2})일\s*-\s*(.+)", line)
        if not (found and year):
            continue
        raw = found.group(3)
        rest = clean(raw)
        if any(word in rest for word in ("결방", "미집계", "집계 없음", "특집", "편성", "방송")):
            continue
        link = re.search(r"\[\[(?:([^|\]]*)\|)?([^\]]+)\]\]", raw)
        artist = clean(link.group(2)) if link else ""
        if not artist:
            continue
        golden = "골든컵" in rest
        rest = re.sub(r"\s+", " ", re.sub(r"\((?:골든컵|[^)]*주[^)]*)\)", "", rest)).strip()
        title = rest[len(artist) :].strip(" -") if rest.startswith(artist) else rest
        try:
            day = date(year, int(found.group(1)), int(found.group(2)))
        except ValueError:
            continue
        rows.append({"artist": artist, "title": title, "day": day, "golden": golden})
    return rows


def sbs_songs(text: str) -> list[dict]:
    """SBS 인기가요 역대 1위 (1998~2009): '* 6월 24일 (164회) - [[god]] / 거짓말'."""
    body = text[text.find("==== 1998년") : text.find("뮤티즌송 3주 연속")]
    rows, year = [], None
    for line in body.splitlines():
        found = re.match(r"=+\s*(\d{4})년\s*=+", line)
        if found:
            year = int(found.group(1))
            continue
        found = re.match(r"\*\s*(\d{1,2})월\s*(\d{1,2})일\s*(?:\([^)]*\))?\s*-\s*(.+)", line)
        if not (found and year) or "/" not in found.group(3) or year > 2009:
            continue
        artist, _, title = clean(found.group(3)).partition("/")
        title = re.sub(r"\((?:[^)]*주[^)]*|[^)]*트리플 크라운[^)]*)\)", "", title)
        artist, title = artist.strip(), re.sub(r"\s+", " ", title).strip()
        if artist and title:
            rows.append({"artist": artist, "title": title, "day": date(year, int(found.group(1)), int(found.group(2))), "golden": False})
    return rows


def by_song(rows: list[dict], page: str) -> dict[tuple[str, str], dict]:
    """주마다 한 줄인 목록을 노래마다 한 칸으로: 처음 1위 날, 1위 주 수, 골든컵."""
    songs: dict[tuple[str, str], dict] = {}
    for row in rows:
        if dropped(row["artist"], row["title"]):
            continue
        key = (row["artist"], re.sub(r"\s+", "", row["title"]).lower())
        song = songs.setdefault(key, {**row, "weeks": 0, "page": page})
        song["weeks"] += 1
        song["golden"] |= row["golden"]
        song["day"] = min(song["day"], row["day"])
    return songs


def entry(song: dict) -> dict:
    """노래 하나를 era_songs.json의 한 칸(data_shapes.EraCulture)으로."""
    page, weeks = song["page"], song["weeks"]
    if page == GAYO:
        detail = f"KBS 가요톱10 1위 {weeks}주" + (", 골든컵" if song["golden"] else "")
        importance = 5 if song["golden"] or weeks >= 5 else IMPORTANCE[GAYO][weeks]
    else:
        chart = "SBS 인기가요 뮤티즌송" if song["day"].year >= 2003 else "SBS 인기가요"
        detail = f"{chart} 1위 {weeks}주"
        importance = 5 if weeks >= 3 else IMPORTANCE[SBS][weeks]
    return {
        "name": song["title"],
        "by": song["artist"],
        "kind": "노래",
        "since": song["day"].isoformat(),
        "since_precision": "day",
        "detail": detail,
        "importance": importance,
        "source": f"위키백과 '{page}' 역대 1위 목록",
        "url": "https://ko.wikipedia.org/wiki/" + page.replace(" ", "_"),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="그해 가요 순위 1위 노래를 Data_era/era_songs.json으로 만든다")
    parser.add_argument("--cache", type=Path, default=config.OUT_DIR / "wiki_cache", help="위키 원문 사본을 둘 폴더")
    parser.add_argument("--offline", action="store_true", help="사본만 쓰고 네트워크를 쓰지 않는다")
    args = parser.parse_args(argv)

    songs = by_song(gayo_songs(fetch(GAYO, args.cache, args.offline)), GAYO)
    for key, song in by_song(sbs_songs(fetch(SBS, args.cache, args.offline)), SBS).items():
        songs.setdefault(key, song)  # 두 목록에 다 있으면 먼저 1위를 한 가요톱10 쪽을 둔다
    items = [entry(song) for song in sorted(songs.values(), key=lambda song: (song["day"], song["artist"]))]
    text = "[\n" + ",\n".join("  " + json.dumps(item, ensure_ascii=False) for item in items) + "\n]\n"
    if "·" in text:
        text = text.replace("·", ", ")  # 가운뎃점은 쉼표로 (가수 이름에 들어간 경우)
    OUT.write_text(text, encoding="utf-8")
    years = sorted({item["since"][:4] for item in items})
    print(f"{OUT.name}: 노래 {len(items)}곡 ({years[0]}~{years[-1]}년)")


if __name__ == "__main__":
    main()
