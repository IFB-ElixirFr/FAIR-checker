# FAIRChecker architecture diagrams

_Design views of FAIR-Checker — the Flask application and REST API that assesses the FAIRness of web resources. Diagrams verified against the code on `master` (25d7942f), December 2026._

---

## 📋 Overview

Five views of the system, each answering one question:

| View                                                    | Question it answers                       | Audience               |
| ------------------------------------------------------- | ----------------------------------------- | ---------------------- |
| [Component view](#-component-view)                      | What are the parts, and how do they depend on each other? | New developers, reviewers |
| [Class contract](#-metrics-framework-class-contract)    | What contract must a metric fulfill?      | Metric contributors    |
| [Plugin architecture](#-plugin-architecture) | How are community plugins specified, validated, registered? | Plugin / community contributors |
| [Profile evaluation](#-metadata-profile-evaluation)     | How is metadata validated against community profiles? | Contributors working on `profiles/` |
| [Collaboration workflow](#-biodiv-fc-collaboration-workflow) | How do community contributions reach production? | Consortium / project readers |

Both diagrams are drawn at **one level above the code**: adding a new metric must not require redrawing them. The acceptance test for the abstraction level:

> 📌 A new developer can answer, from these diagrams alone: *"Where do I add a metric, and what happens between a URL entering the system and an `Evaluation` coming out?"*

The layering rules these diagrams visualize are defined in [AGENTS.md](AGENTS.md) (§6–7); when the code and these diagrams disagree, the code wins — fix the diagram in the same PR.

---

## 🌐 Component view

One box per runtime component, one subgraph per layer, dependencies pointing downward. Clients reach the system through the web layer (HTML UI over Socket.IO, machine access over Flask-RESTX); the web layer drives the evaluation engine, which queries the acquisition component and reports results through `Evaluation` objects. Community plugins (`modules/plugin/`, specs in `plugins/*.yaml`) are validated at startup — hard-fail: an invalid plugin blocks boot — and feed per-plugin metric registries into the engine (see [Plugin architecture](#-plugin-architecture)). Nodes with an asymmetric shape are outside the system boundary.

```mermaid
flowchart TB
    accTitle: FAIRChecker Component Architecture
    accDescr: Layered component view of FAIRChecker. Clients reach the web layer, which drives the metrics evaluation engine customised at startup by community plugins; metrics query the WebResource acquisition component and report results through Evaluation objects persisted to MongoDB.

    subgraph clients ["👤 Clients"]
        browser["👤 Researcher browser"]
        api_client[">🔌 API client"]
    end

    subgraph web ["🖥️ Web layer — app.py"]
        routes["Flask routes + templates"]
        restx["Flask-RESTX /api/check /api/inspect"]
        socketio["Socket.IO event handlers"]
    end

    subgraph engine ["⚙️ Evaluation engine — metrics/"]
        factory["FAIRMetricsFactory registry"]
        metric_impls["16 metric *_Impl classes"]
        eval_obj["Evaluation result objects"]
        reco["recommendation.py texts"]
    end

    subgraph plugins ["🔌 Community plugins — modules/plugin/"]
        plugin_loader["PluginLoader + PluginValidator"]
        plugin_specs["plugins/*.yaml specs"]
    end

    subgraph profile_layer ["📋 Profiles — profiles/"]
        profile_factory["ProfileFactory"]
        profile_impls["DataCite, Biosample, ENA53"]
    end

    subgraph acquisition ["📥 Acquisition — WebResource.py"]
        web_resource["WebResource fetch + parse"]
        extruct["extruct JSON-LD, RDFa, microdata"]
        playwright["Chromium via Playwright"]
    end

    subgraph infra ["💾 Infrastructure"]
        config["config.py settings"]
        diskcache[("diskcache scores + graphs")]
        mongo[("MongoDB results store")]
        util["util.py registry helpers"]
    end

    target_url[">🎯 Target URL under test"]
    registries[">🔗 OLS, LOV, BioPortal, Wikidata"]

    browser --> routes
    browser <--> socketio
    api_client --> restx
    restx --> factory
    socketio --> factory
    socketio --> profile_factory
    profile_factory --> profile_impls
    factory --> metric_impls
    metric_impls --> eval_obj
    metric_impls --> reco
    metric_impls --> web_resource
    metric_impls --> diskcache
    metric_impls --> util
    web_resource --> extruct
    web_resource --> playwright
    web_resource --> target_url
    web_resource --> diskcache
    util --> registries
    eval_obj --> mongo
    web --> config
    web --> plugin_loader : loads at startup
    plugin_loader --> plugin_specs : reads + validates
    plugin_loader --> factory : plugin metric overrides

    classDef web_layer fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    classDef engine fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#3b0764
    classDef acquisition fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12
    classDef infra fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937

    class routes,restx,socketio web_layer
    class factory,metric_impls,eval_obj,reco,profile_factory,profile_impls,plugin_loader,plugin_specs engine
    class web_resource,extruct,playwright acquisition
    class config,diskcache,mongo,util infra
```

Reading notes:

- **16 metric classes** is the current count (`F1A`/`F1B`, `F2A`/`F2B`, `A11`/`A12`, `I1`/`I1A`/`I1B`, `I2`/`I2A`/`I2B`, `I3`, `R11`–`R13`); the factory's default FC set is 12 of them (`get_FC_impl`). The legacy `*_fm.py` (FAIR-Metrics-API) variants are excluded on purpose.
- **Two cache layers**, both real: `AbstractFAIRMetrics.evaluate()` caches metric **scores** in diskcache (TTL 60 s, key = principle tag + URL), and `WebResource` caches the fetched **RDF graph** per URL. Failures are never cached.
- **Profiles** are reached from the Socket.IO handlers for metadata-shape validation (DataCite, ENA53/Biosample), which is why that subgraph hangs off the web layer rather than the engine.
- Deliberately omitted: `cli.py`, `WebResource_old.py`, `index.orig.html` — legacy, do-not-extend modules.

---

## 📊 Metrics framework class contract

The static contract every metric shares, scoped to the framework plus **one representative implementation** (`F1A_Impl`) — not all 16. This is the part of the design that must stay stable: the template method lives in the base class, extension points are the two hooks, and the factory is the only registration point.

```mermaid
classDiagram
    accTitle: FAIRChecker Metrics Framework Classes
    accDescr: Class diagram of the evaluation framework. AbstractFAIRMetrics owns the template-method evaluate() with strong and weak hooks; concrete metric classes extend it, FAIRMetricsFactory instantiates them, and each run produces an Evaluation built on a shared WebResource.

    class AbstractFAIRMetrics {
        <<abstract>>
        +web_resource: WebResource
        +evaluation: Optional~Evaluation~
        +evaluate() Evaluation
        +require_web_resource() WebResource
        +get_evaluation() Evaluation
        +strong_evaluate() Evaluation
        +weak_evaluate() Evaluation
    }

    class F1A_Impl {
        +strong_evaluate() Evaluation
        +weak_evaluate() Evaluation
        +blank_node_evaluate() Evaluation
    }

    class FAIRMetricsFactory {
        +get_FC_impl(web_resource) List~AbstractFAIRMetrics~
        +get_FC_metrics(plugin_metrics) Map~string,AbstractFAIRMetrics~
        +get_F1A(web_resource, impl) AbstractFAIRMetrics
    }

    class Evaluation {
        +score
        +reason: str
        +recommendation: str
        +target_uri: str
        +set_score(score) void
        +set_reason(reason) void
        +get_score() str
        +log_info(message) void
        +persist(source) void
    }

    class WebResource {
        +url: str
        +dataset: ConjunctiveGraph
        +status_code: Optional~int~
        +get_url() str
        +get_rdf() ConjunctiveGraph
        +get_status_code() Optional~int~
    }

    AbstractFAIRMetrics <|-- F1A_Impl : extends
    FAIRMetricsFactory ..> AbstractFAIRMetrics : instantiates
    AbstractFAIRMetrics "*" --> "0..1" WebResource : queries
    AbstractFAIRMetrics ..> Evaluation : produces
    Evaluation ..> WebResource : keeps

    note for AbstractFAIRMetrics "evaluate() is the template: cache check, then strong_evaluate(), then weak_evaluate(); failures return a score-0 Evaluation, never raise. 15 more *_Impl classes extend this base."

    style AbstractFAIRMetrics fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    style FAIRMetricsFactory fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    style WebResource fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    style F1A_Impl fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    style Evaluation fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937
```

Reading notes:

- **Color convention:** blue = framework/core, green = concrete implementation, gray = result model.
- **Multiplicity:** one `WebResource` RDF graph is shared by all metrics of an assessment (`*`); each metric instance holds at most one (`0..1`, `None` until the factory injects it).
- **The contract:** `evaluate()` in [AbstractFAIRMetrics.py](metrics/AbstractFAIRMetrics.py) owns caching, timing, and error handling; subclasses implement only `strong_evaluate()` (score 2) and `weak_evaluate()` (score 1), and always return an `Evaluation` — never `None`, never an exception.
- Deliberately omitted: getters/setters (`get_name`, `set_id`, …), the `Implem` enum, `FAIRMetricsImpl` (legacy API-based), and the other 15 implementations. The diagram should survive adding `R14_Impl` untouched.

---

## 🔌 Plugin architecture

How community plugins are articulated within FAIR-Checker, across the lifecycle **specified → validated → loaded → registered → selected at evaluation**. A plugin is a single YAML file in `plugins/` (the `default.yaml` plugin plus community plugins such as `biodiv-plugin.yaml`) that customises metric names, descriptions, **community-specific recommendation texts** and suggested example resources — without touching any FAIR metric code.

- **Specified.** `modules/plugin/schema.json` (JSON Schema) is the contract: `name`, `api_route`, `version`, `author`, `description`, `depends_on`, per-metric entries keyed by tag (`tag`, `name`, `principle`, `description`, `rules`, recommendations) and `resource_examples`. Top-level `required` and `additionalProperties: false` are enforced.
- **Validated.** `PluginValidator.verify_plugins_compliance()` runs at startup: presence (zero plugins aborts; a missing `default.yaml` warns), YAML syntax (line/column reported), then the JSON-Schema format check. Any failure calls `sys.exit(1)` — an invalid plugin prevents the app from booting instead of degrading silently.
- **Loaded & registered.** `PluginLoader.load()` parses each YAML into the runtime models (`Plugin`, `Metric`, `ResourceExample`); `build_plugins_metrics()` in `app.py` then builds **one registry per plugin**: `FAIRMetricsFactory.get_FC_metrics(plugin.metrics)` creates fresh FAIR metric instances decorated with the plugin's names and recommendation texts. Recommendation levels (`weak`/`strong`) a plugin does not define **fall back to the default plugin's text** (`app.py:154–170`).
- **Selected at evaluation.** An evaluation request carries a `plugin` param; `PLUGINS_METRICS.get(plugin_name) or METRICS_CUSTOM` selects the registry, and an unknown plugin or metric falls back to the default with a warning (`app.py:1031–1041`). `tests/test_plugin_selection.py` pins this behaviour, including the weak-only fallback and a past variable-leak regression.

```mermaid
classDiagram
    accTitle: FAIRChecker Plugin Architecture Classes
    accDescr: How community plugins are articulated: YAML specs validated against a JSON schema, loaded at startup into Plugin, Metric and ResourceExample models, and registered as per-plugin metric registries whose recommendation texts fall back to the default plugin.

    namespace Validation {
        class PluginValidator {
            -plugin_directory: str
            -plugin_schema: dict
            +list_plugin_files() List~str~
            +verify_plugins_compliance() void
            +verify_yaml_syntax(filename) void
            +verify_plugin_format(filename) void
        }

        class PluginLoader {
            -plugin_directory: str
            -plugin_validator: PluginValidator
            +load() List~Plugin~
        }
    }

    namespace RuntimeModels {
        class Plugin {
            +name: str
            +api_route: str
            +version: str
            +author: str
            +description: str
            +depends_on: List
            +metrics: List~Metric~
            +resource_examples: List~ResourceExample~
            +to_json() dict
        }

        class Metric {
            +tag: str
            +name: str
            +principle: str
            +description: str
            +recommendations: dict
            +rules: List
            +from_plugin_file_data(metric) Metric
            +to_json() dict
        }

        class ResourceExample {
            +name: str
            +url: str
            +from_plugin_file_data(example) ResourceExample
            +to_json() dict
        }
    }

    namespace Registration {
        class FAIRMetricsFactory {
            +get_FC_metrics(plugin_metrics) Map~string,AbstractFAIRMetrics~
        }

        class AppPluginWiring {
            <<module>>
            +plugins: List~Plugin~
            +PLUGINS_METRICS: Map
            +METRICS_CUSTOM: Map
            +build_plugins_metrics(plugins) Tuple
        }
    }

    PluginLoader *-- PluginValidator : owns
    PluginLoader ..> Plugin : builds
    PluginLoader ..> Metric : builds
    PluginLoader ..> ResourceExample : builds
    Plugin o-- Metric : holds
    Plugin o-- ResourceExample : holds
    AppPluginWiring ..> PluginLoader : loads at startup
    AppPluginWiring ..> FAIRMetricsFactory : builds registries
    FAIRMetricsFactory ..> Metric : applies name + recommendations

    note for PluginValidator "Contract: modules/plugin/schema.json. Any failure (presence, YAML syntax, schema format) exits the process — the app refuses to boot with invalid plugins. TODO stubs: unique name/api_route check, value checks."
    note for Metric "Community-specific recommendation texts live here, keyed weak/strong per metric tag. rules is reserved for future custom evaluations. api_route and depends_on are declared and parsed (api_route) but have no consumer yet; depends_on is never parsed — Plugin.depends_on is always []."
    note for AppPluginWiring "app.py module globals: startup load → per-plugin registries; missing weak/strong levels fall back to the default plugin (app.py:154–170); evaluation selects by plugin param with default fallback (app.py:1031–1041)."

    style PluginValidator fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    style PluginLoader fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    style FAIRMetricsFactory fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    style Plugin fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937
    style Metric fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937
    style ResourceExample fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937
    style AppPluginWiring fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937
```

Reading notes:

- **Color convention** as in the other diagrams: blue = framework/core, gray = data models and app wiring. `FAIRMetricsFactory` appears here minimally — see the [metrics framework class contract](#-metrics-framework-class-contract) for its full shape.
- **Community-specific recommendations in practice:** `plugins/biodiv-plugin.yaml` overrides A1.1, A1.2, F1A, F1B, R1.1 and others with BioSample/ENA-oriented wording (e.g. R1.1's weak text references BioSample accessions); a plugin may override only `weak` and inherit the default `strong` — verified by `tests/test_plugin_selection.py`.
- **Schema mismatch to fix eventually:** `schema.json` declares `recommandations` (sic) in the per-metric entries while the YAMLs and the loader use `recommendations`; validation passes only because metric-level schemas do not set `additionalProperties: false`. Hardening the schema would reject every plugin — fix the key (and add the uniqueness TODOs) when the schema is next touched.
- **Not shown:** the web layer's use of the registries (`generate_check_api`, UI plugin selection, `SAMPLE_RESOURCES` rendering) — presentation concerns, covered by the component view.

---

## 🔍 Metadata profile evaluation

Profiles answer a complementary question to the FAIR metrics: does the resource's metadata **conform to a community specification**? The subsystem has two mechanisms sharing one validation engine — a profile is compiled to a SHACL `NodeShape` with a Jinja2 template, then validated against per-subject sub-graphs with **pyshacl**.

| Mechanism              | Profile source                                                             | Entry points                     |
| ---------------------- | -------------------------------------------------------------------------- | -------------------------------- |
| Bioschemas (dynamic)   | `ProfileFactory`: remote JSON-LD specs, or cached `bs_profiles.json`       | `check_kg_shape_2`, `/bioschemas_validation` |
| DataCite (static)      | Hardcoded property lists in `DataciteProfile.py`                           | `check_datacite`                 |
| ENA53 / Biosample (static) | Hardcoded property lists in `BiosampleProfile.py`                      | `check_ena53`                    |

The dynamic mechanism matches entities to profiles two ways, merged by `evaluate_bioschemas_profiles()`: **by `dct:conformsTo`** (SPARQL lookup, then fetch of the exact spec version, with deprecated/latest status checked against the BioSchemas `profile_versions.yaml`) and **by `rdf:type`** (iteration over the `PROFILES` registry). A third, score-based use — `compute_similarity()` — powers the `/suggest_profile` recommendation (beta feature).

```mermaid
classDiagram
    accTitle: FAIRChecker Profile Evaluation Classes
    accDescr: Class diagram of the metadata profile evaluation subsystem. Bioschemas profiles are created dynamically by ProfileFactory into the PROFILES registry; DataCite and ENA53 are static modules; app.py entry points validate a resource's RDF graph through all of them using SHACL.

    namespace BioschemasProfiles {
        class Profile {
            +shape_name: str
            +target_classes: List~str~
            +min_props: List~str~
            +rec_props: List~str~
            +ref_profile: str
            +latest: bool
            +deprecated: bool
            +shacl_shape: str
            +gen_SHACL_from_profile() str
            +validate_shape(kg, shacl_shape) Tuple
            +match_sub_kgs_from_profile(kg) List
            +compute_similarity(kg) float
        }

        class ProfileFactory {
            +create_profile_from_remote(url) Profile
            +create_profile_from_ref_profile(ref) Profile
            +create_all_profiles_from_specifications() Map
            +list_all_conformsto() List
        }

        class PROFILES {
            <<registry>>
            +registry: Map~str,Profile~
        }
    }

    namespace StaticProfiles {
        class DataciteProfile {
            <<module>>
            +datacite_profile: dict
            +validate_md(graph, profile) dict
            +validate_shape(kg, shacl_shape) Tuple
        }

        class BiosampleProfile {
            <<module>>
            +ena53_profile: dict
            +validate_md(graph, profile) dict
            +validate_shape(kg, shacl_shape) Tuple
        }
    }

    namespace WebLayer {
        class AppHandlers {
            <<module>>
            +check_kg_shape_2(data) void
            +check_ena53(data) void
            +check_datacite(data) void
            +evaluate_bioschemas_profiles(kg) Map
            +suggest_profile(kg) Map
        }
    }

    ProfileFactory ..> Profile : instantiates
    ProfileFactory ..> PROFILES : seeds
    PROFILES o-- Profile : holds
    AppHandlers ..> ProfileFactory : profile validation
    AppHandlers ..> PROFILES : similarity ranking
    AppHandlers ..> DataciteProfile : check_datacite
    AppHandlers ..> BiosampleProfile : check_ena53

    note for Profile "gen_SHACL_from_profile() renders a SHACL NodeShape with Jinja2: min_props become sh:Violation, rec_props become sh:Warning. validate_shape() delegates to pyshacl with RDFS inference and returns (conforms, warnings, errors)."
    note for ProfileFactory "PROFILES is seeded at import from bs_profiles.json, downloaded from the BioSchemas DDE on first run. The module-level helpers dyn_evaluate_profile_with_conformsto() and evaluate_profile_from_type() implement the two matching strategies."
    note for DataciteProfile "Same pattern duplicated in BiosampleProfile.py: hardcoded property lists, Jinja2 SHACL template, validate_md(). Neither module subclasses Profile or registers with the factory."

    style Profile fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    style ProfileFactory fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    style DataciteProfile fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    style BiosampleProfile fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#14532d
    style PROFILES fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937
    style AppHandlers fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937
```

Reading notes:

- **Color convention:** blue = framework/core, green = concrete implementations, gray = registries and web-layer plumbing.
- **Where the graph comes from:** the Socket.IO handlers validate the per-session knowledge graph (`KGS[sid]`) built earlier by the acquisition layer; the `/bioschemas_validation` route builds a fresh `WebResource` graph instead.
- **Failure path:** `create_profile_from_remote()` raises `BioschemasProfileNotFoundException` (defined in [FairCheckerExceptions.py](metrics/FairCheckerExceptions.py)) when a spec version cannot be fetched; `dyn_evaluate_profile_with_conformsto()` catches it and looks up the latest published version via `profile_versions.yaml`.
- **Known duplication:** the two static modules repeat the `validate_shape` pattern instead of reusing `Profile`. Documented as-is; per [AGENTS.md](AGENTS.md) §7 ("extend, don't branch") this is a refactor candidate, not the pattern to copy.
- **Excluded:** `profiles/bioschemas_shape_gen.py` (offline SHACL-generation script, legacy) and the per-profile JSON dumps (`bs_profiles.json`, `bioschemas.json`) — generated data, not design.

---

## 🔄 BioDiv-FC collaboration workflow

How the ELIXIR **BioDiv-FAIR-Checker** collaboration (WP6, `notebooks/biodiv/BiodivElal.md`) reaches production: the biodiversity community (ERGA, BOLD, LifeWatch ERIC, eLTER, DiSSCo) contributes profile properties, machine-actionable recommendations and plugin specs; FAIR-Checker validates them on a dev instance before promotion to the prod instance (`fair-checker.france-bioinformatique.fr`).

Grounded in the repo: plugins are YAML files loaded at startup (`modules/plugin/loader.py`, `app.py` L113–115), each exposing its own `api_route` (`plugins/biodiv-plugin.yaml`); plugin selection in the UI and the per-plugin API are covered by `tests/test_plugin_selection.py`; the community's batch evaluations run against the prod API from notebooks (`notebooks/biodiv/BiodivEval.ipynb`); WP6 goals and planned contributions (updated BioSample profile, biodiversity plugin) are in `notebooks/biodiv/BiodivElal.md`.

> ⚠️ **Draft:** the repo → instance handoff is the one link not verifiable from code. The diagram assumes: the admin merges community PRs and redeploys the instances; the community triates on the dev instance; promotion to prod is admin-driven (not CI). Confirm or correct, and the ⚠️ note goes away.

```mermaid
sequenceDiagram
    accTitle: BioDiv-FC Collaboration Workflow
    accDescr: How biodiversity community contributions — profile properties, recommendations, plugin specs — travel from the Biodiv github repo through validation on the FAIR-Checker dev instance to the prod instance, including the feedback loop until validation passes.

    participant community as 👥 Biodiv community
    participant repo as 📦 Biodiv github repo
    participant admin as 👤 FAIR-Checker admin
    participant dev as 🖥️ FAIR-Checker dev instance
    participant prod as 🌐 FAIR-Checker prod instance

    community->>repo: 📝 Propose profiles, recommendations, plugin spec
    admin->>repo: 🔍 Review community PRs
    repo-->>admin: ✅ Merged (e.g. plugins/biodiv-plugin.yaml)

    Note over admin,dev: ⚠️ Assumed handoff: admin redeploys instances with merged content — confirm mechanism

    admin->>dev: 🚀 Deploy — plugins loaded at startup, api_route exposed
    community->>dev: 🧪 Trial-evaluate Biodiv resources (UI or API)

    loop 🔄 Iterate until validated
        dev-->>community: 📊 FAIR scores + Biodiv recommendations
        community->>repo: ⚠️ Issues / change requests
        admin->>repo: 🔀 Merge fixes
        admin->>dev: 🚀 Redeploy updated plugin
    end

    Note over community,prod: ✅ Dev validation complete — production phase

    admin->>prod: 🚀 Promote validated deployment
    community->>prod: 🔍 Assess resources (web app or batch API)
    prod-->>community: 📊 FAIR assessments (scores, /assessment/ links)
    community->>community: 🛠️ Improve own registry metadata

    Note over community,prod: 🎯 WP6 goal: raise FAIRness of European biodiversity data
```

---

## 🔧 Keeping these diagrams in sync

| Change                                | Update                                                                      |
| ------------------------------------- | --------------------------------------------------------------------------- |
| Metric added or removed               | Component diagram: count in the `*_Impl` node label; class diagram: the note on `AbstractFAIRMetrics` |
| New hook or behavior change in `evaluate()` | Class diagram note + the reading notes below it                       |
| New layer, module, or external service | Component view                                                             |
| New profile                           | Component view: `profile_impls` label; profile class diagram if the mechanism or a factory method changes |
| New plugin or plugin schema change   | Plugin architecture section; component view only if a new runtime component appears |
| Biodiv-FC workflow or handoff mechanism | Sequence diagram: BioDiv-FC collaboration workflow section |
| Layering conventions change           | All diagrams + [AGENTS.md](AGENTS.md) §6–7 in the same PR                |

Related sources:

- [AGENTS.md](AGENTS.md) — layering, patterns, and extension rules the diagrams encode
- [metrics/AbstractFAIRMetrics.py](metrics/AbstractFAIRMetrics.py) — the template method
- [metrics/FAIRMetricsFactory.py](metrics/FAIRMetricsFactory.py) — the registry
- [metrics/Evaluation.py](metrics/Evaluation.py) and [metrics/WebResource.py](metrics/WebResource.py) — result and acquisition contracts
- [profiles/Profile.py](profiles/Profile.py) — SHACL shape generation and pyshacl validation
- [profiles/ProfileFactory.py](profiles/ProfileFactory.py) — factory, `PROFILES` registry, matching strategies
- [profiles/DataciteProfile.py](profiles/DataciteProfile.py) and [profiles/BiosampleProfile.py](profiles/BiosampleProfile.py) — static profile modules
- [docs/](docs/index.rst) — Sphinx user documentation served by the app at `/docs`
