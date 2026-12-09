# LabelCompliance / Food Label Verifier

Deterministic regulatory compliance and multi-view food-label inspection for packaged food and commodities in India (Problem Statement ID 26034).

The system stores citation-addressable regulatory clauses in PostgreSQL, evaluates verified obligations with deterministic rules, and uses OCR/Vision models only for text or label-fact extraction and candidate rule drafting. AI output does not make the final legal compliance decision.

## 1. Project layout

```text
checker/
├── app/
│   ├── db/
│   │   ├── models.py                 # Source, Document, Clause, ClauseAsset, Obligation,
│   │   │                             # Inspection, Finding and AuditLog models
│   │   └── session.py                # Async SQLAlchemy engine and session
│   ├── ingestion/
│   │   ├── blocks.py                 # Native PDF blocks, language detection and cleanup
│   │   ├── page_router.py            # Page classification, OCR routing, tables and figures
│   │   └── hierarchy.py              # Clause hierarchy, schedules and table attachment
│   ├── integrations/
│   │   └── gemini_ocr.py             # Cached Gemini OCR and Tesseract fallback
│   ├── rules/
│   │   ├── engine.py                 # Deterministic obligation evaluation and DB runner
│   │   └── citations.py              # Related-clause lookup using pgvector
│   ├── config.py                     # Environment settings and model configuration
│   ├── llm_client.py                 # Gemini key rotation, retries and model fallback
│   └── main.py                       # FastAPI application and health endpoint
├── migrations/                       # Alembic migrations
├── scripts/
│   ├── ingest_pdf.py                 # PDF-to-JSON/assets ingestion pipeline
│   ├── validate_clauses.py           # Parsed-corpus integrity checks
│   ├── apply_lm2011_review.py        # Apply human-reviewed LM 2011 OCR overrides
│   ├── load_clauses.py               # Idempotent database loader and embeddings
│   ├── seed_obligations.py           # Seed verified deterministic obligations
│   ├── coverage_report.py            # Verified, covered, non-actionable and uncovered counts
│   ├── draft_obligations.py          # Offline candidate-obligation drafting
│   ├── review_drafts.py              # Review, approve or retire draft obligations
│   └── run_t1_inspection.py          # Multi-view extraction and deterministic evaluation
├── tests/                            # Ingestion, OCR, hierarchy and LM 2011 regression tests
├── FoodLaws/                         # Source regulatory PDFs
├── build/                            # Generated page-routing and clause JSON
├── clause_assets/                    # Extracted assets and OCR review files
├── docker-compose.yml                # PostgreSQL 16 + pgvector
├── alembic.ini
└── README.md
```

## 2. Environment and database

Create a local `.env` file in the repository root. Keep it out of Git.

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

Start PostgreSQL and apply the database migrations:

```bash
docker compose up -d
docker compose exec -T db pg_isready -U checker -d checker
alembic upgrade head
```

## 3. Run tests

```bash
python -m pytest -q
```

The current project baseline reports **85 passing tests**. Run the suite after changes to ingestion, database models, rule evaluation or inspection workflows.

## 4. Regulatory corpus

The three primary regulations currently loaded in PostgreSQL contain 614 verified clauses:

| Regulation | Source PDF | Clauses | Notes |
|---|---|---:|---|
| FSSAI Packaging Regulations, 2018 | `Fassai_packaging_rules.pdf` | 64 | English text parsed; Hindi pages skipped; five schedules |
| FSSAI Labelling and Display Regulations, 2020 | `Fassai_ad_label_claims.pdf` | 276 | English text parsed; Hindi pages skipped; Regulations 1–13 and Schedules I–II |
| Legal Metrology (Packaged Commodities) Rules, 2011 | `TheLegalMetrologicalAct2011.pdf` | 274 | Pages 37–83 routed; page 83 skipped; Rules 1–34 and Schedules I–VII |
| **Total** | | **614** | |

The LM 2011 Schedule II pack-size table still requires manual sign-off. Do not create or activate standard-pack-size obligations from Schedule II until its table has been visually checked and verified.

Check the live clause coverage in PostgreSQL at any time:

```bash
python -m scripts.coverage_report --show-uncovered 3
```

The report separates verified clauses into covered, triaged non-actionable and uncovered records per document.

## 5. Daily workflows

### Seed verified obligations and check coverage

```bash
python -m scripts.seed_obligations
python -m scripts.coverage_report --show-uncovered 3
```

### Draft candidate obligations

Drafting considers uncovered verified clauses. Boilerplate and definitions are filtered before Gemini calls. Use document and citation filters to focus the run:

