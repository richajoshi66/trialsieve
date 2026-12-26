import hashlib
import sys
from pathlib import Path

import build_pgvector
import dev_db
import pytest
from build_pgvector import BuildRefusedError, install, local_control, verify

CONTROL = (
    "comment = 'vector data type'\ndefault_version = '1.0.0'\n"
    "module_pathname = '$libdir/vector'\nrelocatable = true\n"
)


def test_only_the_pinned_archive_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(build_pgvector, "SHA256", hashlib.sha256(b"pinned").hexdigest())

    verify(b"pinned")
    with pytest.raises(BuildRefusedError, match="SHA-256"):
        verify(b"tampered")


def test_the_control_file_loads_the_library_by_name() -> None:
    assert "module_pathname = 'vector'" in local_control(CONTROL)
    with pytest.raises(BuildRefusedError, match=r"unexpected vector\.control"):
        local_control("module_pathname = '/somewhere/else'\n")


def test_install_lays_out_lib_and_share_extension(tmp_path: Path) -> None:
    source, target = tmp_path / "src", tmp_path / "pgvector"
    (source / "sql").mkdir(parents=True)
    (source / "vector.dll").write_bytes(b"MZ")
    (source / "vector.control").write_text(CONTROL, encoding="utf-8")
    (source / "sql" / "vector--1.0.0.sql").write_text("-- sql", encoding="utf-8")
    (source / "sql" / "vector.sql").write_text("-- template, not installed", encoding="utf-8")

    install(source, target)

    assert (target / "lib" / "vector.dll").read_bytes() == b"MZ"
    extension = target / "share" / "extension"
    assert sorted(p.name for p in extension.iterdir()) == ["vector--1.0.0.sql", "vector.control"]
    assert "module_pathname = 'vector'" in (extension / "vector.control").read_text("utf-8")


def test_the_dev_cluster_loads_pgvector_only_from_the_checkout(tmp_path: Path) -> None:
    assert dev_db.pgvector_options(tmp_path / "missing") == ""

    library = tmp_path / "lib" / ("vector.dll" if sys.platform == "win32" else "vector.so")
    library.parent.mkdir(parents=True)
    library.write_bytes(b"")
    options = dev_db.pgvector_options(tmp_path)

    assert f"extension_control_path=$system{';' if sys.platform == 'win32' else ':'}" in options
    assert f"{tmp_path.as_posix()}/share" in options
    assert "dynamic_library_path=$libdir" in options
    assert f"{tmp_path.as_posix()}/lib" in options
