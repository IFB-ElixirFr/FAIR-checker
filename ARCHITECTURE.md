# FAIRChecker architecture diagrams

_Design views of FAIR-Checker — the Flask application and REST API that assesses the FAIRness of web resources. Diagrams verified against the code on `master` (25d7942f), December 2026._

---

## 📋 Overview

Three views of the system, each answering one question:

| View                                                    | Question it answers                       | Audience               |
| ------------------------------------------------------- | ----------------------------------------- | ---------------------- |
| [Component view](#-component-view)                      | What are the parts, and how do they depend on each other? | New developers, reviewers |
| [Class contract](#-metrics-framework-class-contract)    | What contract must a metric fulfill?      | Metric contributors    |
| [Profile evaluation](#-metadata-profile-evaluation)     | How is metadata validated against community profiles? | Contributors working on `profiles/` |

Both diagrams are drawn at **one level above the code**: adding a new metric must not require redrawing them. The acceptance test for the abstraction level:

> 📌 A new developer can answer, from these diagrams alone: *"Where do I add a metric, and what happens between a URL entering the system and an `Evaluation` coming out?"*

The layering rules these diagrams visualize are defined in [AGENTS.md](AGENTS.md) (§6–7); when the code and these diagrams disagree, the code wins — fix the diagram in the same PR.

---

## 🌐 Component view

One box per runtime component, one subgraph per layer, dependencies pointing downward. Clients reach the system through the web layer (HTML UI over Socket.IO, machine access over Flask-RESTX); the web layer drives the evaluation engine, which queries the acquisition component and reports results through `Evaluation` objects. Nodes with an asymmetric shape are outside the system boundary.

```mermaid
flowchart TB
    accTitle: FAIRChecker Component Architecture
    accDescr: Layered component view of FAIRChecker. Clients reach the web layer, which drives the metrics evaluation engine; metrics query the WebResource acquisition component and report results through Evaluation objects persisted to MongoDB.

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

    subgraph profile_layer ["📋 Profiles — profiles/"]
        profile_factory["ProfileFactory"]
        profile_impls["DataCite, Biosample, ENA53"]
    end

    subgraph acquisition ["🔌 Acquisition — WebResource.py"]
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

    classDef web_layer fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#1e3a5f
    classDef engine fill:#ede9fe,stroke:#7c3aed,stroke-width:2px,color:#3b0764
    classDef acquisition fill:#ffedd5,stroke:#ea580c,stroke-width:2px,color:#7c2d12
    classDef infra fill:#f3f4f6,stroke:#6b7280,stroke-width:2px,color:#1f2937

    class routes,restx,socketio web_layer
    class factory,metric_impls,eval_obj,reco,profile_factory,profile_impls engine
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
        +get_FC_metrics() Map~string,AbstractFAIRMetrics~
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

## 🔧 Keeping these diagrams in sync

| Change                                | Update                                                                      |
| ------------------------------------- | --------------------------------------------------------------------------- |
| Metric added or removed               | Component diagram: count in the `*_Impl` node label; class diagram: the note on `AbstractFAIRMetrics` |
| New hook or behavior change in `evaluate()` | Class diagram note + the reading notes below it                       |
| New layer, module, or external service | Component view                                                             |
| New profile                           | Component view: `profile_impls` label; profile class diagram if the mechanism or a factory method changes |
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
