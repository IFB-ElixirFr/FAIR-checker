# AGENTS.md

Guidance for AI coding agents (and humans) working on **FAIR-Checker**, a Flask web
application and REST API that assesses the FAIRness of web resources by extracting
their embedded / negotiated metadata (RDF) and evaluating FAIR metrics on it.

> Keep this file short and factual. If a rule here contradicts the code or CI,
> the CI wins: fix this file in the same PR.

## 1. Project structure

```
app.py              Flask app, Flask-RESTX API (/api/check, /api/inspect), Socket.IO handlers, HTML routes
cli.py              Legacy command-line tool (not maintained, see README)
config.py           Config classes (Development / Production / Testing), read from env vars and .env
metrics/            FAIR metric implementations and the data-retrieval layer
  AbstractFAIRMetrics.py   Base class: strong_evaluate() / weak_evaluate() + caching + error handling
  <PRINCIPLE>_Impl.py      One class per metric (F1A, F1B, F2A, F2B, A11, A12, I1, I2, I3, R11, R12, R13, ...)
  FAIRMetricsFactory.py    Registry/factory of metric implementations
  WebResource.py           Fetches a URL and builds its RDF graph (content negotiation, signposting,
                           JSON-LD / RDFa / microdata via extruct, Playwright for JS-rendered pages)
  Evaluation.py            Result object of a metric (score, reason, recommendations, logs)
  recommendation.py        Text of recommendations shown to users
  util.py                  Shared helpers, disk cache (diskcache), vocabulary/ontology lookups
  sparql_thread_safety.py  Helpers for running rdflib SPARQL queries safely from threads
profiles/           Metadata profiles (Bioschemas, DataCite, ENA53, Biosample) and SHACL shape generation
templates/          Jinja2 templates (HTML pages, metric cards, reports)
static/             CSS / JS / images / data dumps (bulma comes from node_modules)
docs/               Sphinx user documentation (served by the app at /docs)
tests/              pytest suite; tests/fixtures/ holds offline fixtures
notebooks/, experiments/   Research notebooks and datasets. NOT production code, excluded from lint
```

Legacy / do-not-extend: `metrics/WebResource_old.py`, `cli.py`, `index.orig.html`,
`*_fm.py` metric variants (FAIRMetrics-API based). Do not add features there.

Never commit (see `.gitignore`): `.env`, `poetry.lock`, `cache_dir/`, `test_cache/`,
MongoDB data (`data/`, `data_v8/`, `journal/`, `*.wt`), `htmlcov/`, `.coverage`, logs,
`static/data/identifiers.org.dump.json`. Do not commit secrets or API keys.

## 2. Environment and dependencies (Poetry)

Dependencies are managed with **Poetry** (`pyproject.toml`, `package-mode = false`).
`poetry.lock` is **not tracked**: CI resolves from `pyproject.toml` on each run.

```bash
poetry install                                  # app + dev dependencies
poetry install --with docs                      # + Sphinx
poetry run playwright install chromium          # required by WebResource
poetry add <pkg>                                # runtime dependency
poetry add --group dev <pkg>                    # dev-only dependency
```

- Always run tools through `poetry run ...` (never `pip install` into the project env).
- Python: `requires-python = ">=3.9,<4.0"`; CI and production use **3.12**, README suggests 3.11 for dev.
  Write code that works on 3.9 (no `match`, no `X | Y` type unions at runtime; use `Optional[X]`).
- Pin or bound new dependencies like the existing ones (`>=x,<y` or `==`), and justify
  each new dependency in the PR description.
- Runtime services: **MongoDB** on `localhost:27017` (tests and app), and a Chromium
  browser for Playwright.
- Configuration comes from environment variables / `.env` (copy `.env.sample`):
  `SERVER_IP`, `BIOPORTAL_APIKEY`, `GITHUB_TOKEN`, `FLASK_ENV`. Read them only in
  `config.py`; do not scatter `os.environ` calls through the code.

## 3. Common commands

