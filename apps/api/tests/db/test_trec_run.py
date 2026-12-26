"""A configuration runs end to end against real PostgreSQL and the files it writes rescore."""

from pathlib import Path

import pytest

from evals import trec
from tests.builders import corpus_zip, qrels_text, topics_xml, trial_xml
from tests.db.test_lexical import RECORDS
from trialsieve.benchmark.corpus import iter_trials
from trialsieve.ingest.snapshot import load_snapshot


@pytest.fixture
def benchmark(empty_db: str, tmp_path: Path) -> Path:
    load_snapshot(iter_trials([corpus_zip(tmp_path / "part1.zip", RECORDS)]), empty_db)
    data = tmp_path / "data"
    data.mkdir()
    topics = {str(n): "nothing relevant here" for n in range(1, 76)}
    topics["1"] = "A man with an anaplastic astrocytoma of the spine."
    topics["2"] = "Knee osteoarthritis with knee pain."
    (data / "topics2021.xml").write_bytes(topics_xml(2021, topics))
    rows = [("1", "NCT99000001", 2), ("1", "NCT99000002", 0), ("2", "NCT99000003", 2)]
    (data / "qrels2021.txt").write_text(qrels_text(rows), encoding="ascii")
    return data


@pytest.mark.parametrize("name", ["lexical-pg", "lexical-bm25"])
@pytest.mark.parametrize("scope", ["full", "judged-pool"])
async def test_a_configuration_runs_writes_its_files_and_rescores(
    empty_db: str, benchmark: Path, tmp_path: Path, name: str, scope: trec.Scope
) -> None:
    runs, results_dir = tmp_path / "runs", tmp_path / "results"

    result = await trec.run_config(
        trec.Config.load(name), 2021, scope, empty_db, benchmark,
        runs_dir=runs, results_dir=results_dir,
    )  # fmt: skip

    run = trec.read_run(trec.run_path(name, 2021, scope, runs))
    assert run["1"][0] == "NCT99000001"
    assert run["2"][0] == "NCT99000003"
    assert result["corpus"]["trials"] == 3
    assert result["topics"] == 2
    assert result["mean"]["ndcg@10"] == pytest.approx(1.0)
    doc = tmp_path / "EVALS.md"
    doc.write_text(f"{trec.TABLE_START}\n{trec.TABLE_END}\n", encoding="utf-8")
    doc.write_text(trec.render_doc(doc.read_text("utf-8"), [result]), encoding="utf-8")
    assert trec.check(results_dir, runs, trec.CONFIGS_DIR, benchmark, doc) == 1


async def test_the_judged_pool_hides_trials_nobody_judged(
    empty_db: str, benchmark: Path, tmp_path: Path
) -> None:
    extra = {"NCT99000009": trial_xml("NCT99000009", "Spine astrocytoma astrocytoma trial")}
    load_snapshot(iter_trials([corpus_zip(tmp_path / "more.zip", {**RECORDS, **extra})]), empty_db)

    full = await trec.run_config(
        trec.Config.load("lexical-pg"), 2021, "full", empty_db, benchmark,
        runs_dir=tmp_path / "r1", results_dir=tmp_path / "s1",
    )  # fmt: skip
    pooled = await trec.run_config(
        trec.Config.load("lexical-pg"), 2021, "judged-pool", empty_db, benchmark,
        runs_dir=tmp_path / "r2", results_dir=tmp_path / "s2",
    )  # fmt: skip

    full_run = trec.read_run(trec.run_path("lexical-pg", 2021, "full", tmp_path / "r1"))
    pooled_run = trec.read_run(trec.run_path("lexical-pg", 2021, "judged-pool", tmp_path / "r2"))
    assert "NCT99000009" in full_run["1"]
    assert "NCT99000009" not in pooled_run["1"]
    assert pooled["mean"]["judged@10"] >= full["mean"]["judged@10"]
