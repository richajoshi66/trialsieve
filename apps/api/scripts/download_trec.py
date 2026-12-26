"""Download the TREC Clinical Trials 2021 and 2022 benchmark, pinned and verified.

From ``apps/api``::

    uv run python scripts/download_trec.py            # topics and judgments, about 1.4 MB
    uv run python scripts/download_trec.py --corpus   # plus the corpus: five zips, 1.79 GB

Files land in ``data/raw/trec-ct`` at the repository root and are never committed.

What it checks:

1. Every file has a pinned size and hash. The topics, the 2021 judgments and the
   corpus are checked against the MD5s that ``ir_datasets`` publishes for them; the
   2022 judgments, which ``ir_datasets`` does not list, against a SHA-256 pinned on
   26 December 2026. A file that differs is deleted and the script stops, so every
   number in this repository comes from exactly the same bytes.
2. Before a large download it checks the free disk space and refuses if the files
   would leave less than 1 GiB free.
3. An interrupted corpus part resumes where it stopped (an HTTP range request).

Terms. Neither the track pages (trec-cds.org) nor NIST's TREC data pages state a
licence or terms of use for the topics, the judgments or the corpus (checked
26 December 2026). The corpus is a snapshot of ClinicalTrials.gov, which the U.S.
National Library of Medicine maintains. See ``docs/DATA.md``.
"""

import argparse
import hashlib
import http.client
import json
import shutil
import ssl
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

USER_AGENT = "trialsieve-download/0.1"
CHUNK = 1 << 20
SPACE_MARGIN = 1 << 30
RETRIES = 8
"""Times a stalled or dropped download is resumed before giving up."""
TRANSIENT = (
    TimeoutError,
    ConnectionError,
    ssl.SSLError,
    http.client.HTTPException,
    urllib.error.URLError,
)
"""Network failures worth resuming after. An HTTP error status (a subclass of URLError) is not."""
DEFAULT_TARGET = Path(__file__).resolve().parents[3] / "data" / "raw" / "trec-ct"
CORPUS_BASE = "https://www.trec-cds.org/2021_data"


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    size: int
    md5: str | None = None
    sha256: str | None = None
    corpus: bool = False


SOURCES: tuple[Source, ...] = (
    Source(
        "topics2021.xml",
        "https://www.trec-cds.org/topics2021.xml",
        64_618,
        md5="6d842b40387d760274447c1f8d7396a8",
    ),
    Source(
        "topics2022.xml",
        "https://www.trec-cds.org/topics2022.xml",
        32_423,
        md5="73bcb3985a17fd60d786f5d8f5a0bb2e",
    ),
    Source(
        "qrels2021.txt",
        "https://trec.nist.gov/data/trials/qrels2021.txt",
        676_496,
        md5="0335d95c58d5f5fd9bc730bccb60ca90",
    ),
    Source(
        "qrels2022.txt",
        "https://trec.nist.gov/data/trials/qrels2022.txt",
        666_030,
        sha256="e569a531489e03f7b1fab03fe169c8ea66f4a59e8180fa9858b1a6e4bdcb0c5c",
    ),
    *(
        Source(
            f"ClinicalTrials.2021-04-27.part{part}.zip",
            f"{CORPUS_BASE}/ClinicalTrials.2021-04-27.part{part}.zip",
            size,
            md5=md5,
            corpus=True,
        )
        for part, size, md5 in (
            (1, 382_792_518, "e12eb9a0d21452503b0ef8874c69f490"),
            (2, 378_478_271, "f6986125506434887a162f144ca4d9a2"),
            (3, 375_998_752, "9b7fb528b22edfcf4535154cc3d98111"),
            (4, 360_825_058, "4fd98d209e7b62cee87af211c0c281f6"),
            (5, 296_625_845, "a747f09ac5d4f3cd0cc75957ad9f32d8"),
        )
    ),
)


class DownloadRefusedError(RuntimeError):
    """The bytes, or the machine, are not what this download was pinned against."""


class Response(Protocol):
    status: int

    def read(self, size: int = -1, /) -> bytes: ...


Open = Callable[[str, int], AbstractContextManager[Response]]
"""Open ``url`` from byte ``offset`` (a range request when the offset is not zero)."""


def http_open(url: str, offset: int) -> AbstractContextManager[Response]:
    headers = {"User-Agent": USER_AGENT}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    request = urllib.request.Request(url, headers=headers)  # noqa: S310 - the fixed https URLs above
    response: AbstractContextManager[Response] = urllib.request.urlopen(request, timeout=120)  # noqa: S310
    return response


def _chunks(response: Response) -> Iterator[bytes]:
    while chunk := response.read(CHUNK):
        yield chunk


def digests(path: Path) -> tuple[str, str]:
    """The MD5 and SHA-256 of a file, read once."""
    md5 = hashlib.md5(usedforsecurity=False)
    sha256 = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(CHUNK):
            md5.update(block)
            sha256.update(block)
    return md5.hexdigest(), sha256.hexdigest()


