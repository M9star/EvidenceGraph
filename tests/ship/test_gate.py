from evidence_graph.ship.gate import (
    Check,
    ShipReport,
    check_auth_required,
    check_docker_artifacts,
    check_health,
    check_ready,
    check_ui,
    run_ship,
)


def test_ship_is_no_go_when_any_check_fails():
    report = ShipReport(
        checks=[
            Check("health", True, "ok"),
            Check("load", False, "p95 9.0 > 1.0"),
        ]
    )

    assert not report.ok
    assert report.decision == "no-go"
    assert "load" in report.summary()


def test_ship_is_go_when_every_check_passes():
    report = ShipReport(checks=[Check("health", True, "ok"), Check("ui", True, "ok")])

    assert report.ok
    assert report.decision == "go"
    assert report.as_dict()["decision"] == "go"


def test_readiness_checks_pass_on_a_fixture_app(client):
    assert check_health(client).ok
    assert check_ready(client).ok
    assert check_auth_required(client).ok
    assert check_ui(client).ok


def test_ship_gate_passes_without_evals(settings):
    report = run_ship(
        settings,
        include_evals=False,
        include_docker=True,
        load_requests=2,
        load_concurrency=2,
    )

    assert report.ok
    names = {check.name for check in report.checks}
    assert names == {"health", "ready", "auth", "ui", "load", "docker"}


def test_docker_artifacts_are_present():
    check = check_docker_artifacts()

    assert check.ok, check.detail
