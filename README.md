# LabelCompliance / Food Label Verifier

A deterministic regulatory compliance and food-label verification system for packaged food and retail commodities in India, aligned with Problem Statement ID 26034.

The system separates probabilistic perception from legal verification. AI assists with OCR, package-fact extraction, and offline rule drafting; final compliance verdicts come from version-aware deterministic rules backed by exact statutory clauses.

## 1. Current implementation status

| Component | Current state | Notes |
|---|---|---|
| Regulatory corpus | 3 documents, 614 clauses | FSSAI Labelling 2020, FSSAI Packaging 2018, and Legal Metrology 2011 |
| Clause embeddings | 588 embedded | `gemini-embedding-001`, 768 dimensions; 26 empty/structural rows intentionally skipped |
| Obligations | 24 verified and active | 30 noisy drafted candidates retired; 0 pending drafts |
| Automated tests | 89/89 passing | `pytest -q` |
| Product validation | 3 multi-view runs | Amul Taaza milk, LE CAFÉ soluble coffee, and BINGO! potato chips |
| Inspection workflow | Implemented | Multi-view extraction, deterministic evaluation, findings, and related-clause enrichment |
| Interfaces | FastAPI and local web UI live | `http://127.0.0.1:8000/` |

## 2. Core design principles

- **Deterministic rules first:** legal thresholds, exemptions, applicability, and verdicts are evaluated by application logic—not free-form LLM responses.
- **Versioned legal sources:** every clause is tied to a source document hash and statutory citation.
- **Human verification before activation:** drafted obligations remain `status="draft"` and `is_active=False` until reviewed and promoted.
- **AI for extraction and authoring support:** OCR, multi-view vision, and offline obligation drafting produce candidate data, not final legal decisions.
- **Traceable results:** inspections, findings, evidence, source clauses, related clauses, and audit events are persisted in PostgreSQL.

### Non-negotiable data-integrity rules

- Clause identity is `(document_sha256, seq)`. Do not use `(document_sha256, cite)` or `(document_sha256, cite, page_start)` as a unique key; Gazette citations can collide.
- `seq` is the unique integer reading-order position within a document. A citation such as `6(1)(g)` is a legal reference, not a database identity.
- Keep raw OCR diagnostics separate from human-reviewed override files. Reviewed overrides take precedence during ingestion without overwriting original diagnostics.
- Keep candidate obligations inactive until a reviewer validates and approves them.
- Do not create or activate Legal Metrology standard-pack-size obligations from Schedule II until its table has passed manual review and sign-off.

## 3. Architecture and implementation

| Layer | Main location | Responsibility |
|---|---|---|
| Configuration | `app/config.py` | Environment settings, API key pools, model fallbacks, and embedding settings |
| Resilient LLM client | `app/llm_client.py` | API-key rotation, transient retries, dead-model skipping, and model fallback |
| Database | `app/db/` | Async SQLAlchemy models, sessions, and persistence |
| PDF block extraction | `app/ingestion/blocks.py` | Native text blocks, language identification, reading order, and Gazette furniture handling |
| Page routing and OCR | `app/ingestion/page_router.py` | Native/scanned page classification, OCR routing, table/figure extraction, cleanup, and review overrides |
| Legal hierarchy | `app/ingestion/hierarchy.py` | Rules, clauses, provisos, explanations, schedules, table attachment, and multi-page table stitching |
| OCR integration | `app/integrations/gemini_ocr.py` | Cached Gemini OCR, output validation, and Tesseract fallback |
| Vision extraction | `app/vision/extractor.py` | Multi-view package extraction and deterministic fact merge |
| Quality checks | Integrated/current vision workflow | Image quality checks before vision extraction |
| Rule selection | `app/rules/selector.py` | Baseline rule retention, semantic narrowing, statutory validity, and supersession filtering |
| Rule evaluation | `app/rules/engine.py` | Applicability predicate evaluation and deterministic obligation evaluators |
| Related-clause lookup | `app/rules/citations.py` | Zero-external-API-call pgvector lookup for related verified clauses |
| PDF ingestion CLI | `scripts/ingest_pdf.py` | PDF-to-JSON and clause-asset pipeline |
| Clause loading | `scripts/load_clauses.py` | Idempotent document, clause, asset, and embedding persistence |
| Obligation drafting | `scripts/draft_obligations.py` | Offline LLM-assisted candidate drafting and clause triage |
| Draft review | `scripts/review_drafts.py` | List, validate, approve, or retire obligation drafts with audit logging |
| Inspection runner | `scripts/run_t1_inspection.py` | Multi-view extraction, rule evaluation, and persistence |
| API and web app | `app/main.py`, `app/api/` | FastAPI health, coverage, and inspection endpoints plus local web UI |

