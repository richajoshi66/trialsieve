"""Architecture rules for the TrialSieve API, checked from source with ``ast``.

Run from ``apps/api``::

    uv run python scripts/check_architecture.py

Rules
-----
env-only-in-settings     Only ``trialsieve.core.settings`` reads the environment.
feature-isolation        A feature is used through its package root and ``__all__``.
feature-public-api       Every feature package declares ``__all__``.
http-only-in-adapters    Outbound HTTP clients are imported in adapters only.
layering                 ``trialsieve.core`` does not depend on anything else here.
no-relative-imports      Imports are absolute, so the rules above cannot be sidestepped.
no-dynamic-imports       No ``importlib.import_module`` or ``__import__``.
models-through-gateway   Only ``trialsieve.ai`` imports the provider adapters, so
                         every model call passes the gateway (and its recordings).
judgments-stay-in-evaluation
                         The official relevance judgments are read only inside
                         ``trialsieve.benchmark`` (and by the evaluation runner,
                         outside the package). The matching pipeline, the
                         features and the ingest can never see the answers, so a
                         ranking cannot be tuned on them by accident.
scoring-is-pure          The modules that decide a ranking from evidence
                         (``pipeline.fuse`` now, ``pipeline.aggregate`` when the
                         eligibility score exists) import only a few standard
                         modules and each other: no database, model, clock or
                         HTTP, so every ranking rule is a plain unit test.

Each rule has a canary in ``tests/guardrails/canaries``: deliberately bad code
that must keep failing. If a rule stops firing, the test suite goes red.
"""

import ast
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

PACKAGE = "trialsieve"
FEATURES = f"{PACKAGE}.features"
CORE = f"{PACKAGE}.core"
SETTINGS_MODULE = f"{CORE}.settings"
CORE_MAY_NOT_IMPORT = tuple(
    f"{PACKAGE}.{layer}"
    for layer in ("features", "pipeline", "ingest", "benchmark", "ai", "integrations")
)
HTTP_ALLOWED_IN = (f"{PACKAGE}.ai.adapters", f"{PACKAGE}.integrations")
HTTP_CLIENTS = frozenset({"aiohttp", "httpx", "httpx2", "requests", "urllib3"})
ENV_NAMES = frozenset({"environ", "environb", "getenv", "getenvb", "putenv", "unsetenv"})
AI = f"{PACKAGE}.ai"
AI_ADAPTERS = f"{AI}.adapters"
BENCHMARK = f"{PACKAGE}.benchmark"
JUDGMENTS = f"{BENCHMARK}.judgments"
"""The official relevance judgments: the answers the evaluation scores against."""

PURE_MODULES = frozenset({f"{PACKAGE}.pipeline.fuse", f"{PACKAGE}.pipeline.aggregate"})
PURE_MAY_IMPORT = frozenset(
    {"__future__", "collections", "dataclasses", "enum", "functools", "itertools", "math"}
    | {"typing"}
)

PublicApi = Mapping[str, frozenset[str]]


@dataclass(frozen=True, order=True)
class Violation:
    module: str
    line: int
    rule: str
    message: str

    def render(self) -> str:
        return f"{self.module}:{self.line}: [{self.rule}] {self.message}"


def _is_within(module: str, prefix: str) -> bool:
    return module == prefix or module.startswith(f"{prefix}.")


def _feature_of(module: str) -> str | None:
    """``trialsieve.features.match.service`` belongs to feature ``match``."""
    parts = module.split(".")
    if len(parts) >= 3 and ".".join(parts[:2]) == FEATURES:
        return parts[2]
    return None


def _imports(base: str, full: str, target: str) -> bool:
    return _is_within(base, target) or _is_within(full, target)


