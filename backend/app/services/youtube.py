"""YouTube URL validation and metadata lookup.

Metadata and embeds only. This module never downloads or extracts audio from YouTube.
"""

import re
from dataclasses import asdict, dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
}
_DURATION = re.compile(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")

# Tests replace this with an httpx.MockTransport.
transport: httpx.BaseTransport | None = None


def parse_video_id(url: str) -> str | None:
    url = url.strip()
    if not url:
        return None
    if "://" not in url:
        url = "https://" + url
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"}:
        return None
    host = (parsed.hostname or "").lower()
    path = [p for p in parsed.path.split("/") if p]
    candidate: str | None = None
    if host in {"youtu.be", "www.youtu.be"}:
        candidate = path[0] if path else None
    elif host in _HOSTS:
        if parsed.path == "/watch":
            values = parse_qs(parsed.query).get("v") or []
            candidate = values[0] if values else None
        elif len(path) >= 2 and path[0] in {"shorts", "embed", "live", "v"}:
            candidate = path[1]
    return candidate if candidate and _ID.match(candidate) else None


def parse_iso_duration(value: str | None) -> int | None:
    if not value:
        return None
    m = _DURATION.match(value)
    if not m:
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


@dataclass(frozen=True)
class VideoMetadata:
    video_id: str
    url: str
    title: str
    channel: str | None
    thumbnail_url: str | None
    duration_seconds: int | None
    embeddable: bool
    source: str  # "data_api" | "oembed"

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _client() -> httpx.Client:
    return httpx.Client(timeout=8.0, transport=transport, follow_redirects=True)


def _unavailable(message: str = "That video could not be found or is private.") -> AppError:
    return AppError(404, "video_unavailable", message)


def fetch_metadata(url: str) -> VideoMetadata:
    video_id = parse_video_id(url)
    if video_id is None:
        raise AppError(
            422,
            "invalid_youtube_url",
            "Enter a valid YouTube video link, e.g. https://www.youtube.com/watch?v=...",
        )
    canonical = f"https://www.youtube.com/watch?v={video_id}"
    s = get_settings()
    try:
        with _client() as client:
            if s.youtube_api_key:
                res = client.get(
                    f"{s.youtube_api_base}/videos",
                    params={
                        "part": "snippet,contentDetails,status",
                        "id": video_id,
                        "key": s.youtube_api_key,
                    },
                )
                if res.status_code != 200:
                    raise AppError(502, "youtube_error", "YouTube did not return video details.")
                items = res.json().get("items") or []
                if not items:
                    raise _unavailable()
                item = items[0]
                snippet = item.get("snippet", {})
                thumbs = snippet.get("thumbnails", {})
                thumb = thumbs.get("high") or thumbs.get("medium") or thumbs.get("default") or {}
                return VideoMetadata(
                    video_id=video_id,
                    url=canonical,
                    title=snippet.get("title") or "Untitled video",
                    channel=snippet.get("channelTitle"),
                    thumbnail_url=thumb.get("url"),
                    duration_seconds=parse_iso_duration(
                        item.get("contentDetails", {}).get("duration")
                    ),
                    embeddable=bool(item.get("status", {}).get("embeddable", True)),
                    source="data_api",
                )
            res = client.get(s.youtube_oembed_url, params={"url": canonical, "format": "json"})
            if res.status_code == 401:  # exists, but the owner disabled embedding
                return VideoMetadata(
                    video_id,
                    canonical,
                    "YouTube video",
                    None,
                    f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg",
                    None,
                    False,
                    "oembed",
                )
            if res.status_code in (400, 403, 404):
                raise _unavailable()
            if res.status_code != 200:
                raise AppError(502, "youtube_error", "YouTube did not return video details.")
            data = res.json()
            return VideoMetadata(
                video_id=video_id,
                url=canonical,
                title=data.get("title") or "YouTube video",
                channel=data.get("author_name"),
                thumbnail_url=data.get("thumbnail_url"),
                duration_seconds=None,
                embeddable=True,
                source="oembed",
            )
    except httpx.HTTPError as exc:
        raise AppError(502, "youtube_unreachable", "Could not reach YouTube. Try again.") from exc