### Offline regulatory onboarding

1. **Parse:** `scripts/ingest_pdf.py` routes PDF pages, extracts text/tables/assets, and builds citation-addressable clause JSON.
2. **Validate:** `scripts/validate_clauses.py` checks numbering, hierarchy, tables, markup leakage, and OCR integrity.
3. **Load and embed:** `scripts/load_clauses.py` persists documents, clauses, assets, and 768-dimensional embeddings.
4. **Seed:** `scripts/seed_obligations.py` loads verified deterministic obligations.
5. **Measure coverage:** `scripts/coverage_report.py` reports covered, triaged non-actionable, and uncovered verified clauses.
6. **Draft candidates:** `scripts/draft_obligations.py` uses Gemini offline to triage clauses and create inactive draft obligations.
7. **Review:** `scripts/review_drafts.py` validates evaluator/field mappings and records approve or retire decisions in `audit_logs`.

### Online label inspection

1. Accept package views such as `front`, `back`, `nutrition`, and `side`.
2. Run image-quality checks and multi-view Gemini Vision extraction.
3. Merge extracted values deterministically into canonical `LabelFacts`.
4. Build the controlled product profile and select applicable verified obligations.
5. Evaluate obligations with deterministic Python evaluators.
6. Enrich `NON_COMPLIANT` and `NEEDS_REVIEW` findings with related verified clauses using stored embeddings—no embedding API call during citation lookup.
7. Persist the inspection, findings, and audit metadata.

## 4. Technology stack

| Area | Technology |
|---|---|
| Runtime | Python 3.11+ (tested on Python 3.12) |
| API and web | FastAPI, Uvicorn, local HTML/Jinja UI |
| Database | PostgreSQL 16 + pgvector (Docker Compose, port `5433`) |
| ORM and migrations | SQLAlchemy 2.0 async, asyncpg, Alembic |
| PDF processing | PyMuPDF (`pymupdf`) |
| OCR and vision | Gemini API, disk OCR cache, review overrides, Tesseract fallback |
| Embeddings | `gemini-embedding-001`, `output_dimensionality=768`, L2-normalized |
| Rule evaluation | Deterministic Python evaluators and SQLAlchemy |
| Testing | pytest |

## 5. Database schema

| Table | Purpose | Key fields |
|---|---|---|
| `sources` | Regulatory authorities | `code`, `name` |
| `documents` | Ingested Gazette PDFs | `document_sha256`, `title`, `notification_number`, `effective_from`, `effective_to` |
| `clauses` | Parsed provisions and tables | `(document_sha256, seq)`, `cite`, `path`, `text`, `payload`, `verification_status`, `actionable`, `embedding` |
| `clause_assets` | Extracted figures and symbols | `clause_id`, `page`, `bbox`, `path`, `sha256` |
| `obligations` | Executable statutory rules | `rule_code`, `clause_id`, `category`, `severity`, `evaluator_type`, `params`, `applicability`, `status`, `is_active`, validity dates, `supersedes_id` |
| `inspections` | Multi-view inspection sessions | `product_name`, `product_category`, `overall_status`, `extracted_facts`, `image_metadata` |
| `findings` | Per-rule deterministic results | `inspection_id`, `obligation_id`, `clause_id`, `status`, observed/expected values, rationale, evidence |
| `audit_logs` | Governance and audit trail | `actor`, `action`, `entity_type`, `entity_id`, `details` |

## 6. Regulatory corpus

