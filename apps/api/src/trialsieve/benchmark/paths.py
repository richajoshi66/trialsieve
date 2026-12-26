"""Where the downloaded benchmark files live in a checkout."""

from pathlib import Path

YEARS = (2021, 2022)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[5]


def data_dir() -> Path:
    """``data/raw/trec-ct``, filled by ``scripts/download_trec.py``."""
    return repo_root() / "data" / "raw" / "trec-ct"


def corpus_parts(folder: Path | None = None) -> list[Path]:
    """The five corpus zips, in order. Missing parts are an error, not a smaller corpus."""
    folder = folder or data_dir()
    parts = [folder / f"ClinicalTrials.2021-04-27.part{n}.zip" for n in range(1, 6)]
    missing = [part.name for part in parts if not part.exists()]
    if missing:
        raise FileNotFoundError(
            f"corpus parts missing: {', '.join(missing)}; run scripts/download_trec.py --corpus"
        )
    return parts
