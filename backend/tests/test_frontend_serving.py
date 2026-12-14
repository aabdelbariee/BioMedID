from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.app.security.config import SecuritySettings


def test_frontend_is_served_with_defensive_headers():
    app = create_app(SecuritySettings.for_testing(), db_path=":memory:")
    with TestClient(app) as client:
        page = client.get("/")
        script = client.get("/assets/js/main.js")

    assert page.status_code == 200
    assert 'lang="fr"' in page.text
    assert 'type="module"' in page.text
    assert script.status_code == 200
    assert "X-Content-Type-Options" in page.headers
    assert page.headers["X-Content-Type-Options"] == "nosniff"
    assert page.headers["X-Frame-Options"] == "DENY"
    assert "script-src 'self'" in page.headers["Content-Security-Policy"]
    # La préférence de thème n'est pas sensible ; les jetons restent dans le
    # module auth en mémoire et ne passent ni par sessionStorage ni par cookie.
    assert "sessionStorage" not in script.text
    assert "document.cookie" not in script.text
