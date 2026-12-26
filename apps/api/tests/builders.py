"""Synthetic records in the shape of the benchmark's files. No real trial or patient text."""

import zipfile
from pathlib import Path
from xml.sax.saxutils import escape


def trial_xml(
    nct_id: str,
    title: str,
    *,
    conditions: tuple[str, ...] = (),
    summary: str = "",
    criteria: str | None = "Inclusion Criteria:\r\n\r\n  -  adults\r\n",
    gender: str | None = "All",
    minimum_age: str | None = "18 Years",
    maximum_age: str | None = "N/A",
    phase: str | None = "Phase 2",
    status: str | None = "Recruiting",
    official_title: str | None = None,
) -> bytes:
    """A ``clinical_study`` record as the 2021 snapshot writes them, wrapped lines and all."""
    parts = [
        "<clinical_study>",
        "  <required_header><download_date>ClinicalTrials.gov processed this data on "
        "April 27, 2021</download_date></required_header>",
        f"  <id_info><org_study_id>X-1</org_study_id><nct_id>{nct_id}</nct_id></id_info>",
    ]
    if title:
        parts.append(f"  <brief_title>{escape(title)}</brief_title>")
    if official_title:
        parts.append(f"  <official_title>{escape(official_title)}</official_title>")
    if summary:
        parts.append(
            f"  <brief_summary>\n    <textblock>\n      {escape(summary)}&#xD;\n    </textblock>\n"
            "  </brief_summary>"
        )
    if status:
        parts.append(f"  <overall_status>{status}</overall_status>")
    if phase:
        parts.append(f"  <phase>{phase}</phase>")
    parts.extend(f"  <condition>{escape(c)}</condition>" for c in conditions)
    eligibility = ["  <eligibility>"]
    if criteria is not None:
        eligibility.append(f"    <criteria><textblock>{escape(criteria)}</textblock></criteria>")
    if gender:
        eligibility.append(f"    <gender>{gender}</gender>")
    if minimum_age:
        eligibility.append(f"    <minimum_age>{minimum_age}</minimum_age>")
    if maximum_age:
        eligibility.append(f"    <maximum_age>{maximum_age}</maximum_age>")
    eligibility.append("  </eligibility>")
    parts.extend(eligibility)
    parts.append("</clinical_study>")
    return "\n".join(parts).encode("utf-8")


def corpus_zip(path: Path, records: dict[str, bytes], part: int = 1) -> Path:
    """A zip laid out like the snapshot: a folder per block of ids, one file per trial."""
    root = f"ClinicalTrials.2021-04-27.part{part}"
    with zipfile.ZipFile(path, "w") as archive:
        folders = sorted({f"{root}/{nct_id[:7]}xxxx/" for nct_id in records})
        for folder in folders:
            archive.writestr(folder, b"")
        for nct_id, body in records.items():
            archive.writestr(f"{root}/{nct_id[:7]}xxxx/{nct_id}.xml", body)
    return path


def topics_xml(year: int, topics: dict[str, str]) -> bytes:
    body = "".join(
        f'<topic number="{number}">\n{escape(text)}\n</topic>\n' for number, text in topics.items()
    )
    return f'<topics task="{year} TREC Clinical Trials">\n{body}</topics>\n'.encode()


def qrels_text(rows: list[tuple[str, str, int]]) -> str:
    return "".join(f"{topic} 0 {nct_id} {grade}\n" for topic, nct_id, grade in rows)
