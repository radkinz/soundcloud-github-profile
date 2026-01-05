# scripts/soundcloud_svg.py
from __future__ import annotations

import os
import re
import html as htmllib
import random
from dataclasses import dataclass
from typing import List, Optional

import requests
from bs4 import BeautifulSoup


@dataclass
class Track:
    title: str
    artist: str
    url: str
    artwork_url: Optional[str] = None


# ----------------------------
# Fetch + parse SoundCloud likes (BeautifulSoup)
# ----------------------------

_SC_BASE = "https://soundcloud.com"
MAX_POOL = 11
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


def _http_get(url: str, timeout: float = 20.0) -> str:
    r = requests.get(url, headers={"User-Agent": _UA}, timeout=timeout)
    r.raise_for_status()
    return r.text


def _xml_escape(s: str) -> str:
    return htmllib.escape(s, quote=True)


def _truncate(text: str, max_chars: int) -> str:
    text = text.strip()
    if len(text) <= max_chars:
        return text
    return text[: max(0, max_chars - 1)].rstrip() + "…"


def _looks_like_track_path(href: str) -> bool:
    """
    SoundCloud track permalinks are usually:
      /<artist>/<track-slug>

    We filter out common non-track routes.
    """
    if not href.startswith("/"):
        return False

    # Must have at least /a/b
    if href.count("/") < 2:
        return False

    # Exclude obvious non-track sections
    blocked_prefixes = (
        "/discover",
        "/charts",
        "/stream",
        "/search",
        "/you",
        "/upload",
        "/messages",
        "/settings",
        "/premium",
        "/pro",
        "/jobs",
        "/help",
        "/terms-of-use",
        "/privacy-policy",
        "/cookie-policy",
        "/pages",
    )
    if href.startswith(blocked_prefixes):
        return False

    # Exclude common non-track path components
    blocked_contains = (
        "/sets/",
        "/reposts",
        "/followers",
        "/following",
        "/likes",
        "/tracks",
        "/stations",
    )
    if any(b in href for b in blocked_contains):
        return False

    # Avoid query-only anchors
    if href == "/" or href.startswith("/#"):
        return False

    return True


def _normalize_sc_url(href: str) -> str:
    if href.startswith("http://") or href.startswith("https://"):
        return href
    if href.startswith("/"):
        return _SC_BASE + href
    return _SC_BASE + "/" + href


def _clean_text(s: str) -> str:
    # Normalize whitespace
    s = re.sub(r"\s+", " ", s or "").strip()
    return s


def _extract_tracks_from_soup(soup: BeautifulSoup) -> List[Track]:
    """
    Best-effort: scan anchors for track-looking URLs and infer title/artist.

    In many cases on likes pages, anchors contain the track title as text.
    If not, we skip rather than returning junk.
    """
    tracks: List[Track] = []

    for a in soup.find_all("a", href=True):
        href = a.get("href", "").strip()
        if not _looks_like_track_path(href):
            continue

        url = _normalize_sc_url(href)

        # Track title: prefer title attr, then aria-label, then visible text
        title = _clean_text(a.get("title") or a.get("aria-label") or a.get_text(" ", strip=True))

        # Infer artist from path: "/artist/track"
        parts = href.split("/")
        artist = _clean_text(parts[1]) if len(parts) > 1 else ""

        # Some anchors are nav links / usernames; require a plausible title
        # You can loosen this if you want more recall.
        if not title or len(title) < 2:
            continue
        if not artist or len(artist) < 2:
            continue

        tracks.append(Track(title=title, artist=artist, url=url, artwork_url=None))

    # de-dupe by url, preserve order
    seen = set()
    unique: List[Track] = []
    for t in tracks:
        if t.url in seen:
            continue
        seen.add(t.url)
        unique.append(t)

    return unique


def extract_likes(username: str, pool: int = 20) -> List[Track]:
    """
    Returns up to `pool` liked tracks from the user's public likes page
    using BeautifulSoup (no hydration).

    """
    pool = max(1, min(pool, MAX_POOL)) #clamp pool
    url = f"{_SC_BASE}/{username}/likes"
    html = _http_get(url)

    soup = BeautifulSoup(html, "lxml")

    # scan the main HTML
    tracks = _extract_tracks_from_soup(soup)

    return tracks[: max(1, pool)] if tracks else []


