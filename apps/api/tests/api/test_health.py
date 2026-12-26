import re

from fastapi.testclient import TestClient

from trialsieve import __version__

HEADER = "x-correlation-id"


def test_health_reports_ok_and_version(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_every_response_carries_a_generated_correlation_id(client: TestClient) -> None:
    first = client.get("/health").headers[HEADER]
    second = client.get("/health").headers[HEADER]

    assert re.fullmatch(r"[0-9a-f]{32}", first)
    assert first != second


def test_a_well_formed_correlation_id_from_the_caller_is_kept(client: TestClient) -> None:
    response = client.get("/health", headers={HEADER: "match-7f3a.2026_12"})

    assert response.headers[HEADER] == "match-7f3a.2026_12"


def test_a_malformed_correlation_id_from_the_caller_is_replaced(client: TestClient) -> None:
    for supplied in ("short", "has spaces in it", "x" * 65, "<script>alert(1)</script>"):
        response = client.get("/health", headers={HEADER: supplied})

        assert response.headers[HEADER] != supplied
        assert re.fullmatch(r"[0-9a-f]{32}", response.headers[HEADER])