def _check_import(
    module: str, line: int, base: str, name: str | None, public_api: PublicApi | None
) -> Iterator[Violation]:
    """Check one imported name. ``import a.b`` has ``name=None``; ``from a import b`` has both."""
    top_level = base.split(".")[0]
    full = base if name is None else f"{base}.{name}"

    if module != SETTINGS_MODULE:
        if base == "os" and name in ENV_NAMES:
            yield Violation(
                module,
                line,
                "env-only-in-settings",
                f"imports os.{name}; read configuration through {SETTINGS_MODULE}",
            )
        if top_level == "pydantic_settings":
            yield Violation(
                module,
                line,
                "env-only-in-settings",
                f"settings classes belong in {SETTINGS_MODULE}",
            )

    is_http_client = (
        top_level in HTTP_CLIENTS or _is_within(base, "urllib.request") or full == "urllib.request"
    )
    if is_http_client and not any(_is_within(module, allowed) for allowed in HTTP_ALLOWED_IN):
        yield Violation(
            module,
            line,
            "http-only-in-adapters",
            f"imports {full}; outbound HTTP belongs in {' or '.join(HTTP_ALLOWED_IN)}",
        )

    if _is_within(module, CORE) and any(
        _imports(base, full, forbidden) for forbidden in CORE_MAY_NOT_IMPORT
    ):
        yield Violation(module, line, "layering", f"{CORE} must not import {full}")

    if _imports(base, full, AI_ADAPTERS) and not _is_within(module, AI):
        yield Violation(
            module,
            line,
            "models-through-gateway",
            f"imports {full}; call models through {AI}.ModelGateway, not an adapter",
        )

    if _imports(base, full, JUDGMENTS) and not _is_within(module, BENCHMARK):
        yield Violation(
            module,
            line,
            "judgments-stay-in-evaluation",
            f"imports {full}; the relevance judgments are the answers, and only the "
            "evaluation may read them",
        )

    if module in PURE_MODULES and top_level not in PURE_MAY_IMPORT and base not in PURE_MODULES:
        yield Violation(
            module,
            line,
            "scoring-is-pure",
            f"imports {full}; a ranking rule takes everything it needs as arguments",
        )

    target = _feature_of(base)
    if target is not None and target != _feature_of(module):
        feature_root = f"{FEATURES}.{target}"
        if base != feature_root:
            yield Violation(
                module,
                line,
                "feature-isolation",
                f"imports {full}; use the public API of {feature_root}",
            )
        elif (
            name is not None
            and public_api is not None
            and target in public_api
            and name not in public_api[target]
        ):
            yield Violation(
                module,
                line,
                "feature-isolation",
                f"{name} is not in {feature_root}.__all__",
            )


def _is_dynamic_import(func: ast.expr) -> bool:
    if isinstance(func, ast.Name):
        return func.id in {"__import__", "import_module"}
    return isinstance(func, ast.Attribute) and func.attr == "import_module"


def check_source(
    module: str, source: str, *, public_api: PublicApi | None = None
) -> list[Violation]:
    """Check one module's source. ``module`` is its dotted name."""
    tree = ast.parse(source)
    os_aliases = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
        if alias.name == "os"
    }

    found: list[Violation] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.extend(_check_import(module, node.lineno, alias.name, None, public_api))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                found.append(
                    Violation(module, node.lineno, "no-relative-imports", "use an absolute import")
                )
                continue
            for alias in node.names:
                found.extend(
                    _check_import(module, node.lineno, node.module or "", alias.name, public_api)
                )
        elif isinstance(node, ast.Attribute):
            if (
                module != SETTINGS_MODULE
                and node.attr in ENV_NAMES
                and isinstance(node.value, ast.Name)
                and node.value.id in os_aliases
            ):
                found.append(
                    Violation(
                        module,
                        node.lineno,
                        "env-only-in-settings",
                        f"reads os.{node.attr}; read configuration through {SETTINGS_MODULE}",
                    )
                )
        elif isinstance(node, ast.Call) and _is_dynamic_import(node.func):
            found.append(
                Violation(
                    module,
                    node.lineno,
                    "no-dynamic-imports",
                    "dynamic imports hide dependencies from this checker",
                )
            )
    return sorted(set(found))


def module_name(path: Path, src_root: Path) -> str:
    parts = list(path.relative_to(src_root).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def declared_all(source: str) -> frozenset[str] | None:
    """The names in a module's literal ``__all__``, or ``None`` if it has none."""
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        names_all = any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets)
        if names_all and isinstance(value, ast.List | ast.Tuple):
            return frozenset(
                element.value
                for element in value.elts
                if isinstance(element, ast.Constant) and isinstance(element.value, str)
            )
    return None


def check_tree(src_root: Path) -> list[Violation]:
    """Check every module of the package under ``src_root``."""
    package_root = src_root / PACKAGE
    found: list[Violation] = []

    public_api: dict[str, frozenset[str]] = {}
    for init in sorted((package_root / "features").glob("*/__init__.py")):
        feature = init.parent.name
        names = declared_all(init.read_text(encoding="utf-8"))
        if names is None:
            found.append(
                Violation(
                    f"{FEATURES}.{feature}",
                    1,
                    "feature-public-api",
                    "declare __all__ in the feature's __init__.py",
                )
            )
        else:
            public_api[feature] = names

    for path in sorted(package_root.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        found.extend(check_source(module_name(path, src_root), source, public_api=public_api))
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    src_root = Path(args[0]) if args else Path(__file__).resolve().parents[1] / "src"

    violations = check_tree(src_root)
    for violation in violations:
        print(violation.render())

    modules = sum(1 for _ in (src_root / PACKAGE).rglob("*.py"))
    if violations:
        print(f"architecture: {len(violations)} violation(s) in {modules} modules", file=sys.stderr)
        return 1
    print(f"architecture: {modules} modules checked, no violations")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
