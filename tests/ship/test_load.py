from evidence_graph.ship.load import LoadReport, meets_budget, percentile, run_load


def test_percentile_p95_is_the_slow_tail():
    values = [0.1] * 11 + [2.0]

    assert percentile(values, 0.95) == 2.0
    assert percentile([], 0.95) == 0.0


def test_load_gate_fails_when_p95_exceeds_budget():
    report = LoadReport(
        requests=12,
        concurrency=4,
        ok_count=12,
        error_count=0,
        latencies_s=[0.1] * 11 + [9.0],
        elapsed_s=1.0,
        statuses={200: 12},
    )

    assert not meets_budget(report, p95_s=1.0, error_rate_max=0.0)


def test_load_gate_fails_when_any_request_errors():
    report = LoadReport(
        requests=4,
        concurrency=2,
        ok_count=3,
        error_count=1,
        latencies_s=[0.1, 0.1, 0.1, 0.2],
        elapsed_s=0.5,
        statuses={200: 3, 500: 1},
    )

    assert not meets_budget(report, p95_s=8.0, error_rate_max=0.0)


def test_fixture_load_meets_the_default_budget(settings):
    report = run_load(settings, requests=2, concurrency=2)

    assert report.ok_count == 2
    assert report.error_rate == 0
    assert meets_budget(report, p95_s=8.0, error_rate_max=0.0)
    assert report.p95_s >= 0
