"""The evaluation runner: configurations, run files, results, and the reproduction check."""

import json
from collections.abc import Collection
from pathlib import Path
from typing import Any

import pytest

from evals import trec
from evals.trec import CheckFailedError, Config, check, collect, read_run, write_run
from tests.builders import qrels_text
from trialsieve.benchmark.topics import Topic
from trialsieve.core.settings import Settings
from trialsieve.pipeline.lexical import Hit

PG = 'name = "{name}"\ndescription = "d"\nretriever = "pg-fts"\n[pg]\nrank = "ts_rank"\n'


@pytest.fixture
def workspace(tmp_path: Path) -> dict[str, Path]:
    folders = {name: tmp_path / name for name in ("configs", "runs", "results", "data")}
    for folder in folders.values():
        folder.mkdir()
    (folders["configs"] / "lex.toml").write_text(PG.format(name="lex"), encoding="utf-8")
    rows = [("1", "NCT99000001", 2), ("1", "NCT99000002", 0), ("2", "NCT99000003", 2)]
    (folders["data"] / "qrels2021.txt").write_text(qrels_text(rows), encoding="ascii")
    folders["doc"] = tmp_path / "EVALS.md"
    folders["doc"].write_text(f"# E\n\n{trec.TABLE_START}\nold\n{trec.TABLE_END}\n", "utf-8")
    return folders


def _record(ws: dict[str, Path], run: dict[str, list[str]]) -> dict[str, Any]:
    config = Config.load("lex", ws["configs"])
    results = trec.build_results(config, 2021, "full", run, [10.0, 30.0], 3, ws["data"])
    trec.write_run(trec.run_path("lex", 2021, "full", ws["runs"]), run)
    path = trec.results_path("lex", 2021, "full", ws["results"])
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(results), encoding="utf-8")
    return results


def _check(ws: dict[str, Path]) -> int:
    return check(ws["results"], ws["runs"], ws["configs"], ws["data"], ws["doc"])


def _render(ws: dict[str, Path]) -> None:
    doc = ws["doc"].read_text(encoding="utf-8")
    ws["doc"].write_text(trec.render_doc(doc, trec.committed_results(ws["results"])), "utf-8")


def test_a_configuration_loads_with_a_hash_of_its_exact_bytes(tmp_path: Path) -> None:
    (tmp_path / "a.toml").write_text(PG.format(name="a"), encoding="utf-8")
    (tmp_path / "b.toml").write_text(PG.format(name="b") + "normalization = 0\n", "utf-8")

    a, b = Config.load("a", tmp_path), Config.load("b", tmp_path)

    assert (a.retriever, a.pg.rank, a.pg.normalization) == ("pg-fts", "ts_rank", 1)
    assert b.pg.normalization == 0
    assert a.sha256 != b.sha256


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        (PG.format(name="other"), "names itself"),
        ('name = "c"\ndescription = "d"\nretriever = "magic"\n', "unknown retriever"),
    ],
)
def test_inconsistent_configurations_are_refused(tmp_path: Path, body: str, problem: str) -> None:
    (tmp_path / "c.toml").write_text(body, encoding="utf-8")

    with pytest.raises(ValueError, match=problem):
        Config.load("c", tmp_path)


def test_the_committed_configurations_load() -> None:
    names = sorted(path.stem for path in trec.CONFIGS_DIR.glob("*.toml"))

    assert names == ["lexical-bm25", "lexical-pg"]
    assert Config.load("lexical-bm25").retriever == "bm25"


def test_a_run_file_round_trips_and_is_byte_for_byte_stable(tmp_path: Path) -> None:
    run = {"2": ["NCT99000003"], "1": ["NCT99000001", "NCT99000002"]}

    write_run(tmp_path / "a.json.gz", run)
    write_run(tmp_path / "b.json.gz", dict(reversed(run.items())))

    assert read_run(tmp_path / "a.json.gz") == run
    assert (tmp_path / "a.json.gz").read_bytes() == (tmp_path / "b.json.gz").read_bytes()


async def test_every_topic_is_run_in_order_with_its_latency() -> None:
    asked: list[tuple[str, int, Collection[str] | None]] = []

    async def retrieve(patient: str, depth: int, restrict: Collection[str] | None) -> list[Hit]:
        asked.append((patient, depth, restrict))
        return [Hit(f"NCT9900000{len(asked)}", 1.0)]

    topics = [Topic(2021, "1", "first"), Topic(2021, "2", "second")]
    run, latencies = await collect(topics, retrieve, 1000, {"NCT99000001"})

    assert run == {"1": ["NCT99000001"], "2": ["NCT99000002"]}
    assert [a[0] for a in asked] == ["first", "second"]
    assert asked[0][1:] == (1000, {"NCT99000001"})
    assert len(latencies) == 2
    assert all(ms >= 0 for ms in latencies)