```bash
python -m scripts.draft_obligations \
    --limit 5 \
    --doc "FSSAI Labelling" \
    --cite-prefix "5(" \
    --dry-run
```

Remove `--dry-run` to persist candidate drafts. Drafted obligations remain inactive until reviewed.

### Review and promote drafts

```bash
python -m scripts.review_drafts list
python -m scripts.review_drafts approve RULE_CODE_1 RULE_CODE_2
python -m scripts.review_drafts retire RULE_CODE_3
```

Approval validates and promotes a draft obligation to `status="verified"` and `is_active=True`; retirement records that the draft should not be used. Review actions are audit-logged.

### Run a multi-view inspection

```bash
python -u -m scripts.run_t1_inspection
```

The runner extracts facts from package views, merges them into structured label facts, evaluates active obligations deterministically, and persists inspection findings and audit events. Related regulatory clauses for `NON_COMPLIANT` and `NEEDS_REVIEW` findings are enriched using stored pgvector embeddings without another model API call.

## 6. PDF ingestion

The ingestion pipeline writes page-routing metadata, parsed clause records and extracted assets. Example:

```bash
python -u -m scripts.ingest_pdf FoodLaws/Fassai_ad_label_claims.pdf \
    --hindi-mode skip \
    --asset-dir clause_assets/labelling \
    --json build/labelling/page_routing.json \
    --clauses-json build/labelling/parsed_clauses.json \
    --validate
```

For LM 2011, apply the reviewed page overrides before re-ingestion and retain its Schedule II review restriction:

```bash
python -m scripts.apply_lm2011_review
python -u -m scripts.ingest_pdf FoodLaws/TheLegalMetrologicalAct2011.pdf \
    --hindi-mode skip \
    --pages 37-83 \
    --skip-pages 83 \
    --asset-dir clause_assets/lm2011 \
    --json build/lm2011/page_routing.json \
    --clauses-json build/lm2011/parsed_clauses.json \
    --validate --rule-range 1-34 --expected-schedules 7
```

Load validated parsed records into PostgreSQL with `scripts/load_clauses.py`. Loading is idempotent and uses the document hash and sequence position to identify clauses.

## 7. Design and data-integrity rules

- **Deterministic evaluation:** legal thresholds, exemptions and verdicts come from active obligation records and application logic, not an LLM-generated legal opinion.
- **Stable clause identity:** use `(document_sha256, seq)` as the clause identity. Do not use `(document_sha256, cite)` or `(document_sha256, cite, page_start)` as a unique key; printed Gazette citations can collide.
- **Reading order:** `seq` is the integer reading-order position within a document and must be unique for that document. A citation such as `6(1)(g)` is a legal reference, not a database identity.
- **Verification before use:** human review promotes parsed records and drafted obligations to verified/active states. Unverified OCR content must not be used to create executable obligations.
- **Draft/active separation:** candidate obligations remain `status="draft"` and `is_active=False` until reviewed and approved.
- **OCR provenance:** keep raw OCR diagnostics separate from human-reviewed overrides. An override may take precedence during ingestion but must not overwrite the original diagnostic.
- **Explicit review outcomes:** use `NEEDS_REVIEW` when required facts or measurements are missing. Missing evidence must not silently become a passing result.
- **No unnecessary model calls:** rule evaluation and related-clause citation lookup use stored database records and embeddings.

## 8. Current implementation status and next work

Implemented:

- PDF block extraction, page routing, OCR, review overrides and clause hierarchy parsing.
- PostgreSQL models, async SQLAlchemy persistence and Alembic migrations.
- Idempotent clause/asset loading and embedding storage.
- Deterministic obligation evaluation and applicability filtering.
- Obligation seeding, coverage reporting, candidate drafting and draft review.
- Multi-view extraction runner, inspection persistence and pgvector related-clause enrichment.
- FastAPI application foundation and health endpoint.

Next:

1. Add HTTP inspection and coverage routes under `app/api/v1/`.
2. Expand verified rule coverage for high-value FSSAI and Legal Metrology requirements.
3. Complete visual verification of LM 2011 Schedule II before authoring pack-size obligations.
4. Add an OpenCV image-quality gate for blur, resolution and glare before Vision extraction.
5. Build the web UI after the inspection API is stable.

## 9. Operational guardrails

- Never commit `.env`, API keys, database credentials or inspection photos.
- Do not edit an already-applied Alembic migration; create a new migration for schema changes.
- Keep `NEEDS_REVIEW` as a non-passing outcome when required facts or measurements are missing.
- Do not activate draft obligations until their source clause, evaluator fields, applicability and expected behavior have been reviewed.
- Do not build or activate Legal Metrology 2011 Schedule II standard-pack-size obligations until the source table is manually verified.