| Regulation | Source PDF | Stored clauses | Notes |
|---|---|---:|---|
| FSSAI Labelling and Display Regulations, 2020 | `Fassai_ad_label_claims.pdf` | 276 | Regulations 1–13 and Schedules I–II |
| FSSAI Packaging Regulations, 2018 | `Fassai_packaging_rules.pdf` | 64 | Five schedules |
| Legal Metrology (Packaged Commodities) Rules, 2011 | `TheLegalMetrologicalAct2011.pdf` | 274 | Rules 1–34 and Schedules I–VII; Schedule II pack-size table remains gated on manual sign-off |
| **Total** | | **614** | 588 text-bearing clauses embedded; 26 empty/structural rows skipped |

Run `python -m scripts.coverage_report --show-uncovered 3` to get live coverage counts from PostgreSQL.

## 7. Active obligation coverage

There are currently **24 verified and active obligations**.

| Regulation | Active rules | Main coverage |
|---|---:|---|
| FSSAI Labelling and Display 2020 | 14 | Food name, ingredients, nutrition, veg/non-veg symbol, batch/lot, expiry/use-by, manufacturing/packaging date, FSSAI licence, country of origin, allergens, PDP numeral height |
| Legal Metrology 2011 | 9 | Manufacturer/packer/importer details, generic name, net quantity, applicable date marking, MRP, consumer care, numeral height, qualified-quantity restrictions, SI units |
| FSSAI Packaging 2018 | 1 | Food-grade packaging material declaration |
| **Total** | **24** | |

### Key applicability and exemption behavior

- FSSAI Regulation 5(2) ingredient-list checks are skipped for detected single-ingredient foods.
- FSSAI Regulation 5(3)(c) nutrition-panel exemptions cover the configured categories such as soluble coffee, tea, salt, water, and chewing gum, subject to the edible-oil condition.
- FSSAI Regulation 5(12)(a) country-of-origin checks apply when `is_imported=True`.
- FSSAI Regulation 5(14) allergen checks are selected when `suspected_allergens` exists.
- Legal Metrology Rule 6(1)(d) is not applied to packaged food under the configured statutory proviso.
- Legal Metrology Rule 26 small-pack exemption checks require `net_quantity.base_g_or_ml`. If net quantity is missing, the engine returns `NEEDS_REVIEW` rather than silently skipping the rule.

## 8. Rule selection and evaluation

### Two-stage rule selection

1. **Baseline and semantic narrowing:** universal `BASELINE_CATEGORIES` (`mandatory_declaration`, `formatting`, `packaging`) are retained. Domain-specific rules can be narrowed with a product-profile embedding (`semantic_top_k=25`, `max_cosine_distance=0.60`). If the embedding API is unavailable, selection falls back to all in-force rules.
2. **Statutory validity and supersession:** retain only active, verified obligations whose source clauses are verified and whose obligation/document validity windows include the inspection `as_of` date. Exclude obligations superseded by another active rule.

Currently all 24 active rules belong to baseline categories, so the selector takes the `baseline_only` fast path. Assign domain categories to future claims, commodity-specific, dairy, nutraceutical, or other specialized rules to activate product-profile semantic narrowing.

### Applicability predicate AST

The engine supports recursive `all`, `any`, and `not` predicates, with leaf operators `exists`, `eq`, `ne`, `in`, `not_in`, `gt`, `gte`, `lt`, and `lte`.

Applicability is three-state: `APPLICABLE`, `NOT_APPLICABLE`, or `UNKNOWN`. Missing required facts produce `NEEDS_REVIEW` rather than an unsafe exemption.

### Deterministic evaluators

`presence`, `enum_in`, `regex`, `compare`, `table_lookup`, and `forbidden_phrases`.

Overall inspection outcomes are `COMPLIANT`, `NON_COMPLIANT`, `NEEDS_REVIEW`, or `NOT_APPLICABLE`.

## 9. Real-world validation

