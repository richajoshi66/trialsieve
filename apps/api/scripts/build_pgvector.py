"""Build pgvector into this checkout for the local dev cluster, without touching the system.

From ``apps/api``, on Windows with the Visual Studio 2022 Build Tools::

    uv run python scripts/build_pgvector.py
    uv run python scripts/dev_db.py stop && uv run python scripts/dev_db.py start

It downloads the pinned pgvector release (checked by SHA-256), builds it with
``nmake`` against the local PostgreSQL 18 headers, and installs it into
``.data/pgvector`` (ignored by git). ``scripts/dev_db.py`` then starts the cluster
with ``extension_control_path`` and ``dynamic_library_path`` pointing there, so
nothing is written under the PostgreSQL installation and the system service
never sees it. CI and Docker use the official ``pgvector/pgvector`` image instead.
"""

import argparse
import hashlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

VERSION = "1.0.0"
COMMIT = "5ffa949c3f286ec8fe3b37ec4c17dd24d2522afc"
SHA256 = "4c51677b5620bce4544f06b34e354805ce05662be58927ae6119ce54c4d15952"
URL = f"https://github.com/pgvector/pgvector/archive/refs/tags/v{VERSION}.tar.gz"
API_DIR = Path(__file__).resolve().parents[1]
TARGET = API_DIR / ".data" / "pgvector"
PG_ROOT = Path(r"C:\Program Files\PostgreSQL\18")
VCVARS = (
    Path(r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools")
    / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
)  # fmt: skip


class BuildRefusedError(RuntimeError):
    """The source or the toolchain is not what this build was pinned against."""


def verify(archive: bytes) -> None:
    digest = hashlib.sha256(archive).hexdigest()
    if digest != SHA256:
        raise BuildRefusedError(f"pgvector archive SHA-256 is {digest}, expected {SHA256}")


def local_control(control: str) -> str:
    """The control file, loading the library by name so ``dynamic_library_path`` finds it."""
    if "module_pathname = '$libdir/vector'" not in control:
        raise BuildRefusedError("unexpected vector.control; review before building")
    return control.replace("module_pathname = '$libdir/vector'", "module_pathname = 'vector'")


def install(source: Path, target: Path) -> None:
    """Copy the built library and the extension's SQL and control files into ``target``."""
    (target / "lib").mkdir(parents=True, exist_ok=True)
    extension = target / "share" / "extension"
    extension.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source / "vector.dll", target / "lib" / "vector.dll")
    for script in sorted((source / "sql").glob("vector--*.sql")):
        shutil.copy2(script, extension / script.name)
    control = (source / "vector.control").read_text(encoding="utf-8")
    (extension / "vector.control").write_text(
        local_control(control), encoding="utf-8", newline="\n"
    )


def build(target: Path = TARGET) -> Path:  # pragma: no cover - needs MSVC and PostgreSQL
    if sys.platform != "win32":
        raise BuildRefusedError("this builds the Windows DLL; elsewhere use pgvector/pgvector")
    for needed in (VCVARS, PG_ROOT / "include" / "server"):
        if not needed.exists():
            raise BuildRefusedError(f"{needed} not found")
    request = urllib.request.Request(URL, headers={"User-Agent": "trialsieve-download/0.1"})
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 - pinned https URL
        archive: bytes = response.read()
    verify(archive)
    with tempfile.TemporaryDirectory() as scratch:
        tar = Path(scratch) / "pgvector.tar.gz"
        tar.write_bytes(archive)
        with tarfile.open(tar) as bundle:
            if bundle.pax_headers.get("comment") != COMMIT:
                raise BuildRefusedError("the archive is not the pinned commit")
            bundle.extractall(scratch, filter="data")
        source = Path(scratch) / f"pgvector-{VERSION}"
        # A batch file, because cmd.exe re-parses quotes in a /c command line.
        script = Path(scratch) / "build.bat"
        script.write_text(
            "@echo off\r\n"
            f'call "{VCVARS}" >nul || exit /b 1\r\n'
            f'set "PGROOT={PG_ROOT}"\r\n'
            f'cd /d "{source}" || exit /b 1\r\n'
            "nmake /nologo /F Makefile.win\r\n",
            encoding="ascii",
            newline="",
        )
        subprocess.run(["cmd.exe", "/c", str(script)], check=True)  # noqa: S603, S607
        install(source, target)
    return target


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - see build()
    parser = argparse.ArgumentParser(description="Build pgvector into .data/pgvector")
    parser.parse_args(argv)
    try:
        target = build()
    except BuildRefusedError as refused:
        print(f"refused: {refused}", file=sys.stderr)
        return 2
    print(f"pgvector {VERSION} installed in {target}; restart the dev cluster to load it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