| Task | Command |
|------|---------|
| Run the app (dev) | `poetry run python app.py --web` → http://localhost:5000 |
| Run the app (gunicorn, dev) | `./launch_dev.sh` |
| Format | `poetry run black .` |
| Check formatting (CI) | `./launch_code_formatting.sh` (`black . --check --diff`) |
| Lint (CI gate + advisory) | `./launch_code_quality_check.sh` |
| Tests with coverage (CI) | `./launch_test.sh` |
| One test file / test | `poetry run pytest tests/test_F.py -k name -x` |
| Build docs | `poetry run sphinx-build -b html docs docs/_build/html` |

Before declaring a task done, run **format check, lint gate and the relevant tests**
and report their actual output. Do not claim success on unverified code.

## 4. Code formatting and style

- **Formatter: Black**, default settings (88 columns). CI pins `black==26.5.1`
  (`.github/workflows/code-formatting.yml`); use the same version locally to avoid
  spurious diffs. Notebooks are formatted separately and are not a reason to reformat code.
- **Linter: flake8.** The CI *gate* fails on: `E9,F63,F7,F82,E262,F841,E265,E266,E712,E713,F401,F403,F405,F811`
  (syntax errors, undefined names, unused imports/variables, `== True/None` comparisons,
  star imports, redefinitions, comment-style issues). The remaining rules
  (complexity ≤ 10, line length 127) are advisory: do not make them worse.
- No unused imports or variables; no `from x import *`; comments start with `# `.
- Naming: `snake_case` for functions/variables/modules, `PascalCase` for classes.
  Existing metric modules follow `<TAG>_Impl.py` / `class <TAG>_Impl`: keep that
  convention for new metrics; do not rename existing files without a migration reason.
- Add type hints to new or modified public functions (`typing.Optional`, `List`, ...).
  Do not mass-annotate unrelated code.
- Logging: `logger = logging.getLogger(__name__)` at module level and `logger.info/debug/...`
  (use f-strings for the message, as in the rest of the codebase; pylint `W1203` is disabled
  for this reason). **No `print()`** in library code. Use `logger.exception` when swallowing an exception.
- Keep diffs focused: no drive-by reformatting, renames or dead-code removal in a feature PR.
  Do not leave commented-out code in new changes.
- Docstrings: short, imperative, explain *why* when not obvious. Public behaviour changes
  that users see must be reflected in `docs/` and, if relevant, `README.md`.

## 5. Testing

- Framework: **pytest** (runner) with mostly `unittest.TestCase` classes. Tests live in `tests/`
  and are named `test_*.py` (`testpaths = ["tests"]`). `metrics/test_metric.py` is *not* a test module.
- CI (`.github/workflows/tests.yml`) runs on Python 3.12 with a MongoDB container and Playwright
  Chromium: `coverage run -m pytest tests` then `coverage report -m`.
- **Every bug fix gets a regression test; every new feature gets tests** covering the nominal
  case and at least one failure case (unreachable URL, empty graph, malformed metadata).
- Prefer **deterministic, offline tests**: use `tests/fixtures/` (saved HTML, JSON-LD, Turtle)
  and mock `requests` / Playwright / SPARQL endpoints. Network-dependent tests are flaky in CI
  and are being phased out.
- Tests that need secrets or are slow must be skipped explicitly with a reason, e.g.
  `@unittest.skip("Needs BioPortal API key")`. Never silently delete or weaken an
  assertion to make a test pass, and do not add new tests that hit live third-party services
  (bio.tools, BioPortal, Wikidata, ...) without a skip or a mock.
- Tests must not write outside temporary locations. `tests/cache_dir`, `tests/test_cache` and
  `tests/out.txt` are git-ignored scratch space.
- Test the behaviour (score, reason, recommendation, resulting triples), not implementation details.

## 6. Design patterns and architecture conventions

- **Template Method + Strategy for metrics.** Each FAIR metric subclasses `AbstractFAIRMetrics`
  and implements `strong_evaluate()` (full score) and `weak_evaluate()` (partial score).
  `evaluate()` in the base class owns orchestration: caching, timing, and error handling
  (a failure returns an `Evaluation` with score 0 and a reason; it never raises or returns `None`).
  Do not override `evaluate()`; put metric logic in the two hooks.
