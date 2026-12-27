"""A throwaway PostgreSQL cluster for local development and tests, with no Docker.

From ``apps/api``::

    uv run python scripts/dev_db.py start    # creates .data/pg on first run
    uv run python scripts/dev_db.py stop
    uv run python scripts/dev_db.py url      # prints the URL for TRIALSIEVE_DATABASE_URL

Three databases: ``trialsieve`` (the live index), ``trialsieve_bench`` (the 2021
benchmark snapshot, for evaluation only) and ``trialsieve_test``.

It runs the PostgreSQL binaries already on the machine (``initdb``, ``pg_ctl``)
as the current user, on its own port, with trust authentication bound to
127.0.0.1 only. It does not touch a system PostgreSQL service. Set
``PG_BIN`` to the binaries' folder if they are not on ``PATH``.

"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = API_DIR / ".data" / "pg"
PGVECTOR_DIR = API_DIR / ".data" / "pgvector"
"""Built by ``scripts/build_pgvector.py``; loaded from here, never from the system install."""
PORT = 54333
URL = f"postgresql://trialsieve@127.0.0.1:{PORT}/trialsieve"
DEFAULT_BIN = Path(r"C:\Program Files\PostgreSQL\18\bin")


def _bin(name: str, pg_bin: Path | None) -> str:
    for folder in (pg_bin, DEFAULT_BIN):
        if folder is not None:
            for candidate in (folder / f"{name}.exe", folder / name):
                if candidate.exists():
                    return str(candidate)
    found = shutil.which(name)
    if found is None:
        raise SystemExit(f"{name} not found; pass --pg-bin with the PostgreSQL bin folder")
    return found


def _run(*args: str) -> None:
    # Output goes nowhere: a started server inherits these handles and would hold
    # the caller's pipe open (on Windows the command then never returns).
    subprocess.run(  # noqa: S603 - fixed binaries, our own arguments
        args,
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def pgvector_options(folder: Path = PGVECTOR_DIR) -> str:
    """Server options that load the project's own pgvector build, if there is one.

    PostgreSQL 18 looks for extension control files in ``extension_control_path``
    (it appends ``extension`` to each entry) and for libraries in
    ``dynamic_library_path``, so the extension lives in this checkout and the
    system installation stays untouched.
    """
    library = folder / "lib" / ("vector.dll" if sys.platform == "win32" else "vector.so")
    if not library.exists():
        return ""
    root = folder.as_posix()
    separator = ";" if sys.platform == "win32" else ":"
    return (
        f" -c extension_control_path=$system{separator}{root}/share"
        f" -c dynamic_library_path=$libdir{separator}{root}/lib"
    )


WAL_OPTIONS = " -c wal_level=minimal -c max_wal_senders=0 -c max_wal_size=256MB"
"""A development cluster needs no replication or point-in-time recovery. With a minimal WAL,
the snapshot loader's TRUNCATE and COPY in one transaction write no log at all, which keeps a
full-corpus load from needing a gigabyte of temporary WAL."""


def _start_server(pg_ctl: str) -> None:
    """Start detached, so the server outlives the shell or job that ran this script."""
    args = [
        pg_ctl, "start", "-D", str(DATA_DIR), "-w", "-l", str(DATA_DIR.parent / "pg.log"),
        "-o", f"-p {PORT} -c listen_addresses=127.0.0.1{WAL_OPTIONS}{pgvector_options()}",
    ]  # fmt: skip
    if sys.platform != "win32":
        _run(*args)
        return
    detached = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
    for flags in (detached | subprocess.CREATE_BREAKAWAY_FROM_JOB, detached):
        try:
            subprocess.run(  # noqa: S603
                args, check=True, creationflags=flags, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )  # fmt: skip
        except OSError:  # the caller's job may forbid breaking away
            continue
        return
    raise SystemExit("could not start PostgreSQL")


def start(pg_bin: Path | None) -> None:
    if not (DATA_DIR / "PG_VERSION").exists():
        DATA_DIR.parent.mkdir(parents=True, exist_ok=True)
        _run(
            _bin("initdb", pg_bin), "-D", str(DATA_DIR), "-U", "trialsieve",
            "--auth=trust", "--encoding=UTF8", "--no-locale",
        )  # fmt: skip
    status = subprocess.run(  # noqa: S603
        [_bin("pg_ctl", pg_bin), "status", "-D", str(DATA_DIR)], capture_output=True, check=False
    )
    if status.returncode != 0:
        _start_server(_bin("pg_ctl", pg_bin))
    created = subprocess.run(  # noqa: S603
        [_bin("psql", pg_bin), "-h", "127.0.0.1", "-p", str(PORT), "-U", "trialsieve",
         "-d", "postgres", "-tAc", "SELECT 1 FROM pg_database WHERE datname = 'trialsieve'"],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    if created.stdout.strip() != "1":
        for name in ("trialsieve", "trialsieve_bench", "trialsieve_test"):
            _run(
                _bin("psql", pg_bin), "-h", "127.0.0.1", "-p", str(PORT), "-U", "trialsieve",
                "-d", "postgres", "-c", f"CREATE DATABASE {name}",
            )  # fmt: skip
    if not pgvector_options():
        print("pgvector not built: run scripts/build_pgvector.py, then restart", file=sys.stderr)
    print(URL)


def stop(pg_bin: Path | None) -> None:
    _run(_bin("pg_ctl", pg_bin), "stop", "-D", str(DATA_DIR), "-m", "fast")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Local PostgreSQL for development")
    parser.add_argument("action", choices=["start", "stop", "url"])
    parser.add_argument("--pg-bin", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.action == "start":
        start(args.pg_bin)
    elif args.action == "stop":
        stop(args.pg_bin)
    else:
        print(URL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