def pick_track(tracks: List[Track]) -> Track:
    if not tracks:
        raise ValueError(
            "No liked tracks found. Possible causes: likes page is private, "
            "SoundCloud changed markup, or the page is too JS-driven to scrape from HTML."
        )
    return random.choice(tracks)


# render svg for github profile
def make_svg_card(username: str, track: Track, width: int = 720, height: int = 190) -> str:
    # styling
    bg = "#0f1115"
    stroke = "#2a2f3a"
    accent = "#ff5500"  # SoundCloud orange
    text_main = "#e9eef7"
    text_dim = "#aab3c5"

    title = _truncate(track.title, 42)
    artist = _truncate(track.artist, 36)
    link = track.url
    art = track.artwork_url or ""

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="SoundCloud liked track">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="{bg}"/>
      <stop offset="100%" stop-color="#0b0d11"/>
    </linearGradient>
    <filter id="shadow" x="-20%" y="-20%" width="140%" height="140%">
      <feDropShadow dx="0" dy="10" stdDeviation="12" flood-color="#000" flood-opacity="0.35"/>
    </filter>
    <clipPath id="artClip">
      <rect x="18" y="18" width="154" height="154" rx="18" ry="18"/>
    </clipPath>

  </defs>

  <a href="{_xml_escape(link)}" target="_blank" rel="noopener noreferrer">
    <rect x="10" y="10" width="{width-20}" height="{height-20}" rx="26" ry="26" fill="url(#bgGrad)" stroke="{stroke}" stroke-width="2" filter="url(#shadow)"/>
    <rect x="10" y="{height-26}" width="{width-20}" height="10" rx="5" ry="5" fill="{accent}" opacity="0.9"/>
"""

    if art:
        svg += f"""
    <image href="{_xml_escape(art)}" x="18" y="18" width="154" height="154" preserveAspectRatio="xMidYMid slice" clip-path="url(#artClip)"/>
    <rect x="18" y="18" width="154" height="154" rx="18" ry="18" fill="none" stroke="{stroke}" stroke-width="2"/>
