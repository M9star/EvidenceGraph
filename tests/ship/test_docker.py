from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_dockerfile_runs_as_non_root_and_has_a_healthcheck():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")

    assert "HEALTHCHECK" in text
    assert "USER app" in text
    assert "COPY .env" not in text
    assert "EXPOSE 8000" in text


def test_compose_does_not_bake_a_real_secret():
    text = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")

    assert "EVIDENCEGRAPH_JWT_SECRET: ${EVIDENCEGRAPH_JWT_SECRET:-changeme}" in text
    assert "tvly-" not in text
    assert "lsv2_" not in text
