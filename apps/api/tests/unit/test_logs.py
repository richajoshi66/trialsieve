import json
import logging
import sys

from trialsieve.core.correlation import _current
from trialsieve.core.logs import HANDLER_NAME, JsonFormatter, configure_logging


def _record(message: str, **extra: object) -> logging.LogRecord:
    record = logging.LogRecord("trialsieve.test", logging.INFO, __file__, 1, message, (), None)
    record.__dict__.update(extra)
    return record


def test_a_record_becomes_one_json_line() -> None:
    line = JsonFormatter().format(_record("match finished"))

    payload = json.loads(line)
    assert "\n" not in line
    assert payload["level"] == "INFO"
    assert payload["logger"] == "trialsieve.test"
    assert payload["message"] == "match finished"
    assert payload["correlation_id"] is None
    assert payload["ts"].endswith("+00:00")


def test_extra_fields_are_included() -> None:
    payload = json.loads(JsonFormatter().format(_record("stored", run_id="r-1", trials=30)))

    assert payload["run_id"] == "r-1"
    assert payload["trials"] == 30


def test_the_correlation_id_of_the_current_request_is_included() -> None:
    token = _current.set("req-12345678")
    try:
        payload = json.loads(JsonFormatter().format(_record("inside a request")))
    finally:
        _current.reset(token)

    assert payload["correlation_id"] == "req-12345678"


def test_exceptions_are_rendered_with_their_traceback() -> None:
    try:
        raise ValueError("bad total")
    except ValueError:
        record = _record("validation failed")
        record.exc_info = sys.exc_info()

    payload = json.loads(JsonFormatter().format(record))

    assert "ValueError: bad total" in payload["exception"]


def test_configuring_twice_leaves_one_handler_and_keeps_other_handlers() -> None:
    root = logging.getLogger()
    other = logging.NullHandler()
    root.addHandler(other)

    configure_logging("WARNING")
    configure_logging("DEBUG")

    ours = [handler for handler in root.handlers if handler.get_name() == HANDLER_NAME]
    assert len(ours) == 1
    assert other in root.handlers
    assert root.level == logging.DEBUG
