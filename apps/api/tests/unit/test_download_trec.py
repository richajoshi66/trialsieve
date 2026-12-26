import hashlib
import io
import json
import urllib.error
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import download_trec
import pytest
from download_trec import DownloadRefusedError, Source, check_space, download, fetch


class FakeResponse(io.BytesIO):
    def __init__(self, body: bytes, status: int) -> None:
        super().__init__(body)
        self.status = status


class FakeServer:
    """Serves fixed bodies; honours range requests unless told not to."""

    def __init__(self, files: dict[str, bytes], *, ranges: bool = True) -> None:
        self.files, self.ranges = files, ranges
        self.requests: list[tuple[str, int]] = []

    @contextmanager
    def open(self, url: str, offset: int) -> Iterator[FakeResponse]:
        self.requests.append((url, offset))
        body = self.files[url]
        if offset and self.ranges:
            yield FakeResponse(body[offset:], 206)
        else:
            yield FakeResponse(body, 200)


def _source(name: str, body: bytes, *, corpus: bool = False) -> Source:
    return Source(
        name,
        f"https://example.test/{name}",
        len(body),
        md5=hashlib.md5(body, usedforsecurity=False).hexdigest(),
        corpus=corpus,
    )


def _plenty(_: Path) -> int:
    return 100 << 30


def test_a_file_is_downloaded_verified_and_moved_into_place(tmp_path: Path) -> None:
    body = b"1 0 NCT99000001 2\n"
    source = _source("qrels.txt", body)
    server = FakeServer({source.url: body})

    sha256 = fetch(source, tmp_path, server.open)

    assert (tmp_path / "qrels.txt").read_bytes() == body
    assert not (tmp_path / "qrels.txt.part").exists()
    assert sha256 == hashlib.sha256(body).hexdigest()


def test_an_interrupted_download_resumes_from_where_it_stopped(tmp_path: Path) -> None:
    body = bytes(range(256)) * 10
    source = _source("part1.zip", body)
    (tmp_path / "part1.zip.part").write_bytes(body[:1000])
    server = FakeServer({source.url: body})

    fetch(source, tmp_path, server.open)

    assert server.requests == [(source.url, 1000)]
    assert (tmp_path / "part1.zip").read_bytes() == body


def test_a_server_that_ignores_the_range_restarts_the_file(tmp_path: Path) -> None:
    body = b"abcdefghij" * 50
    source = _source("part2.zip", body)
    (tmp_path / "part2.zip.part").write_bytes(body[:100])
    server = FakeServer({source.url: body}, ranges=False)

    fetch(source, tmp_path, server.open)

    assert (tmp_path / "part2.zip").read_bytes() == body


class StallingResponse(io.BytesIO):
    """Sends ``body`` and then times out, as a stalled connection does."""

    def __init__(self, body: bytes, status: int) -> None:
        super().__init__(body)
        self.status = status

    def read(self, size: int | None = -1, /) -> bytes:
        chunk = super().read(size)
        if not chunk:
            raise TimeoutError("The read operation timed out")
        return chunk


class FlakyServer(FakeServer):
    """Stalls after ``stall_after`` bytes on each of its first ``failures`` requests."""

    def __init__(self, files: dict[str, bytes], *, failures: int, stall_after: int) -> None:
        super().__init__(files)
        self.failures, self.stall_after = failures, stall_after

    @contextmanager
    def open(self, url: str, offset: int) -> Iterator[FakeResponse]:
        self.requests.append((url, offset))
        body = self.files[url][offset:]
        status = 206 if offset else 200
        if len(self.requests) <= self.failures:
            yield StallingResponse(body[: self.stall_after], status)  # type: ignore[misc]
        else:
            yield FakeResponse(body, status)


def test_a_stalled_download_resumes_from_the_bytes_already_written(tmp_path: Path) -> None:
    body = bytes(range(256)) * 10
    source = _source("part2.zip", body)
    server = FlakyServer({source.url: body}, failures=2, stall_after=1000)
    pauses: list[float] = []

    fetch(source, tmp_path, server.open, sleep=pauses.append)

    assert server.requests == [(source.url, 0), (source.url, 1000), (source.url, 2000)]
    assert (tmp_path / "part2.zip").read_bytes() == body
    assert pauses == [5.0, 10.0]


