"""The corpus: the 27 April 2021 ClinicalTrials.gov snapshot, one XML file per trial.

The files follow ClinicalTrials.gov's legacy schema (root ``clinical_study``), in
five zips with members like ``ClinicalTrials.2021-04-27.part1/NCT0000xxxx/NCT00000102.xml``.
They are read straight from the zips; nothing is extracted to disk.

Only the fields the pipeline uses are kept. Locations are left out: the track
ignored location when judging, and the live index (synced from the current API)
carries its own.
"""

import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

Sex = Literal["all", "female", "male"]

_NCT_ID = re.compile(r"NCT\d{8}")
_AGE = re.compile(r"(\d+(?:\.\d+)?)\s+(Year|Month|Week|Day|Hour|Minute)s?", re.IGNORECASE)
_UNIT_PER_YEAR = {
    "year": 1.0,
    "month": 12.0,
    "week": 52.1775,
    "day": 365.25,
    "hour": 8766.0,
    "minute": 525_960.0,
}
_SEX: dict[str, Sex] = {"all": "all", "female": "female", "male": "male"}


@dataclass(frozen=True, slots=True)
class Trial:
    nct_id: str
    title: str
    conditions: tuple[str, ...]
    status: str
    phase: str | None
    min_age_years: float | None
    max_age_years: float | None
    sex: Sex
    summary: str
    eligibility: str

    @property
    def content_hash(self) -> str:
        """SHA-256 of the fields above: equal hashes mean nothing the pipeline uses changed."""
        canonical = json.dumps(asdict(self), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def normalise_text(text: str | None) -> str:
    """Collapse the snapshot's hard-wrapped lines (``&#xD;`` and indentation) but keep
    paragraph and list structure: one line per non-empty source line, stripped."""
    if not text:
        return ""
    # The snapshot ends wrapped lines with "&#xD;" and a newline: one break, not two.
    lines = (line.strip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
    out: list[str] = []
    for line in lines:
        if line:
            out.append(line)
        elif out and out[-1] != "":
            out.append("")
    return "\n".join(out).strip()


def parse_age(text: str | None) -> float | None:
    """``"18 Years"`` is 18.0, ``"6 Months"`` is 0.5; ``"N/A"`` or nothing means no limit."""
    if text is None:
        return None
    match = _AGE.fullmatch(text.strip())
    if match is None:
        return None
    value, unit = float(match.group(1)), match.group(2).lower()
    return round(value / _UNIT_PER_YEAR[unit], 4)


def _text(root: ET.Element, path: str) -> str:
    element = root.find(path)
    return "" if element is None or element.text is None else element.text.strip()


def parse_trial(xml: bytes) -> Trial:
    """Parse one trial record. Raises ``ValueError`` if it has no valid NCT id."""
    root = ET.fromstring(xml)  # noqa: S314 - members of the pinned, hash-verified snapshot
    if root.tag != "clinical_study":
        raise ValueError(f"expected <clinical_study>, found <{root.tag}>")
    nct_id = _text(root, "id_info/nct_id")
    if not _NCT_ID.fullmatch(nct_id):
        raise ValueError(f"not an NCT id: {nct_id!r}")
    title = _text(root, "brief_title") or _text(root, "official_title")
    phase = _text(root, "phase")
    return Trial(
        nct_id=nct_id,
        title=normalise_text(title),
        conditions=tuple(
            normalise_text(element.text) for element in root.findall("condition") if element.text
        ),
        status=_text(root, "overall_status") or "Unknown status",
        phase=None if phase in {"", "N/A"} else phase,
        min_age_years=parse_age(_text(root, "eligibility/minimum_age") or None),
        max_age_years=parse_age(_text(root, "eligibility/maximum_age") or None),
        sex=_sex(_text(root, "eligibility/gender")),
        summary=normalise_text(_text(root, "brief_summary/textblock")),
        eligibility=normalise_text(_text(root, "eligibility/criteria/textblock")),
    )


def _sex(text: str) -> Sex:
    return _SEX.get(text.lower(), "all")


def iter_trials(parts: Iterable[Path]) -> Iterator[Trial]:
    """Every trial in the given zips, in archive order. Directory entries are skipped."""
    for part in parts:
        with zipfile.ZipFile(part) as archive:
            for info in archive.infolist():
                if info.is_dir() or not info.filename.endswith(".xml"):
                    continue
                yield parse_trial(archive.read(info))
