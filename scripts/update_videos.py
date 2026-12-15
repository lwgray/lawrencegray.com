#!/usr/bin/env python3
"""Refresh the Marcus video block in index.html from YouTube's public feed.

YouTube publishes an Atom feed of the fifteen most recent videos on a channel
or in a playlist, readable without an API key. This script reads it, keeps the
Marcus videos, and rewrites the HTML between the videos:start and videos:end
markers in index.html: the newest few as cards, plus a line pointing at the
most recent full-length video when the cards did not already include one.

.github/workflows/update-videos.yml runs it once a day. To run it by hand:

    python3 scripts/update_videos.py

It rewrites index.html only when the block would change. If the feed cannot be
read, or holds no usable video, it exits non-zero and leaves the page alone.
"""
from __future__ import annotations

import html
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

CHANNEL_ID = "UCeqoNQ9SJm2CI-rz8-Pb0uw"
# To choose the videos by hand, make a YouTube playlist and put its ID here.
# The playlist then decides what appears, and KEYWORD is ignored.
PLAYLIST_ID = ""
# Without a playlist: keep channel uploads whose title or description says this.
KEYWORD = "marcus"
COLUMNS = 4  # the row is four columns wide on a desktop screen

PAGE = Path(__file__).resolve().parent.parent / "index.html"
START, END = "<!-- videos:start -->", "<!-- videos:end -->"
INDENT = " " * 10
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}
USER_AGENT = "Mozilla/5.0 (video-block-updater)"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def probe(url: str, method: str = "GET") -> tuple[int, str]:
    """Status and Location of url without following redirects; (0, "") if unreachable."""
    request = urllib.request.Request(url, method=method, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.build_opener(_NoRedirect).open(request, timeout=20) as response:
            return response.status, ""
    except urllib.error.HTTPError as error:
        return error.code, error.headers.get("Location", "")
    except (urllib.error.URLError, TimeoutError):
        return 0, ""


def fetch(url: str, attempts: int = 3) -> bytes:
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=30) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError) as error:
            if attempt == attempts:
                raise SystemExit(f"Could not read {url}: {error}")
            time.sleep(5 * attempt)
    raise AssertionError("unreachable")


def read_feed() -> list[dict]:
    """The feed's videos, newest first, limited to the Marcus ones."""
    source = f"playlist_id={PLAYLIST_ID}" if PLAYLIST_ID else f"channel_id={CHANNEL_ID}"
    root = ET.fromstring(fetch(f"https://www.youtube.com/feeds/videos.xml?{source}"))
    videos = []
    for entry in root.findall("atom:entry", NS):
        video_id = entry.findtext("yt:videoId", default="", namespaces=NS)
        published = entry.findtext("atom:published", default="", namespaces=NS)
        if not re.fullmatch(r"[\w-]{11}", video_id) or not published:
            continue
        group = entry.find("media:group", NS)
        videos.append({
            "id": video_id,
            "title": entry.findtext("atom:title", default="", namespaces=NS),
            "published": datetime.fromisoformat(published),
            "description": "" if group is None else group.findtext("media:description", default="", namespaces=NS),
        })
    if not PLAYLIST_ID:
        videos = [v for v in videos if KEYWORD in f"{v['title']} {v['description']}".lower()]
    return sorted(videos, key=lambda v: v["published"], reverse=True)


def is_short(video: dict) -> bool:
    """A Short answers at /shorts/<id>; an ordinary video redirects from there to /watch."""
    if "short" not in video:
        status, location = probe(f"https://www.youtube.com/shorts/{video['id']}")
        if status == 200:
            video["short"] = True
        elif 300 <= status < 400 and "/watch" in location:
            video["short"] = False
        else:  # probe inconclusive: go by the title
            video["short"] = "#shorts" in video["title"].lower()
    return video["short"]


def thumbnail(video_id: str) -> tuple[str, int, int]:
    """The large thumbnail when YouTube made one, otherwise the one every video has."""
    large = f"https://i.ytimg.com/vi/{video_id}/maxresdefault.jpg"
    if probe(large, method="HEAD")[0] == 200:
        return large, 1280, 720
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg", 480, 360


def display_title(title: str) -> str:
    return re.sub(r"\s*#\w+", "", title).strip()


def card(video: dict) -> list[str]:
    short = is_short(video)
    path = "shorts/" if short else "watch?v="
    src, width, height = thumbnail(video["id"])
    when = video["published"]
    return [
        f'  <a class="vid{"" if short else " wide"}" href="https://www.youtube.com/{path}{video["id"]}">',
        f'    <span class="vid-thumb"><img src="{src}" alt="" width="{width}" height="{height}"'
        ' loading="lazy" decoding="async" referrerpolicy="no-referrer"></span>',
        f'    <span class="vid-title">{html.escape(display_title(video["title"]))}</span>',
        f'    <span class="vid-date">{when:%B} {when.day}, {when.year}</span>',
        "  </a>",
    ]


def build_block(videos: list[dict]) -> tuple[str, list[dict]]:
    """One row of cards, newest first. A Short takes one column and a full-length
    video two; a video that does not fit what is left of the row is passed over."""
    cards, room = [], COLUMNS
    for video in videos:
        if room == 0:
            break
        span = 1 if is_short(video) else 2
        if span <= room:
            cards.append(video)
            room -= span
    lines = ['<div class="vid-grid">']
    for video in cards:
        lines += card(video)
    lines.append("</div>")
    if all(is_short(video) for video in cards):
        longer = next((v for v in videos if v not in cards and not is_short(v)), None)
        if longer:
            when = longer["published"]
            lines.append(
                f'<p class="vid-more">Longer: <a class="inline" href="https://www.youtube.com/watch?v={longer["id"]}">'
                f'{html.escape(display_title(longer["title"]))}</a>, {when:%B} {when.year}.</p>'
            )
    return "\n".join(INDENT + line for line in lines), cards


def main() -> int:
    page = PAGE.read_text(encoding="utf-8")
    if page.count(START) != 1 or page.count(END) != 1 or page.index(START) > page.index(END):
        print(f"{PAGE.name} needs exactly one {START} followed by one {END}.", file=sys.stderr)
        return 1
    videos = read_feed()
    if not videos:
        print("The feed returned no Marcus videos; leaving the page as it is.", file=sys.stderr)
        return 1
    head = page[: page.index(START) + len(START)]
    tail = page[page.index(END):]
    block, cards = build_block(videos)
    updated = f"{head}\n{block}\n{INDENT}{tail}"
    if updated == page:
        print("Video block is already current.")
        return 0
    PAGE.write_text(updated, encoding="utf-8")
    print("Video block updated:")
    for video in cards:
        print(f"  {video['published']:%Y-%m-%d}  {display_title(video['title'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
