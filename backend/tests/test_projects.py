from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import (
    ChordProgression,
    Instrument,
    MusicalNote,
    MusicalTrack,
    Project,
    SongSection,
)
from app.models.enums import SectionType, TrackRole


def create(client: TestClient, **fields) -> dict:
    payload = {"title": "Amazing Grace", **fields}
    res = client.post("/api/projects", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def test_create_get_and_list(auth_client: TestClient) -> None:
    p = create(
        auth_client, artist="Traditional", musical_key="G", tempo_bpm=72, time_signature="3/4"
    )
    assert p["status"] == "draft"
    assert p["source_count"] == 0 and p["track_count"] == 0
    got = auth_client.get(f"/api/projects/{p['id']}").json()
    assert got["title"] == "Amazing Grace" and got["musical_key"] == "G"
    page = auth_client.get("/api/projects").json()
    assert page["total"] == 1 and page["items"][0]["id"] == p["id"]


def test_validation_and_sanitisation(auth_client: TestClient) -> None:
    res = auth_client.post("/api/projects", json={"title": "   "})
    assert res.status_code == 422
    res = auth_client.post("/api/projects", json={"title": "X", "musical_key": "H"})
    assert res.status_code == 422
    res = auth_client.post("/api/projects", json={"title": "X", "time_signature": "4/5"})
    assert res.status_code == 422
    res = auth_client.post("/api/projects", json={"title": "X", "tempo_bpm": 0})
    assert res.status_code == 422
    p = create(auth_client, title="  Song\x00 One\x07  ")
    assert p["title"] == "Song One"


def test_rename_favourite_and_clear_field(auth_client: TestClient) -> None:
    p = create(auth_client, artist="Someone")
    res = auth_client.patch(
        f"/api/projects/{p['id']}", json={"title": "Renamed", "is_favourite": True, "artist": None}
    )
    assert res.status_code == 200
    body = res.json()
    assert body["title"] == "Renamed" and body["is_favourite"] is True and body["artist"] is None
    assert auth_client.patch(f"/api/projects/{p['id']}", json={"title": None}).status_code == 422


def test_search_filter_sort_paginate(auth_client: TestClient) -> None:
    create(auth_client, title="Blessed Assurance", musical_key="D", primary_instrument="Piano")
    create(auth_client, title="How Great Thou Art", musical_key="Bb", artist="Hine")
    fav = create(auth_client, title="Be Thou My Vision", musical_key="D")
    auth_client.patch(f"/api/projects/{fav['id']}", json={"is_favourite": True})

    def titles(**params) -> list[str]:
        return [p["title"] for p in auth_client.get("/api/projects", params=params).json()["items"]]

    assert titles(q="thou", sort="title") == ["Be Thou My Vision", "How Great Thou Art"]
    assert titles(q="hine") == ["How Great Thou Art"]
    assert sorted(titles(key="D")) == ["Be Thou My Vision", "Blessed Assurance"]
    assert titles(favourite=True) == ["Be Thou My Vision"]
    assert titles(instrument="piano") == ["Blessed Assurance"]
    page = auth_client.get("/api/projects", params={"page_size": 2, "page": 2, "sort": "title"})
    assert page.json()["total"] == 3 and len(page.json()["items"]) == 1


def test_soft_delete(auth_client: TestClient) -> None:
    p = create(auth_client)
    assert auth_client.delete(f"/api/projects/{p['id']}").status_code == 204
    assert auth_client.get(f"/api/projects/{p['id']}").status_code == 404
    assert auth_client.get("/api/projects").json()["total"] == 0
    with SessionLocal() as db:
        row = db.get(Project, p["id"])
        assert row is not None and row.deleted_at is not None  # still in DB


def test_open_updates_last_opened_but_not_updated_at(auth_client: TestClient) -> None:
    p = create(auth_client)
    opened = auth_client.post(f"/api/projects/{p['id']}/open").json()
    assert opened["last_opened_at"] is not None
    assert opened["updated_at"] == p["updated_at"]


def _seed_arrangement(project_id: str) -> None:
    with SessionLocal() as db:
        piano = db.scalar(select(Instrument).where(Instrument.slug == "grand-piano"))
        section = SongSection(
            project_id=project_id,
            section_type=SectionType.VERSE,
            name="Verse 1",
            start_beat=0,
            end_beat=16,
        )
        db.add(section)
        db.flush()
        track = MusicalTrack(
            project_id=project_id,
            name="Melody",
            role=TrackRole.MELODY,
            instrument_id=piano.id if piano else None,
        )
        db.add(track)
        db.flush()
        db.add_all(
            MusicalNote(track_id=track.id, pitch=60 + i, start_beat=i, duration_beats=1)
            for i in range(4)
        )
        db.add(
            ChordProgression(
                project_id=project_id,
                section_id=section.id,
                start_beat=0,
                duration_beats=4,
                symbol="G",
                root="G",
                quality="maj",
            )
        )
        db.commit()


def test_duplicate_copies_arrangement(auth_client: TestClient) -> None:
    p = create(auth_client, musical_key="G")
    _seed_arrangement(p["id"])
    res = auth_client.post(f"/api/projects/{p['id']}/duplicate", json={})
    assert res.status_code == 201
    copy = res.json()
    assert copy["id"] != p["id"]
    assert copy["title"] == "Amazing Grace (copy)"
    assert copy["duplicated_from_id"] == p["id"]
    assert copy["track_count"] == 1 and copy["musical_key"] == "G"
    with SessionLocal() as db:
        notes = db.scalars(
            select(MusicalNote).join(MusicalTrack).where(MusicalTrack.project_id == copy["id"])
        ).all()
        assert sorted(n.pitch for n in notes) == [60, 61, 62, 63]
        chord = db.scalar(select(ChordProgression).where(ChordProgression.project_id == copy["id"]))
        section = db.scalar(select(SongSection).where(SongSection.project_id == copy["id"]))
        assert chord is not None and section is not None
        assert chord.section_id == section.id  # remapped to the copy's own section
    named = auth_client.post(f"/api/projects/{p['id']}/duplicate", json={"title": "Key of A"})
    assert named.json()["title"] == "Key of A"


def test_export_bundle(auth_client: TestClient) -> None:
    p = create(auth_client)
    _seed_arrangement(p["id"])
    res = auth_client.get(f"/api/projects/{p['id']}/bundle")
    assert res.status_code == 200
    assert "attachment" in res.headers["content-disposition"]
    body = res.json()
    assert body["format"] == "ai-music-studio.project/v1"
    assert body["project"]["id"] == p["id"]
    assert len(body["data"]["tracks"][0]["notes"]) == 4
    assert body["data"]["chords"][0]["symbol"] == "G"


def test_user_data_isolation(auth_client: TestClient, other_client: TestClient) -> None:
    mine = create(auth_client, title="Private Song")
    pid = mine["id"]
    # The other user cannot see, edit, duplicate, export or delete it: always 404.
    assert other_client.get(f"/api/projects/{pid}").status_code == 404
    assert other_client.patch(f"/api/projects/{pid}", json={"title": "Hacked"}).status_code == 404
    assert other_client.post(f"/api/projects/{pid}/duplicate", json={}).status_code == 404
    assert other_client.get(f"/api/projects/{pid}/bundle").status_code == 404
    assert other_client.delete(f"/api/projects/{pid}").status_code == 404
    assert other_client.get("/api/projects").json()["total"] == 0
    assert auth_client.get(f"/api/projects/{pid}").json()["title"] == "Private Song"
    # And cannot file a project into someone else's folder.
    folder = auth_client.post("/api/library/folders", json={"name": "Mine"}).json()
    theirs = other_client.post("/api/projects", json={"title": "T"}).json()
    res = other_client.patch(f"/api/projects/{theirs['id']}", json={"folder_id": folder["id"]})
    assert res.status_code == 404


def test_not_found_for_bad_ids(auth_client: TestClient) -> None:
    assert auth_client.get("/api/projects/00000000-0000-0000-0000-000000000000").status_code == 404
    assert auth_client.get("/api/projects/not-a-uuid").status_code == 422