| Dataset | Product | Result summary |
|---|---|---|
| t1 | Amul Taaza milk (Inspection #13) | 18 `COMPLIANT`, 4 `NOT_APPLICABLE`, 2 `NEEDS_REVIEW`, 0 `NON_COMPLIANT` |
| t2 | LE CAFÉ soluble coffee (Inspection #23) | 17 `COMPLIANT`, 5 `NOT_APPLICABLE`, 2 `NEEDS_REVIEW`, 0 `NON_COMPLIANT` |
| t3 | BINGO! potato chips (Inspection #19) | Multi-ingredient checks active; allergens identified; Rule 26 returned `NEEDS_REVIEW` when net weight was absent |

The physical-measurement `NEEDS_REVIEW` results are expected when package dimensions cannot be established from uncalibrated smartphone photos.

## 10. Local setup

### Environment

Create `.env` in the repository root and keep it out of Git:

```dotenv
DATABASE_URL=postgresql+asyncpg://checker:checker@localhost:5433/checker

GEMINI_API_KEY=your_primary_key
GEMINI_API_KEYS=your_backup_key_1,your_backup_key_2
GEMINI_VISION_API_KEY=your_vision_key
GEMINI_DRAFT_API_KEY=your_draft_key

GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_FALLBACK_MODELS=gemini-3.5-flash-lite,gemini-3.8-flash
GEMINI_MAX_RETRIES=3
GEMINI_RETRY_BASE_SECONDS=1.5

EMBEDDING_MODEL=gemini-embedding-001
EMBEDDING_DIM=768
```

Install dependencies using the repository's configured environment/dependency files, then start PostgreSQL and apply migrations:

```bash
docker compose up -d
docker compose exec -T db pg_isready -U checker -d checker
alembic upgrade head
```

## 11. Daily workflows and commands

### Run tests

```bash
python -m pytest -q
```

### Seed verified obligations and report coverage

```bash
python -m scripts.seed_obligations
python -m scripts.coverage_report --show-uncovered 3
```

### Draft candidate obligations

Filter by document and citation prefix to target substantive clauses. Drafts remain inactive until reviewed.

```bash
python -m scripts.draft_obligations \
    --limit 5 \
    --doc "FSSAI Labelling" \
    --cite-prefix "5(" \
    --dry-run
```

Remove `--dry-run` to persist triage and candidate drafts.

### Review drafts

```bash
python -m scripts.review_drafts list
python -m scripts.review_drafts approve RULE_CODE_1 RULE_CODE_2
python -m scripts.review_drafts retire RULE_CODE_3
```

Approval validates evaluator types and known fact fields before promoting an obligation to verified/active. Retire noisy candidates rather than leaving them eligible for evaluation.

### Run multi-view inspection

```bash
python -u -m scripts.run_t1_inspection
```

### Local web interface

The local web UI is available at:

```text
http://127.0.0.1:8000/
```

The current application exposes the web interface, `/api/v1/coverage`, `POST /api/v1/inspections`, and `GET /api/v1/inspections/{id}`.

## 12. Technical caveats and next work

- **Domain rule categories:** all current rules use baseline categories. Add appropriate domain categories as specialized regulations and obligations are onboarded so semantic rule narrowing is exercised.
- **Nutrition/health claims:** general marketing descriptors such as `100% PURE COFFEE` should not automatically count as nutrition or health claims. Add a dedicated `nutrition_or_health_claims` fact before implementing claim-specific regulation checks.
- **Physical measurements:** PDP area, minimum text height, numeral height, and symbol size require calibrated measurements or user-supplied measurements. Uncalibrated 2D photos should continue to produce `NEEDS_REVIEW` for these checks.
- **LM 2011 Schedule II:** do not author or activate standard-pack-size obligations until the pack-size table has been manually verified and signed off.
- **Audit selection metadata:** ensure the rule-selection mode (for example, `baseline_only` or `hybrid_pgvector_and_rules`) is stored in `AuditLog.details` for each inspection.
- **Additional regulatory sources:** candidate future sources include FSSAI Advertising & Claims, newer FSSAI Labelling & Display amendments/compendia, and Legal Metrology amendments. Ingest each source with its notification/effective dates and supersession relationships; do not treat future-dated provisions as currently applicable.

## 13. Operational guardrails

- Keep `.env`, API keys, database credentials, and private inspection images out of Git.
- Do not edit an Alembic migration that has already been applied; create a new migration for schema changes.
- Keep `NEEDS_REVIEW` as an explicit non-passing outcome when required facts or measurements are missing.
- Do not call Gemini during deterministic rule evaluation or related-clause lookup; use persisted obligations and stored embeddings.
- Keep every obligation linked to its source clause and document version, and record every draft approval/retirement in the audit trail.
- Do not treat LLM-generated candidates as legal rules until a reviewer validates the clause, evaluator, fields, parameters, applicability, and effective dates.