def test_results_record_scores_cost_corpus_and_commit(workspace: dict[str, Path]) -> None:
    results = _record(workspace, {"1": ["NCT99000001"], "2": []})

    assert results["mean"]["ndcg@10"] == pytest.approx(0.5)
    assert results["per_topic"]["2"]["ndcg@10"] == 0.0
    assert results["corpus"] == {"snapshot": "2021-04-27", "trials": 3}
    assert results["cost_usd_per_patient"] == 0.0
    assert results["latency_ms"]["p95"] >= results["latency_ms"]["p50"]
    assert set(results["commit"]) == {"sha", "dirty"}


def test_committed_results_reproduce(workspace: dict[str, Path]) -> None:
    _record(workspace, {"1": ["NCT99000001"], "2": ["NCT99000003"]})
    _render(workspace)

    assert _check(workspace) == 1


def test_the_check_fails_when_a_run_no_longer_gives_its_scores(workspace: dict[str, Path]) -> None:
    _record(workspace, {"1": ["NCT99000001"], "2": ["NCT99000003"]})
    _render(workspace)
    write_run(trec.run_path("lex", 2021, "full", workspace["runs"]), {"1": ["NCT99000002"]})

    with pytest.raises(CheckFailedError, match="ndcg@10 is"):
        _check(workspace)


def test_the_check_fails_when_only_per_topic_scores_differ(workspace: dict[str, Path]) -> None:
    results = _record(workspace, {"1": ["NCT99000001"], "2": ["NCT99000003"]})
    _render(workspace)
    results["per_topic"]["1"]["judged@10"] = 0.5
    path = trec.results_path("lex", 2021, "full", workspace["results"])
    path.write_text(json.dumps(results), encoding="utf-8")

    with pytest.raises(CheckFailedError, match="per-topic"):
        _check(workspace)


def test_the_check_fails_when_the_configuration_changed_after_the_run(
    workspace: dict[str, Path],
) -> None:
    _record(workspace, {"1": ["NCT99000001"]})
    _render(workspace)
    (workspace["configs"] / "lex.toml").write_text(PG.format(name="lex") + "normalization = 0\n")

    with pytest.raises(CheckFailedError, match="configuration changed"):
        _check(workspace)


def test_the_check_fails_when_the_results_table_is_stale(workspace: dict[str, Path]) -> None:
    _record(workspace, {"1": ["NCT99000001"]})

    with pytest.raises(CheckFailedError, match="stale"):
        _check(workspace)


def test_the_table_separates_years_and_scopes_and_the_summary_keeps_full_corpus_rows(
    workspace: dict[str, Path],
) -> None:
    full = _record(workspace, {"1": ["NCT99000001"], "2": ["NCT99000003"]})
    pooled = {**full, "scope": "judged-pool", "config": "lex"}

    rendered = trec.table([full, pooled])
    summary = trec.summary([full, pooled])

    assert "**2021, full corpus**" in rendered
    assert "**2021, judged pool only**" in rendered
    assert "| `lex` | 1.0000 | 0.1000 |" in rendered
    assert trec.table([]) == "No configuration has been run yet."
    assert [row["metric"] for row in summary] == ["NDCG@10, TREC CT 2021, lex"]
    assert set(summary[0]) == {"metric", "value", "unit", "date", "commit"}


def test_the_check_command_reports_success_and_failure(
    workspace: dict[str, Path], monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name, path in (
        ("RESULTS_DIR", "results"),
        ("RUNS_DIR", "runs"),
        ("CONFIGS_DIR", "configs"),
    ):
        monkeypatch.setattr(trec, name, workspace[path])
    monkeypatch.setattr(trec, "EVALS_DOC", workspace["doc"])
    monkeypatch.setattr(trec, "data_dir", lambda: workspace["data"])
    _record(workspace, {"1": ["NCT99000001"]})

    assert trec.main(["check"]) == 1
    assert "stale" in capsys.readouterr().err
    assert trec.main(["table"]) == 0
    assert trec.main(["check"]) == 0
    assert "1 committed result(s) reproduce" in capsys.readouterr().out
    summary = json.loads((workspace["results"] / "summary.json").read_text(encoding="utf-8"))
    assert summary[0]["unit"] == "ndcg"


def test_running_needs_the_benchmark_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TRIALSIEVE_BENCH_DATABASE_URL", raising=False)
    monkeypatch.setattr(trec, "Settings", lambda: Settings(_env_file=None))

    with pytest.raises(SystemExit):
        trec.main(["run", "lexical-pg", "--year", "2021"])
