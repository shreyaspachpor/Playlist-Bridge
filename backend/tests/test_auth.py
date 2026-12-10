from fastapi.testclient import TestClient

from api import auth
from models import models


def test_health_check(client: TestClient):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_auth_session_creates_session(client: TestClient):
    response = client.get("/api/auth/session")
    assert response.status_code == 200
    assert response.json()["session_id"]


def test_spotify_login_redirect(client: TestClient, monkeypatch):
    monkeypatch.setattr(auth, "is_spotify_sandbox", lambda: False)
    response = client.get("/api/auth/spotify", follow_redirects=False)
    assert response.status_code in [302, 307]
    assert "accounts.spotify.com/authorize" in response.headers.get("location", "")


def test_cannot_resolve_another_users_history(client: TestClient, db_session):
    db_session.add(models.TransferHistory(id="h1", user_id="someone-else", playlist_id="p", playlist_name="x",
                                          source="s", destination="d", total_tracks=1, matched_tracks_count=0,
                                          failed_tracks_count=1, accuracy=0, duration="1m", date="d", status="done"))
    db_session.add(models.TrackRecord(transfer_id="h1", title="Song", artist="A", status="failed"))
    db_session.commit()

    token = client.get("/api/auth/session").json()["session_id"]
    response = client.put("/api/history/h1/resolve",
                          params={"track_title": "Song", "alt_title": "Hacked", "alt_artist": "B"},
                          headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 404
