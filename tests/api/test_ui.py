from tests.support import auth_header


def test_ui_is_served_at_the_root(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "EvidenceGraph" in response.text
    assert "/v1/comparisons" in response.text
    assert "Researcher token" in response.text
    assert "Researchers are out" in response.text


def test_ui_does_not_break_health_or_docs(client):
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200


def test_ready_reports_fixture_mode(client, settings):
    response = client.get("/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["tool_mode"] == settings.tool_mode
    assert body["version"]


def test_ui_can_run_a_comparison_with_a_pasted_token(client, settings):
    token = auth_header(settings)["Authorization"].split(" ", 1)[1]

    response = client.post(
        "/v1/comparisons",
        json={},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert len(response.json()["comparison"]["reports"]) == 4