def test_a_download_that_keeps_stalling_gives_up_and_keeps_its_progress(tmp_path: Path) -> None:
    body = bytes(range(256)) * 10
    source = _source("part3.zip", body)
    server = FlakyServer({source.url: body}, failures=10, stall_after=100)

    with pytest.raises(DownloadRefusedError, match="gave up after 2 retries"):
        fetch(source, tmp_path, server.open, retries=2, sleep=lambda _: None)

    assert (tmp_path / "part3.zip.part").read_bytes() == body[:300]


def test_an_http_error_status_is_not_retried(tmp_path: Path) -> None:
    source = _source("part4.zip", b"x")
    requests: list[int] = []

    @contextmanager
    def missing(url: str, offset: int) -> Iterator[FakeResponse]:
        requests.append(offset)
        raise urllib.error.HTTPError(url, 404, "Not Found", hdrs=None, fp=None)  # type: ignore[arg-type]
        yield FakeResponse(b"", 404)  # pragma: no cover

    with pytest.raises(urllib.error.HTTPError):
        fetch(source, tmp_path, missing, sleep=lambda _: None)

    assert requests == [0]


def test_bytes_that_differ_from_the_pin_are_deleted_and_refused(tmp_path: Path) -> None:
    source = _source("topics.xml", b"the pinned bytes")
    server = FakeServer({source.url: b"other bytes here"})

    with pytest.raises(DownloadRefusedError, match="MD5"):
        fetch(source, tmp_path, server.open)

    assert not (tmp_path / "topics.xml").exists()
    assert not (tmp_path / "topics.xml.part").exists()


def test_a_wrong_size_or_sha256_is_refused(tmp_path: Path) -> None:
    body = b"content"
    server = FakeServer({"https://example.test/a": body, "https://example.test/b": body})
    short = Source("a", "https://example.test/a", 99)
    wrong_hash = Source("b", "https://example.test/b", len(body), sha256="0" * 64)

    with pytest.raises(DownloadRefusedError, match="bytes, expected"):
        fetch(short, tmp_path, server.open)
    with pytest.raises(DownloadRefusedError, match="SHA-256"):
        fetch(wrong_hash, tmp_path, server.open)


def test_a_download_that_would_fill_the_disk_is_refused_before_it_starts(tmp_path: Path) -> None:
    with pytest.raises(DownloadRefusedError, match=r"needs 2\.00 GiB plus a 1 GiB margin"):
        check_space(tmp_path, 2 << 30, free=lambda _: (2 << 30) + 10)

    check_space(tmp_path, 1 << 30, free=lambda _: 3 << 30)


def test_only_the_small_files_are_fetched_unless_the_corpus_is_asked_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    small, big = _source("qrels.txt", b"q"), _source("corpus.zip", b"zzzz", corpus=True)
    monkeypatch.setattr(download_trec, "SOURCES", (small, big))
    server = FakeServer({small.url: b"q", big.url: b"zzzz"})

    download(tmp_path, corpus=False, opener=server.open, free=_plenty)
    assert [url for url, _ in server.requests] == [small.url]

    download(tmp_path, corpus=True, opener=server.open, free=_plenty)
    assert [url for url, _ in server.requests] == [small.url, big.url]

    record = json.loads((tmp_path / "SOURCE.json").read_text(encoding="utf-8"))
    assert set(record["files"]) == {"qrels.txt", "corpus.zip"}
    assert "No licence or terms" in record["terms"]


def test_files_already_present_are_verified_not_fetched_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _source("qrels.txt", b"q")
    monkeypatch.setattr(download_trec, "SOURCES", (source,))
    (tmp_path / "qrels.txt").write_bytes(b"q")
    server = FakeServer({})

    download(tmp_path, corpus=False, opener=server.open, free=lambda _: 0)

    assert server.requests == []
    (tmp_path / "qrels.txt").write_bytes(b"x")
    with pytest.raises(DownloadRefusedError, match="MD5"):
        download(tmp_path, corpus=False, opener=server.open, free=lambda _: 0)


def test_the_command_reports_a_refusal_with_exit_code_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(download_trec, "SOURCES", (_source("qrels.txt", b"q"),))
    (tmp_path / "qrels.txt").write_bytes(b"tampered")

    assert download_trec.main(["--target", str(tmp_path)]) == 2
    assert "refused:" in capsys.readouterr().err


def test_every_pinned_source_uses_https_and_has_a_hash() -> None:
    for source in download_trec.SOURCES:
        assert source.url.startswith("https://")
        assert (source.md5 is None) != (source.sha256 is None)
    corpus = [s for s in download_trec.SOURCES if s.corpus]
    assert len(corpus) == 5
    assert sum(s.size for s in corpus) == 1_794_720_444