"""
    else:
        pad = 28
        tile = 154
        x0, y0 = 18, 18
        inner = tile - 2 * pad


        svg += f"""
            <rect x="18" y="18" width="154" height="154"
                rx="18" ry="18"
                fill="#151922" stroke="{stroke}" stroke-width="2"/>
             
              <g transform="translate({x0+pad},{y0+pad}) scale({inner/64.0})">
                <path
                    d="M1986.328 716.21c-.475-.183-.602-.373-.606-.74v-19.988c.01-.385.304-.706.68-.744.016-.001 17.345-.01 17.457-.01a6.3 6.3 0 0 1 6.298 6.298 6.3 6.3 0 0 1-8.733 5.809c-.5 5.675-5.26 10.128-11.066 10.128-1.42 0-2.805-.28-4.028-.754m-2.587-1.415l-.285-14.187.285-5.15c.01-.376.316-.686.694-.686a.7.7 0 0 1 .693.691v-.005l.31 5.15-.31 14.188c-.01.38-.316.69-.693.69a.7.7 0 0 1-.694-.693m-2.107-1.178l-.244-13.003c0-.01.244-5.228.244-5.228a.66.66 0 0 1 .65-.644.66.66 0 0 1 .65.647v-.003.003l.274 5.22-.274 13.01a.66.66 0 0 1-.65.646c-.352 0-.643-.3-.65-.647m-6.3-1.363l-.322-11.64.323-5.345c.01-.286.235-.512.518-.512s.51.227.52.514h0v.003l.363 5.34-.363 11.64c-.01.3-.237.516-.52.516a.52.52 0 0 1-.519-.516m2.083-.298l-.296-11.344.297-5.293c.01-.31.254-.558.563-.558s.553.247.562.56v-.003l.333 5.294-.333 11.344c-.01.314-.255.56-.562.56s-.557-.247-.564-.56m-4.15-.08l-.35-11.262.35-5.377a.48.48 0 0 1 .475-.469.48.48 0 0 1 .475.471l.393 5.375-.393 11.263c-.01.264-.22.47-.475.47a.48.48 0 0 1-.475-.472m6.25-.334l-.27-10.93.27-5.26c.01-.335.274-.6.607-.6s.598.264.605.603v-.004l.304 5.26-.304 10.93a.61.61 0 0 1-.605.604c-.333 0-.6-.266-.607-.604m-8.3-.53c0-.001-.374-10.394-.374-10.394l.374-5.433c.01-.238.2-.426.432-.426a.44.44 0 0 1 .432.427l.423 5.432-.423 10.394a.44.44 0 0 1-.432.427c-.232 0-.42-.188-.432-.427m-2.034-1.934l-.4-8.46.4-5.466c.01-.214.18-.382.387-.382s.376.168.388.383h0l.453 5.467-.453 8.46c-.013.214-.183.384-.388.384s-.377-.17-.387-.384m-4.018-2.853l-.452-5.605.452-5.422c.013-.168.142-.294.3-.294s.286.126.3.294l.512 5.422-.512 5.607c-.015.167-.143.294-.3.294s-.288-.128-.3-.296m-1.984-.148c0-.001-.478-5.456-.478-5.456l.478-5.256c.015-.147.122-.252.257-.252s.24.105.256.25l.543 5.257-.542 5.456c-.016.145-.124.25-.257.25s-.243-.107-.257-.25m3.985-.258l-.425-5.2.425-5.467a.35.35 0 0 1 .344-.34c.182 0 .33.146.344.34l.484 5.468-.484 5.202c-.015.19-.16.336-.344.336s-.332-.145-.344-.34m-5.953-.6c0-.001-.504-4.597-.504-4.597l.504-4.497c.015-.12.105-.207.214-.207s.195.084.212.206l.572 4.498-.572 4.597c-.02.122-.106.207-.213.207s-.2-.087-.214-.207m-1.885-1.754l-.374-2.843.374-2.795c.015-.118.1-.2.206-.2s.188.082.204.2l.444 2.796-.444 2.844c-.015.117-.1.2-.204.2s-.192-.082-.206-.2"
                    fill="#ff5500"
                    transform="matrix(1.25 0 0 -1.25 -2448.6946 912.30772)"/>
                </g>


                
            <rect x="18" y="18" width="154" height="154"
                rx="18" ry="18"
                fill="#000" opacity="0.10"/>
        """
        
    left = 190
    svg += f"""
        <text x="{left}" y="70" fill="{text_main}"
            font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial"
            font-size="24" font-weight="700">
        {_xml_escape(title)}
        </text>

        <text x="{left}" y="104" fill="{text_dim}"
            font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial"
            font-size="18" font-weight="600">
        {_xml_escape(artist)}
        </text>

        <text x="{left}" y="138" fill="{text_dim}" opacity="0.9"
            font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial"
            font-size="14">
        Liked on SoundCloud • @{_xml_escape(username)}
        </text>

        <text x="{width-30}" y="45" text-anchor="end" fill="{accent}"
            font-family="ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial"
            font-size="14" font-weight="700">
        SOUND<tspan fill="{text_main}">CLOUD</tspan>
        </text>
    </a>
    </svg>
    """


    return svg


def generate_svg(user: str, pool: int = 20) -> str:
    tracks = extract_likes(user, pool=pool)
    track = pick_track(tracks)
    return make_svg_card(user, track)


def main() -> None:
    """
    Compatible with your existing workflow env vars:
      SOUNDCLOUD_USERNAME (required)
      SOUNDCLOUD_POOL (optional, default max value at 11)
      SVG_PATH (optional, default assets/soundcloud-like.svg)
    """
    user = os.environ.get("SOUNDCLOUD_USERNAME", "").strip()
    if not user:
        raise SystemExit("Missing env var: SOUNDCLOUD_USERNAME")

    pool_str = os.environ.get("SOUNDCLOUD_POOL", MAX_POOL).strip()
    out_path = os.environ.get("SVG_PATH", "assets/soundcloud-like.svg").strip()

    try:
        pool = int(pool_str)
    except ValueError:
        pool = MAX_POOL

    svg = generate_svg(user=user, pool=pool)

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(svg)

    print(f"Wrote SVG to {out_path}")


if __name__ == "__main__":
    main()