- **Factory/registry.** New metrics must be registered in `FAIRMetricsFactory` (and given a
  recommendation entry in `metrics/recommendation.py`), otherwise the API and UI will not see them.
- **Evaluation is the single result object.** Metrics report through `Evaluation`
  (`set_score`, `set_reason`, `log_info`, ...). Do not return ad-hoc dicts or strings.
- **`WebResource` is the only place that fetches and parses remote resources.** Metrics receive a
  `WebResource` and query its RDF graph (rdflib); they must not perform their own HTTP calls to
  the evaluated URL. Calls to external registries (OLS, LOV, BioPortal, identifiers.org) go
  through helpers in `metrics/util.py`.
- **Metadata is RDF.** Use rdflib graphs and SPARQL. Reuse `COMMON_SPARQL_PREFIX` from
  `AbstractFAIRMetrics`. Handle both `http://schema.org/` and `https://schema.org/` namespaces.
  rdflib graphs are not thread-safe for concurrent queries: use `metrics/sparql_thread_safety.py`.
- **Profiles** (`profiles/`) follow the `Profile` / `ProfileFactory` split: add a profile class
  plus its registration in the factory rather than branching on profile names elsewhere.
- **Caching.** Use the shared `diskcache` (`get_disk_cache()`) with an explicit TTL, and
  Flask-Caching for app-level data. Never cache failures. Cache keys include the metric tag
  and the URL.
- **Web layer.** `app.py` is large; keep route handlers thin and put logic in `metrics/` or
  `profiles/`. REST endpoints are declared with Flask-RESTX namespaces and must be documented
  for Swagger (`/swagger`). Long-running evaluations are streamed to the browser over Socket.IO.
  Don't block the event loop (the app runs with eventlet workers).
- **Robustness at the boundary.** Everything fetched from the web is untrusted and often
  malformed: use timeouts on every request, validate URLs (`validators`), catch specific
  exceptions, and surface a user-readable reason instead of a stack trace.
- **Exceptions.** Domain errors live in `metrics/FairCheckerExceptions.py`; add new ones there.
- **Configuration over constants.** TTLs, API URLs and keys belong in `config.py`.
- **Security.** Never log API keys or tokens; do not interpolate user input into SPARQL or
  shell commands; escape user-provided values rendered in templates (keep Jinja autoescape on).

## 7. Object-oriented design and Python patterns

Section 6 describes the patterns already in place. This section says how to extend them.
Use a pattern only when it removes duplication or coupling that exists today; a plain function,
dict or dataclass is often enough.

### Separation of concerns

Dependencies point downwards; a lower layer never imports a higher one.

| Layer | Lives in | Keep out of it |
|-------|----------|----------------|
| Presentation | `app.py`, `templates/`, `static/` | metric or RDF logic |
| Evaluation | `metrics/*_Impl.py`, `Evaluation.py` | Flask / Socket.IO, fetching the target URL |
| Data acquisition | `metrics/WebResource.py` | scoring |
| Profiles | `profiles/` | web-layer concerns |
| Infrastructure | `config.py`, cache and registry helpers in `metrics/util.py` | domain rules |

- `app.py` and `metrics/util.py` are already too big: do not grow them. Put new groups of helpers in a focused module.
- Keep I/O at the edges. Pure functions on a graph or data are easy to test; wrap network and database calls in thin, mockable functions.

### Classes and inheritance

- **One responsibility per class:** a metric scores one principle, `WebResource` acquires data, `Evaluation` carries results.
- **Extend, don't branch:** add a metric or profile by adding a class and registering it, not with `if tag == "X"` in existing code.
- **Respect the base contract:** metrics are built as `Impl(web_resource=None)` and `strong_evaluate()` / `weak_evaluate()` always return an `Evaluation`.
- **Inject dependencies:** pass what a function needs (a graph, a URL, an HTTP session, a cache) rather than the whole `WebResource` or `app`, so tests can replace it.
- **Composition over inheritance:** inherit only for a real "is-a" with a shared contract (metrics). Never copy-paste a metric to tweak it; extract the shared part.
- Prefer `@dataclass` over ad-hoc dicts and tuples, `abc.ABC` for contracts, and `enum.Enum` for closed sets of values.
- No new module-level mutable state or singletons; create objects once in `app.py` and pass them in.

