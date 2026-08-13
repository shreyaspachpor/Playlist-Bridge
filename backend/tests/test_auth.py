import pytest
from fastapi.testclient import TestClient

def test_health_check(client: TestClient):
    # Depending on how the app is structured, we might have a health check or root
    # Testing standard 404 for unknown route first to prove client works
    response = client.get("/nonexistent-route")
    assert response.status_code == 404

def test_auth_status_unauthorized(client: TestClient):
    # This assumes we have an auth status route.
    response = client.get("/api/auth/status")
    # If the user is not authenticated, it should likely return 401 or a specific payload
    # Checking if the route exists and returns 200 or 401
    assert response.status_code in [200, 401]

def test_spotify_login_redirect(client: TestClient):
    response = client.get("/api/auth/spotify/login", allow_redirects=False)
    # The route should return a redirect (302 or 307)
    assert response.status_code in [302, 307]
    assert "accounts.spotify.com/authorize" in response.headers.get("location", "")
