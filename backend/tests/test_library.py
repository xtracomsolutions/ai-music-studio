from fastapi.testclient import TestClient


def test_folders_crud_and_counts(auth_client: TestClient) -> None:
    worship = auth_client.post("/api/library/folders", json={"name": "Worship", "color": "#8B5CF6"})
    assert worship.status_code == 201
    fid = worship.json()["id"]
    p = auth_client.post("/api/projects", json={"title": "Song", "folder_id": fid}).json()
    auth_client.post("/api/projects", json={"title": "Loose", "musical_key": "E"})

    lib = auth_client.get("/api/library").json()
    assert lib["total_projects"] == 2
    assert lib["folders"][0]["name"] == "Worship" and lib["folders"][0]["project_count"] == 1
    assert lib["facets"]["keys"] == ["E"]

    in_folder = auth_client.get("/api/projects", params={"folder_id": fid}).json()
    assert [i["id"] for i in in_folder["items"]] == [p["id"]]
    unfiled = auth_client.get("/api/projects", params={"unfiled": True}).json()
    assert [i["title"] for i in unfiled["items"]] == ["Loose"]

    renamed = auth_client.patch(f"/api/library/folders/{fid}", json={"name": "Sunday Set"})
    assert renamed.json()["name"] == "Sunday Set"


def test_folder_cycle_prevented(auth_client: TestClient) -> None:
    a = auth_client.post("/api/library/folders", json={"name": "A"}).json()
    b = auth_client.post("/api/library/folders", json={"name": "B", "parent_id": a["id"]}).json()
    res = auth_client.patch(f"/api/library/folders/{a['id']}", json={"parent_id": b["id"]})
    assert res.status_code == 422


def test_delete_folder_moves_projects_to_root(auth_client: TestClient) -> None:
    parent = auth_client.post("/api/library/folders", json={"name": "Parent"}).json()
    child = auth_client.post(
        "/api/library/folders", json={"name": "Child", "parent_id": parent["id"]}
    ).json()
    p = auth_client.post("/api/projects", json={"title": "Song", "folder_id": child["id"]}).json()
    assert auth_client.delete(f"/api/library/folders/{parent['id']}").status_code == 204
    assert auth_client.get("/api/library").json()["folders"] == []
    assert auth_client.get(f"/api/projects/{p['id']}").json()["folder_id"] is None


def test_invalid_folder_colour(auth_client: TestClient) -> None:
    res = auth_client.post("/api/library/folders", json={"name": "X", "color": "red"})
    assert res.status_code == 422


def test_folder_isolation(auth_client: TestClient, other_client: TestClient) -> None:
    f = auth_client.post("/api/library/folders", json={"name": "Mine"}).json()
    assert (
        other_client.patch(f"/api/library/folders/{f['id']}", json={"name": "x"}).status_code == 404
    )
    assert other_client.delete(f"/api/library/folders/{f['id']}").status_code == 404
    assert other_client.get("/api/library").json()["folders"] == []


def test_dashboard(auth_client: TestClient) -> None:
    empty = auth_client.get("/api/dashboard").json()
    assert empty["stats"]["total_projects"] == 0
    assert empty["storage"]["used_bytes"] == 0
    assert empty["storage"]["quota_bytes"] > 0

    a = auth_client.post("/api/projects", json={"title": "A"}).json()
    auth_client.post("/api/projects", json={"title": "B"})
    auth_client.patch(f"/api/projects/{a['id']}", json={"is_favourite": True})
    dash = auth_client.get("/api/dashboard").json()
    assert dash["stats"]["total_projects"] == 2
    assert dash["stats"]["favourite_count"] == 1
    assert [p["title"] for p in dash["favourites"]] == ["A"]
    assert dash["recent_projects"][0]["title"] == "A"  # most recently updated first
    assert dash["processing_queue"] == []


def test_preferences_and_profile(auth_client: TestClient) -> None:
    prefs = auth_client.get("/api/users/me/preferences").json()
    assert prefs["chord_notation"] == "letter" and prefs["theme"] == "dark"
    instruments = auth_client.get("/api/instruments").json()
    assert {i["slug"] for i in instruments} >= {"grand-piano", "bass", "strings"}
    piano = next(i for i in instruments if i["slug"] == "grand-piano")
    res = auth_client.patch(
        "/api/users/me/preferences",
        json={
            "chord_notation": "solfege",
            "enharmonic_preference": "flats",
            "default_instrument_id": piano["id"],
        },
    )
    assert res.status_code == 200
    assert res.json()["chord_notation"] == "solfege"
    assert res.json()["default_instrument_id"] == piano["id"]
    bad = auth_client.patch("/api/users/me/preferences", json={"chord_notation": "klingon"})
    assert bad.status_code == 422
    me = auth_client.patch(
        "/api/users/me", json={"display_name": "Nick", "primary_instrument": "Keys"}
    )
    assert me.json()["profile"]["display_name"] == "Nick"