### Patterns

| Pattern | Status | Guidance |
|---------|--------|----------|
| Template Method | In use (`AbstractFAIRMetrics.evaluate()`) | Keep the skeleton in the base class. |
| Factory / Registry | In use (`FAIRMetricsFactory`, `ProfileFactory`) | Register new implementations there. |
| Strategy | Implicit (formats, profiles) | Replace `if/elif` chains with a mapping to callables or classes. |
| Observer | Not used in the domain | Metrics must not call `emit()`. For progress or logs, expose a callback the web layer subscribes to and forwards over Socket.IO. |
| Adapter | Partly (`WebResource`, registry helpers) | Wrap each external service (OLS, LOV, BioPortal, Wikidata, MongoDB) behind one small interface that can be mocked. |
| Decorator | In use (caching, routes) | Use it for cross-cutting concerns (caching, timing, retries), with `functools.wraps`. |

Avoid: god modules, circular imports, logic in templates or route handlers, long `isinstance` chains
instead of polymorphism, and helper classes that only wrap static methods.

### Pythonic idioms

- Use context managers for resources (`with open(...)`, `with sync_playwright() as p`).
- Use comprehensions and generators, `pathlib`, and `urllib.parse` rather than hand-rolled string handling.
- Prefer early returns over deep nesting and keep functions small (advisory flake8 complexity limit is 10).

## 8. Workflow for agents

1. Read the relevant module and its tests before changing anything; follow existing patterns.
2. Make the smallest change that solves the task; avoid unrelated refactors.
3. Add/adjust tests, then run `black`, the flake8 gate and the targeted tests.
4. Never run destructive or outward-facing commands (force-push, deleting data directories,
   dropping the MongoDB database, deploying) without explicit user approval.
5. Do not modify `profiles/*.json`, `static/data/*.json` or other generated data by hand;
   regenerate them with the existing scripts and say so in the PR.
6. Commits are made by the human maintainer: agents must never commit or push
   (see section 9). When a human explicitly asks for a commit, use imperative,
   scoped messages (`fix: ...`, `refactor: ...`, `ci-updated: ...` as in the
   history). PRs target `master` and must pass the *Code formatting*,
   *Code quality* and *Unit testing* workflows.

## 9. Git policy: NO commits, NO pushes — ever

> Imported verbatim from `AGENT.md` (commit `31a81d72` on `origin/BioSamplesProfile`).
> This section takes precedence over any conflicting guidance elsewhere in this file.

**Agents (OpenCode, Claude, Copilot, or any other AI tool) must NEVER:**

- Run `git commit` (or any command that creates a commit, including
  `git commit --amend`, `git commit --allow-empty`, or committing via
  plumbing commands like `git commit-tree`).
- Run `git push` (including `git push --force`, pushing tags, or pushing
  any ref).
- Run commands that rewrite history (`git rebase`, `git reset --hard`,
  `git checkout -- <file>` that discards work, `git restore --source`,
  `git filter-branch`, etc.) without explicit, per-instance instruction
  from the human user.

**Agents MAY:**

- Read the repository state: `git status`, `git log`, `git diff`,
  `git show`, `git ls-files`, `git blame`, etc.
- Stage changes with `git add` only when the user explicitly asks for it.
- Create commits or pushes **only** when the human user explicitly asks
  for that specific action in that specific instance (e.g. "commit this
  for me"). A general request like "apply the plan" does NOT include
  committing.

### Consequences of violating this policy

All work produced by an agent must be left in the **working tree**
(uncommitted) so the human author can review, test, and commit it
themselves. If an agent is unsure whether an action counts as a commit
or push, it must ask the user first and default to doing nothing.

### Summary

> Agent output = uncommitted changes in the working tree.
> Commits and pushes are reserved for the human maintainer.
