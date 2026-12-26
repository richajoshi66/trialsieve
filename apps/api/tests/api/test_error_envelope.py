"""Every failure leaves the API in one shape, with the correlation id."""

from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient
from pydantic import BaseModel

from trialsieve.core.errors import AppError

HEADER = "x-correlation-id"


class RunExpiredError(AppError):
    status_code = 409
    code = "run_expired"


class Filters(BaseModel):
    max_distance_km: int


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """The real application, plus routes that fail in each way we care about."""

    @app.get("/boom/app-error")
    def app_error() -> None:
        raise RunExpiredError("This match run has expired.")

    @app.get("/boom/unhandled")
    def unhandled() -> None:
        raise RuntimeError("database password is hunter2")

    @app.get("/boom/mid-stream")
    def mid_stream() -> StreamingResponse:
        def body() -> Iterator[bytes]:
            yield b"first chunk"
            raise RuntimeError("failed after the response started")

        return StreamingResponse(body())

    @app.post("/filters")
    def set_filters(filters: Filters) -> Filters:
        return filters

    with TestClient(app) as test_client:
        yield test_client


def test_unknown_route_uses_the_envelope(client: TestClient) -> None:
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Not Found",
            "correlation_id": response.headers[HEADER],
        }
    }


def test_wrong_method_uses_the_envelope_and_keeps_the_allow_header(client: TestClient) -> None:
    response = client.post("/health")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert response.headers["allow"] == "GET"


def test_app_errors_report_their_own_code_status_and_message(client: TestClient) -> None:
    response = client.get("/boom/app-error")

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "run_expired",
        "message": "This match run has expired.",
        "correlation_id": response.headers[HEADER],
    }


def test_validation_errors_name_the_field_but_never_echo_the_value(client: TestClient) -> None:
    response = client.post("/filters", json={"max_distance_km": "a-secret-value"})

    error = response.json()["error"]
    assert response.status_code == 422
    assert error["code"] == "validation_error"
    assert [detail["field"] for detail in error["details"]] == ["body.max_distance_km"]
    assert "a-secret-value" not in response.text


def test_unhandled_errors_are_logged_but_never_leak_details(
    client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    response = client.get("/boom/unhandled")

    assert response.status_code == 500
    assert response.json()["error"] == {
        "code": "internal_error",
        "message": "Something went wrong on our side.",
        "correlation_id": response.headers[HEADER],
    }
    assert "hunter2" not in response.text
    assert "unhandled error" in caplog.text


def test_an_error_after_the_response_started_is_not_swallowed(client: TestClient) -> None:
    with pytest.raises(RuntimeError, match="after the response started"):
        client.get("/boom/mid-stream")
