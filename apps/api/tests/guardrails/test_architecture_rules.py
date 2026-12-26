"""The architecture rules hold, and each rule can still catch a violation.

A canary is a file of deliberately bad code in ``canaries/``. Its header says
which module it pretends to be and which rule must reject it::

    # canary-module: trialsieve.features.match.service
    # canary-rule: feature-isolation
    # canary-public-api: trials=router        (optional)

If a rule is weakened or deleted, its canary stops failing and this suite goes red.
"""

from pathlib import Path

import pytest
from check_architecture import Violation, check_source, check_tree, declared_all, main

API_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = API_ROOT / "src"
CANARIES = sorted((Path(__file__).parent / "canaries").glob("*.py"))
ALL_RULES = {
    "env-only-in-settings",
    "feature-isolation",
    "http-only-in-adapters",
    "layering",
    "no-relative-imports",
    "no-dynamic-imports",
    "models-through-gateway",
    "judgments-stay-in-evaluation",
    "scoring-is-pure",
}


def _header(source: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    for line in source.splitlines():
        if not line.startswith("# canary-"):
            break
        key, _, value = line.removeprefix("# canary-").partition(":")
        fields[key.strip()] = value.strip()
    return fields


def _public_api(spec: str | None) -> dict[str, frozenset[str]] | None:
    if spec is None:
        return None
    feature, _, names = spec.partition("=")
    return {feature: frozenset(names.split(","))}


def _rules(violations: list[Violation]) -> set[str]:
    return {violation.rule for violation in violations}


def test_the_codebase_has_no_violations() -> None:
    assert check_tree(SRC_ROOT) == []


def test_the_command_line_check_passes_on_the_codebase(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(SRC_ROOT)]) == 0
    assert "no violations" in capsys.readouterr().out


@pytest.mark.parametrize("canary", CANARIES, ids=lambda path: path.stem)
def test_each_canary_is_rejected_by_its_rule(canary: Path) -> None:
    source = canary.read_text(encoding="utf-8")
    header = _header(source)

    violations = check_source(
        header["module"], source, public_api=_public_api(header.get("public-api"))
    )

    assert header["rule"] in _rules(violations), f"{canary.name} was not rejected"


def test_every_rule_has_a_canary() -> None:
    covered = {_header(path.read_text(encoding="utf-8"))["rule"] for path in CANARIES}

    assert covered == ALL_RULES


def test_the_command_line_check_fails_on_a_bad_tree(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    feature = tmp_path / "trialsieve" / "features" / "trials"
    feature.mkdir(parents=True)
    (feature / "__init__.py").write_text("", encoding="utf-8")
    (feature / "service.py").write_text("import os\nKEY = os.environ['KEY']\n", encoding="utf-8")

    assert main([str(tmp_path)]) == 1

    output = capsys.readouterr()
    assert "[feature-public-api]" in output.out
    assert "trialsieve.features.trials.service:2: [env-only-in-settings]" in output.out
    assert "2 violation(s)" in output.err


@pytest.mark.parametrize(
    ("module", "source"),
    [
        pytest.param(
            "trialsieve.core.settings",
            "import os\nfrom pydantic_settings import BaseSettings\nHOME = os.environ['HOME']\n",
            id="settings-may-read-the-environment",
        ),
        pytest.param(
            "trialsieve.features.match.service",
            "from trialsieve.features.match.repository import RunRepository\n",
            id="a-feature-may-import-its-own-internals",
        ),
        pytest.param(
            "trialsieve.features.match.service",
            "from trialsieve.features.trials import router\n",
            id="a-public-name-of-another-feature",
        ),
        pytest.param(
            "trialsieve.ai.adapters.gemini",
            "import httpx\n",
            id="adapters-may-use-an-http-client",
        ),
        pytest.param(
            "trialsieve.integrations.ctgov",
            "import httpx\n",
            id="the-registry-client-may-use-an-http-client",
        ),
        pytest.param(
            "trialsieve.features.match.service",
            "import os\nSEPARATOR = os.sep\n",
            id="os-is-fine-when-it-is-not-the-environment",
        ),
        pytest.param(
            "trialsieve.ai",
            "from trialsieve.ai.adapters.gemini import GeminiAdapter\n",
            id="the-ai-package-wires-its-adapters",
        ),
        pytest.param(
            "trialsieve.benchmark.metrics",
            "from trialsieve.benchmark.judgments import load_judgments\n",
            id="the-benchmark-may-read-the-judgments",
        ),
        pytest.param(
            "trialsieve.pipeline.lexical",
            "from trialsieve.benchmark.topics import Topic\n",
            id="the-pipeline-may-read-the-topics-it-is-asked",
        ),
        pytest.param(
            "trialsieve.pipeline.fuse",
            "from collections.abc import Sequence\nfrom dataclasses import dataclass\n",
            id="fusion-may-use-standard-value-types",
        ),
        pytest.param(
            "trialsieve.pipeline.aggregate",
            "import math\nfrom trialsieve.pipeline.fuse import Fused\n",
            id="the-scoring-modules-may-import-each-other",
        ),
        pytest.param(
            "trialsieve.main",
            "from trialsieve.core.errors import AppError\nfrom trialsieve import features\n",
            id="the-application-root-may-import-core-and-features",
        ),
    ],
)
def test_allowed_code_is_not_flagged(module: str, source: str) -> None:
    public_api = {"trials": frozenset({"router"})}

    assert check_source(module, source, public_api=public_api) == []


def test_declared_all_reads_a_literal_list_or_tuple() -> None:
    assert declared_all('__all__ = ["router", "Health"]\n') == frozenset({"router", "Health"})
    assert declared_all('__all__: tuple[str, ...] = ("router",)\n') == frozenset({"router"})
    assert declared_all("router = None\n") is None
