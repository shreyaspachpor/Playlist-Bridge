import httpx

from api.playlists import spotify_refusal


def test_spotify_reason_reaches_the_user():
    premium = "Active premium subscription required for the owner of the app."
    err = spotify_refusal(httpx.Response(403, json={"error": {"status": 403, "message": premium}}), "list your playlists")
    assert err.status_code == 403
    assert err.detail == f"Spotify refused to list your playlists: {premium}"


def test_non_json_spotify_error_still_explains_itself():
    err = spotify_refusal(httpx.Response(502, text="<html>Bad gateway</html>"), "list your playlists")
    assert err.status_code == 502
    assert err.detail == "Spotify refused to list your playlists: HTTP 502"