def verify(source: Source, path: Path) -> str:
    """Check size and pinned hash; return the SHA-256. Raises on any difference."""
    size = path.stat().st_size
    if size != source.size:
        raise DownloadRefusedError(f"{source.name} is {size:,} bytes, expected {source.size:,}")
    md5, sha256 = digests(path)
    if source.md5 is not None and md5 != source.md5:
        raise DownloadRefusedError(f"{source.name} MD5 is {md5}, expected {source.md5}")
    if source.sha256 is not None and sha256 != source.sha256:
        raise DownloadRefusedError(f"{source.name} SHA-256 is {sha256}, expected {source.sha256}")
    return sha256


def check_space(target: Path, needed: int, free: Callable[[Path], int] | None = None) -> None:
    """Refuse a download that would leave less than ``SPACE_MARGIN`` free."""
    available = (free or (lambda folder: shutil.disk_usage(folder).free))(target)
    if needed + SPACE_MARGIN > available:
        raise DownloadRefusedError(
            f"needs {needed / 2**30:.2f} GiB plus a 1 GiB margin, "
            f"but only {available / 2**30:.2f} GiB is free on the disk holding {target}"
        )


def _receive(source: Source, partial: Path, opener: Open) -> None:
    """Append the rest of ``source`` to ``partial``, starting where it stops."""
    offset = _partial_size(partial)
    if offset > source.size:
        partial.unlink()
        offset = 0
    if offset == source.size:
        return
    with opener(source.url, offset) as response:
        if offset and response.status != 206:
            # The server ignored the range: start again from the first byte.
            offset = 0
        with partial.open("ab" if offset else "wb") as stream:
            for chunk in _chunks(response):
                stream.write(chunk)


def fetch(
    source: Source,
    target: Path,
    opener: Open = http_open,
    *,
    retries: int = RETRIES,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """Download one file into ``target``, resuming a partial one. Returns its SHA-256.

    A dropped or stalled connection is resumed from the bytes already on disk, up to
    ``retries`` times, waiting longer after each failure. An HTTP error status is not retried.
    """
    final = target / source.name
    partial = target / f"{source.name}.part"
    for attempt in range(retries + 1):
        try:
            _receive(source, partial, opener)
            break
        except urllib.error.HTTPError:
            raise
        except TRANSIENT as error:
            if attempt == retries:
                raise DownloadRefusedError(
                    f"{source.name}: gave up after {retries} retries ({error!r}); "
                    "run the command again to resume"
                ) from error
            pause = min(60.0, 5.0 * 2**attempt)
            print(
                f"  {source.name}: {error!r} at {_partial_size(partial):,} bytes; "
                f"resuming in {pause:.0f} s",
                flush=True,
            )
            sleep(pause)
    try:
        sha256 = verify(source, partial)
    except DownloadRefusedError:
        partial.unlink()
        raise
    partial.replace(final)
    return sha256


def download(
    target: Path,
    *,
    corpus: bool,
    opener: Open = http_open,
    free: Callable[[Path], int] | None = None,
) -> dict[str, str]:
    """Fetch and verify every selected file that is not already present and verified."""
    target.mkdir(parents=True, exist_ok=True)
    selected = [source for source in SOURCES if corpus or not source.corpus]
    present: dict[str, str] = {}
    missing: list[Source] = []
    for source in selected:
        path = target / source.name
        if path.exists():
            present[source.name] = verify(source, path)
        else:
            missing.append(source)

    remaining = sum(
        source.size - _partial_size(target / f"{source.name}.part") for source in missing
    )
    if missing:
        check_space(target, remaining, free)

    for source in missing:
        print(f"downloading {source.name} ({source.size / 2**20:,.1f} MiB)", flush=True)
        present[source.name] = fetch(source, target, opener)

    record = {
        "benchmark": "TREC Clinical Trials 2021 and 2022",
        "pages": ["https://www.trec-cds.org/2021.html", "https://www.trec-cds.org/2022.html"],
        "terms": "No licence or terms of use stated on the track or NIST pages (checked "
        "2026-12-26). The corpus is a 27 April 2021 snapshot of ClinicalTrials.gov "
        "(U.S. National Library of Medicine). See docs/DATA.md.",
        "files": {
            source.name: {"url": source.url, "bytes": source.size, "sha256": present[source.name]}
            for source in selected
        },
        "verified_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (target / "SOURCE.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return present


def _partial_size(path: Path) -> int:
    return path.stat().st_size if path.exists() else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download the pinned TREC Clinical Trials data")
    parser.add_argument("--target", type=Path, default=DEFAULT_TARGET)
    parser.add_argument(
        "--corpus", action="store_true", help="also download the corpus: five zips, 1.79 GB"
    )
    args = parser.parse_args(argv)
    try:
        files = download(args.target, corpus=args.corpus)
    except DownloadRefusedError as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 2
    print(f"{len(files)} files present and verified in {args.target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
