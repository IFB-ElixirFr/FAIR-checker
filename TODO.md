# TODO

Lightweight work tracker for FAIR-Checker. Full designs live in `docs/superpowers/specs/`, implementation plans in `docs/superpowers/plans/`.

---

## ⚙️ Unify DataCite & Biosample profiles into Profile/ProfileFactory (Option 2 — class hierarchy)

**Design:** [2026-12-11-unify-static-profiles-design.md](docs/superpowers/specs/2026-12-11-unify-static-profiles-design.md) — status: awaiting approval
**Branch:** `BioSamplesProfile` · **Added:** 2026-12-11

### Before starting

- [ ] Approve the design spec — in particular the two decisions marked "my calls" (preserve the scoring divergence; BNode expansion ENA53-only)

### Implementation (test-first per AGENTS.md §5)

- [ ] `profiles/Profile.py`: turn `Profile` into an ABC — shared fields (`optional_props`, `expand_bnodes`), shared `validate_shape()` (4-tuple) and `validate_graph()` pipeline
- [ ] `profiles/Profile.py`: hooks — `gen_shacl_shape()` (abstract), `extract_results()` (default: unfiltered, path-based), `completeness_score()` (abstract)
- [ ] New `profiles/BioschemasProfile.py`: move today's `Profile` behaviour verbatim (versioning fields, `alternativePath` template, `match_sub_kgs_from_profile`, `compute_similarity`/`compute_loose_similarity`, filtered `extract_results` override)
- [ ] `profiles/DataciteProfile.py`: `class DataciteProfile(Profile)` — direct-path template in `gen_shacl_shape()`, proportional `completeness_score`; delete module-level `validate_shape`/`validate_md`
- [ ] `profiles/BiosampleProfile.py`: `class BiosampleProfile(Profile)` — `qualifiedValueShape` template, `expand_bnodes=True`, `extract_results` override labelling via `sc:name`, zero-on-error scoring; delete module-level functions
- [ ] `profiles/ProfileFactory.py`: instantiate `BioschemasProfile` (3 creator sites); update the 4-tuple unpack sites (~443, ~494, ~526) and `compute_similarity` internals; add `STATIC_PROFILES` + `create_static_profile()`
- [ ] `app.py`: replace imports at lines 61–62 with `STATIC_PROFILES`; `evaluate_datacite_profile` / `evaluate_ena53_profile` become thin delegates — Socket.IO event names and payloads unchanged
- [ ] Tests: update imports in `test_datacite_profile.py` / `test_ena53_profile.py` (assertions unchanged); `test_profile_reco.py` lines 53/101 `Profile(...)` → `BioschemasProfile(...)`
- [ ] New tests: factory registration/isinstance; tier mapping (Info/Warning/Violation); scoring policies (ENA53 zero-on-error vs DataCite proportional); `validate_graph` pipeline
- [ ] Audit-only (expected to pass untouched): `test_profile_import.py`, `test_validate_bioschemas.py`, `test_valid_bioschemas_live_deploys.py`, legacy `cli.py`

### Quality gates (AGENTS.md §3)

- [ ] `./launch_code_formatting.sh` (black check) and `./launch_code_quality_check.sh` (flake8 gate)
- [ ] `poetry run pytest tests/test_datacite_profile.py tests/test_ena53_profile.py tests/test_profile_reco.py -x`, then `./launch_test.sh` — report actual output

### Same-PR follow-up

- [ ] `ARCHITECTURE.md` § Metadata profile evaluation: `«module»` boxes → class boxes with `Profile <|-- DataciteProfile : extends` / `Profile <|-- BiosampleProfile : extends` + factory instantiation edges; remove the duplication note
- [ ] PR targeting `master` (must pass *Code formatting*, *Code quality*, *Unit testing*)

### Out of scope (see spec)

`profiles/bioschemas_shape_gen.py` (legacy), BioDiv plugin integration and biodiversity-specific SHACL checks, remote fetching/versioning of static specs, UI changes, unifying the DataCite/ENA53 scoring policies.

---

## 🔧 Plugin subsystem gaps

Found during the 2026-12-11 architecture documentation work — context in `ARCHITECTURE.md` § 🔌 Plugin architecture. Small independent fixes; each needs a regression/failure-case test per AGENTS.md §5.

- [ ] **Reconcile `modules/plugin/schema.json` with `PluginLoader`.** Per-metric entries declare `recommandations` (sic — 12 occurrences) while `plugins/*.yaml` and `Metric.from_plugin_file_data` use `recommendations`; the `tag` property is not declared per metric although the YAMLs carry it and the loader requires it. Top-level `required` lists `depends_on` (never parsed — `Plugin.depends_on` is always `[]`) but omits `api_route`, `metrics` and `resource_examples`, which `PluginLoader` accesses unconditionally. Net effect: a plugin can pass validation and then crash the loader with a `KeyError` (`sys.exit(1)` at startup).
- [ ] **Harden the schema — only after the renames.** Adding `additionalProperties: false` at the per-metric level today would reject every plugin (both mismatches above). Once fixed, add a regression test validating all `plugins/*.yaml` against the hardened schema.
- [ ] **Decide the fate of `depends_on` and `api_route`.** Either parse and enforce `depends_on` (e.g. minimum FAIR-Checker version at load) or drop it from the schema; `api_route` is parsed and serialized (`Plugin.to_json`) but has no consumer in `app.py` — give it a role (per-plugin API routes?) or remove it.
- [ ] **Implement the validator TODO stubs** in `modules/plugin/validator.py`: `verify_plugin_mendatory_unique_values` (uniqueness of `name`/`api_route` across plugins — collisions are currently undetected) and `verify_plugin_values` (both are `pass`).
