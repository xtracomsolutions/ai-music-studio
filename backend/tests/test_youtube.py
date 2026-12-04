import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services import youtube

VID = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={VID}",
        f"https://youtube.com/watch?v={VID}&t=42s&list=PL123",
        f"http://m.youtube.com/watch?v={VID}",
        f"https://music.youtube.com/watch?v={VID}",
        f"https://youtu.be/{VID}?si=abc",
        f"https://www.youtube.com/shorts/{VID}",
        f"https://www.youtube.com/embed/{VID}",
        f"https://www.youtube-nocookie.com/embed/{VID}",
        f"https://www.youtube.com/live/{VID}",
        f"youtube.com/watch?v={VID}",
        f"  https://youtu.be/{VID}  ",
    ],
)
def test_parse_valid_urls(url: str) -> None:
    assert youtube.parse_video_id(url) == VID


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not a url",
        "https://vimeo.com/123456",
        f"https://evil.example/watch?v={VID}",
        f"https://youtube.com.evil.example/watch?v={VID}",
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/watch?v=short",
        f"javascript:alert(1)//youtu.be/{VID}",
        f"ftp://youtu.be/{VID}",
    ],
)
def test_parse_invalid_urls(url: str) -> None:
    assert youtube.parse_video_id(url) is None


@pytest.mark.parametrize(
    ("value", "seconds"),
    [("PT4M13S", 253), ("PT1H2M3S", 3723), ("PT45S", 45), ("P1DT1S", 86401), ("bad", None)],
)
def test_iso_duration(value: str, seconds: int | None) -> None:
    assert youtube.parse_iso_duration(value) == seconds


@pytest.fixture
def mock_youtube(monkeypatch):
    calls: list[httpx.Request] = []
    responses: dict[str, httpx.Response] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        for prefix, response in responses.items():
            if str(request.url).startswith(prefix):
                return response
        return httpx.Response(404)

    monkeypatch.setattr(youtube, "transport", httpx.MockTransport(handler))
    return calls, responses


def oembed_ok() -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "title": "Amazing Grace (Live)",
            "author_name": "Church Choir",
            "thumbnail_url": f"https://i.ytimg.com/vi/{VID}/hqdefault.jpg",
        },
    )


def test_preview_with_oembed(auth_client: TestClient, mock_youtube) -> None:
    calls, responses = mock_youtube
    responses["https://www.youtube.com/oembed"] = oembed_ok()
    res = auth_client.post("/api/import/youtube/preview", json={"url": f"https://youtu.be/{VID}"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body == {
        "video_id": VID,
        "url": f"https://www.youtube.com/watch?v={VID}",
        "title": "Amazing Grace (Live)",
        "channel": "Church Choir",
        "thumbnail_url": f"https://i.ytimg.com/vi/{VID}/hqdefault.jpg",
        "duration_seconds": None,
        "embeddable": True,
        "source": "oembed",
    }
    assert len(calls) == 1


def test_preview_with_data_api(auth_client: TestClient, mock_youtube, monkeypatch) -> None:
    calls, responses = mock_youtube
    monkeypatch.setattr(get_settings(), "youtube_api_key", "test-key")
    responses["https://www.googleapis.com/youtube/v3/videos"] = httpx.Response(
        200,
        json={
            "items": [
                {
                    "snippet": {
                        "title": "How Great Thou Art",
                        "channelTitle": "Hymns",
                        "thumbnails": {"high": {"url": "https://i.ytimg.com/hi.jpg"}},
                    },
                    "contentDetails": {"duration": "PT4M13S"},
                    "status": {"embeddable": False},
                }
            ]
        },
    )
    body = auth_client.post(
        "/api/import/youtube/preview", json={"url": f"https://www.youtube.com/watch?v={VID}"}
    ).json()
    assert body["duration_seconds"] == 253
    assert body["embeddable"] is False
    assert body["source"] == "data_api"
    assert "key=test-key" in str(calls[0].url)


def test_preview_errors(auth_client: TestClient, mock_youtube) -> None:
    _, responses = mock_youtube
    bad = auth_client.post("/api/import/youtube/preview", json={"url": "https://vimeo.com/1"})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_youtube_url"
    missing = auth_client.post("/api/import/youtube/preview", json={"url": f"youtu.be/{VID}"})
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "video_unavailable"
    responses["https://www.youtube.com/oembed"] = httpx.Response(401)
    blocked = auth_client.post("/api/import/youtube/preview", json={"url": f"youtu.be/{VID}"})
    assert blocked.status_code == 200 and blocked.json()["embeddable"] is False


def test_youtube_unreachable(auth_client: TestClient, monkeypatch) -> None:
    def boom(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=request)

    monkeypatch.setattr(youtube, "transport", httpx.MockTransport(boom))
    res = auth_client.post("/api/import/youtube/preview", json={"url": f"youtu.be/{VID}"})
    assert res.status_code == 502 and res.json()["error"]["code"] == "youtube_unreachable"


def test_link_youtube_creates_project_without_audio(auth_client: TestClient, mock_youtube) -> None:
    _, responses = mock_youtube
    responses["https://www.youtube.com/oembed"] = oembed_ok()
    res = auth_client.post("/api/import/youtube", json={"url": f"https://youtu.be/{VID}"})
    assert res.status_code == 201, res.text
    project, source = res.json()["project"], res.json()["source"]
    assert project["title"] == "Amazing Grace (Live)" and project["artist"] == "Church Choir"
    assert source["kind"] == "youtube" and source["youtube_video_id"] == VID
    assert source["size_bytes"] == 0 and source["mime_type"] is None
    assert json.loads(json.dumps(source["external_metadata"]))["channel"] == "Church Choir"
    # No stored audio, so there is nothing to sign.
    assert auth_client.get(f"/api/sources/{source['id']}/url").status_code == 404

    titled = auth_client.post(
        "/api/import/youtube", json={"url": f"https://youtu.be/{VID}", "title": "My Arrangement"}
    )
    assert titled.json()["project"]["title"] == "My Arrangement"

    again = auth_client.post(
        "/api/import/youtube", json={"url": f"https://youtu.be/{VID}", "project_id": project["id"]}
    )
    assert again.status_code == 409
