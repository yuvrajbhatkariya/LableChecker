# LabelCompliance / Food Label Verifier

A deterministic regulatory compliance and food-label verification system for packaged food and commodities in India, aligned with **Problem Statement ID 26034**.

The system separates legal decision-making from AI-assisted extraction:

- **Legal corpus:** Official Gazette and regulatory PDFs are parsed into a citation-addressable hierarchy and stored in PostgreSQL.
- **Deterministic evaluation:** Regulatory obligations are intended to be represented as explicit, versioned rules and evaluated against structured label facts.
- **AI-assisted extraction:** OCR and, in the planned vision workflow, a Vision-Language Model (VLM) extract visible facts. They do not decide whether a product is legally compliant.
- **Traceability:** Clause citations, source-document versions, extracted facts, findings, and audit events are designed to remain traceable.

> **Current development status:** PDF ingestion, OCR routing, hierarchy parsing, database scaffolding, and CI are in place. Database loading, the verification CLI, the executable obligation engine, package-image vision workflow, and end-to-end inspection API are the next development stages. This README distinguishes implemented components from planned components; the presence of a planned path in the roadmap does not mean that module already exists.

---

## 1. Core Design Principles

### Deterministic rules first; AI supports extraction and retrieval

Legal thresholds, exemptions, and statutory outcomes must be evaluated by explicit application logic backed by the applicable regulatory version. Do not use a free-form LLM response as the final legal decision.

1. **Ingest and validate:** Parse PDFs into ordered clause records, tables, page-routing metadata, and clause assets.
2. **Persist the legal corpus:** Store source documents and parsed records with stable document identity and reading order.
3. **Verify before use:** Human review promotes parsed records to a verified state. Unverified OCR content must not be used to author executable obligations.
4. **Extract label facts:** Image-quality checks and multi-view extraction produce structured facts with evidence and confidence metadata.
5. **Evaluate obligations:** Deterministic rules evaluate facts against versioned legal requirements and product applicability filters.
6. **Record findings:** Each result should retain its clause reference, source version, evidence, and audit history.

### Non-negotiable data-integrity rules

- Clause identity is **`(document_sha256, seq)`**. Do not use `(document_sha256, cite)` or `(document_sha256, cite, page_start)` as a unique key: printed Gazette citations can collide.
- `seq` is the integer reading-order position within a document and must be unique for that document.
- A citation such as `6(1)(g)` is a human/legal reference, not a database identity.
- Keep OCR diagnostics and human-reviewed overrides separate. A reviewed override takes precedence during ingestion but must not overwrite the original OCR diagnostic.
- Do not create obligations from clauses whose document or clause verification status does not satisfy the verification policy.
- In particular, **do not build or activate Legal Metrology 2011 standard-pack-size obligations from Schedule II while that table remains `ocr_pending_review`**.

---

## 2. Architecture and Current Implementation Status

| Layer | Main location | Status | Responsibility |
|---|---|---|---|
| Configuration | `app/config.py` | Implemented | Environment-backed application settings |
| API foundation | `app/main.py` | Scaffolded | FastAPI application and health endpoint |
| Database | `app/db/` | Scaffolded | Async SQLAlchemy session and core relational models |
| PDF block extraction | `app/ingestion/blocks.py` | Implemented | Native text blocks, language identification, reading order, Gazette furniture handling |
| Page routing and OCR | `app/ingestion/page_router.py` | Implemented | Page classification, OCR routing, table/figure extraction, OCR cleanup and review overrides |
| Legal hierarchy | `app/ingestion/hierarchy.py` | Implemented | Rules, sub-rules, clauses, provisos, explanations, schedules, table attachment and multi-page stitching |
| OCR integration | `app/integrations/gemini_ocr.py` | Implemented | Cached Gemini OCR, OCR validation, Tesseract fallback |
| PDF ingestion CLI | `scripts/ingest_pdf.py` | Implemented | PDF-to-JSON/assets pipeline and validation |
| LM 2011 review overrides | `scripts/apply_lm2011_review.py` | Implemented | Apply human-reviewed page text before re-ingestion |
| Clause validator | `scripts/validate_clauses.py` | Implemented | Coverage, numbering, table, markup, and OCR-integrity checks |
| DB loader | `scripts/load_clauses.py` | Next | Idempotently persist parsed records and assets |
| Verification gate | `scripts/verify_clauses.py` | Next | Promote reviewed records with audit logging |
| Obligation engine | `app/rules/` | Planned | Deterministic legal-rule evaluation |
| Vision quality gate | `app/vision/quality.py` | Planned | OpenCV resolution, blur, and glare checks |
| Multi-view extractor | `app/vision/extractor.py` | Planned | Structured label-fact extraction across package views |
| Inspection API | `app/api/v1/inspections.py` | Planned | Run extraction and evaluation, persist findings and audit events |

### Target request flow

```text
Package photos
    |
    v
OpenCV image-quality gate
    |
    v
Multi-view VLM fact extraction
    |
    v
Structured LabelFacts + evidence
    |
    v
Applicability filtering
    |
    v
Deterministic obligation evaluation <---- Verified legal corpus
    |
    v
PASS / FAIL / NEEDS_REVIEW / NOT_APPLICABLE
    |
    v
Findings + AuditLog + source-clause traceability
```

The target flow is documented here as the intended architecture. The vision, obligation, and inspection layers are not represented as complete in the current project status below.

---

## 3. Technology Stack

| Area | Technology |
|---|---|
| Runtime | Python 3.11+ |
| API foundation | FastAPI |
| Database | PostgreSQL 16 + `pgvector` |
| ORM and migrations | SQLAlchemy async + Alembic |
| PDF processing | PyMuPDF (`pymupdf`) |
| OCR | Gemini OCR with disk caching and human-review overrides; Tesseract fallback |
| Planned image quality | OpenCV |
| Planned visual extraction | Gemini Vision / VLM |
| Testing | pytest |
| CI | GitHub Actions |
| Local services | Docker Compose |

---

## 4. Repository Structure

The tree below describes the current foundation. Roadmap-only modules are listed separately in the architecture table above and are not shown as implemented files.

```text
checker/
├── app/
│   ├── db/
│   │   ├── models.py                 # Source, Document, Clause, ClauseAsset,
│   │   │                             # Obligation, Finding, AuditLog models
│   │   └── session.py                # Async SQLAlchemy engine and session
│   ├── ingestion/
│   │   ├── blocks.py                 # Native block extraction and language helpers
│   │   ├── page_router.py            # Page routing, OCR, tables, figures, overrides
│   │   └── hierarchy.py              # Citation hierarchy and table attachment
│   ├── integrations/
│   │   └── gemini_ocr.py             # Cached Gemini OCR and Tesseract fallback
│   ├── config.py                     # Settings and environment configuration
│   └── main.py                       # FastAPI application and health endpoint
├── migrations/                       # Alembic migrations
├── scripts/
│   ├── ingest_pdf.py                 # PDF ingestion CLI
│   ├── validate_clauses.py           # Parsed-corpus integrity validator
│   └── apply_lm2011_review.py        # Apply LM 2011 human-reviewed overrides
├── tests/
│   ├── test_hierarchy.py             # Hierarchy and table-stitching tests
│   ├── test_page_router.py            # Routing, OCR, and asset tests
│   └── test_lm2011_golden.py          # LM 2011 golden/regression tests
├── FoodLaws/                         # Input regulatory PDFs
├── build/                            # Generated JSON artifacts
├── clause_assets/                    # Extracted assets and OCR review files
├── docker-compose.yml                # PostgreSQL + pgvector service
├── alembic.ini
├── .env                              # Local secrets/config; do not commit
└── README.md
```

Generated build files, OCR caches, extracted assets, and local secrets should be handled according to repository `.gitignore` rules. Do not commit API keys or production credentials.

---

## 5. Regulatory Corpus: Ingestion Status

The following counts are the current project-reported build counts. Re-run ingestion and validation when the source PDF, parser, OCR output, or review override changes.

| Regulation | Source PDF | Extraction | Reported records | Status |
|---|---|---|---:|---|
| FSSAI Packaging Regulations, 2018 | `Fassai_packaging_rules.pdf` | Native digital text; English pages parsed and Hindi pages skipped | 64 | `native_unreviewed` |
| FSSAI Labelling and Display Regulations, 2020 | `Fassai_ad_label_claims.pdf` | Native digital text; English pages parsed and Hindi pages skipped | 276 | `native_unreviewed` |
| Legal Metrology (Packaged Commodities) Rules, 2011 | `TheLegalMetrologicalAct2011.pdf` | Gemini OCR plus human-reviewed page overrides | 276 | `ocr_pending_review` |

### FSSAI Packaging Regulations, 2018

- 20 pages processed: 10 English text pages and 10 Hindi pages skipped.
- 64 records reported: 1 preamble, 58 provisions, and 5 tables.
- Five schedules identified.
- Verification status: `native_unreviewed`.

### FSSAI Labelling and Display Regulations, 2020

- 48 pages processed: 22 English text pages and 26 Hindi pages skipped.
- 276 records reported: 1 preamble, 268 provisions, and 7 tables.
- Regulations 1–13 and Schedules I–II are included in the current parsed corpus.
- A printed citation collision on page 46 is handled using document identity and `seq`; do not enforce citation uniqueness.
- Verification status: `native_unreviewed`.

### Legal Metrology (Packaged Commodities) Rules, 2011

- English pages 37–83 were routed; page 83 is intentionally skipped by the current reproducible command because it contains Form B / Gazette closing material.
- 276 records reported: 1 preamble, 261 provisions, and 14 tables.
- Rules 1–34 and Schedules I–VII are represented in the current parsed hierarchy.
- Schedule II's pack-size table is stitched across pages 73–75, but structural parsing success is not proof that every cell is accurate.
- **Verification status remains `ocr_pending_review`. Do not create executable obligations from Schedule II until a reviewer confirms the complete table, including the Baby food row and the complete Mineral water row.**
- Schedule V's sampling table and the Form B omission should remain documented review items.

#### LM 2011 source metadata

| Field | Value |
|---|---|
| Notification | G.S.R. 202(E) |
| Date | 7 March 2011 |
| Signatory | Rakesh Kacker, Spl. Secy. |
| File number | F. No. WM-9(6)/2010-Pt. |
| Page 83 | Form B / Gazette closing material; intentionally skipped and documented |

Manually maintained metadata must be checked against the source Gazette before being used as authoritative source metadata.

---

## 6. Parsing and Data-Integrity Features

The ingestion layer has been hardened for common Gazette/PDF extraction failures:

- **Reading order:** records carry an integer `seq` in document reading order.
- **Stable identity:** the persistence key is `(document_sha256, seq)`; citation remains a non-unique lookup field.
- **Language-aware routing:** page classification distinguishes English, Hindi, mixed, unknown, native text, scanned, garbled, and review states.
- **OCR handling:** Gemini OCR output is cached; validated human-reviewed overrides take precedence without replacing raw diagnostics.
- **Markdown/table cleanup:** wrapped OCR Markdown rows and unpiped headers are normalized before table splitting; table markers preserve page/table position for attachment.
- **Text cleanup:** OCR cleanup handles multi-line Markdown bold markers, HTML line-break tags, Gazette furniture, and simple LaTeX expressions.
- **Hierarchy:** rules, sub-rules, nested clauses, provisos, explanations, Roman-numeral schedules, ordinal schedule headings, and sequential schedule sections are parsed into a hierarchy.
- **Table stitching:** tables can continue across page boundaries and remain attached to their legal parent.
- **Visual assets:** extracted logos and symbols are represented as clause assets where detected.

The validator is a structural safety net, not a substitute for visually reviewing OCR-derived tables and legal text.

---

## 7. Local Setup

### Requirements

- Python 3.11 or newer
- Docker and Docker Compose
- Git
- A Gemini API key for Gemini OCR routes

### 7.1 Clone and activate the environment

```bash
git clone <your-repository-url>
cd checker

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If the repository uses a different dependency installation workflow, follow its committed dependency lock/configuration files.

### 7.2 Configure environment variables

Create a local `.env` file in the repository root. Keep it out of version control.

```dotenv
DATABASE_URL=postgresql+asyncpg://checker:checker@localhost:5433/checker
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
```

Use the variable names expected by `app/config.py`. Never put real secrets in this README or commit them to Git.

### 7.3 Start PostgreSQL and apply migrations

```bash
docker compose up -d
docker compose exec -T db pg_isready -U checker -d checker
alembic upgrade head
```

The local PostgreSQL service is expected to be exposed on port `5433` according to the current development configuration. Confirm the service name and port in `docker-compose.yml` and `app/config.py` if your local setup differs.

---

## 8. Reproduce the Current PDF Builds

Activate `.venv` before running these commands. The commands below reproduce the current ingestion outputs; they do not promote any document to a verified status.

### 8.1 FSSAI Packaging Regulations, 2018

```bash
python -u -m scripts.ingest_pdf FoodLaws/Fassai_packaging_rules.pdf \
    --hindi-mode skip \
    --asset-dir clause_assets/packaging \
    --json build/packaging/page_routing.json \
    --clauses-json build/packaging/parsed_clauses.json \
    --validate --expected-schedules 5
```

### 8.2 FSSAI Labelling and Display Regulations, 2020

```bash
python -u -m scripts.ingest_pdf FoodLaws/Fassai_ad_label_claims.pdf \
    --hindi-mode skip \
    --asset-dir clause_assets/labelling_p0 \
    --json build/labelling_p0/page_routing.json \
    --clauses-json build/labelling_p0/parsed_clauses.json \
    --validate --rule-range 1-13 --expected-schedules 2
```

### 8.3 Legal Metrology (Packaged Commodities) Rules, 2011

Apply reviewed OCR overrides before ingestion:

```bash
python -m scripts.apply_lm2011_review

python -u -m scripts.ingest_pdf FoodLaws/TheLegalMetrologicalAct2011.pdf \
    --hindi-mode skip --pages 37-83 --skip-pages 83 \
    --asset-dir clause_assets/lm2011 \
    --json build/lm2011/page_routing.json \
    --clauses-json build/lm2011/parsed_clauses.json \
    --validate --rule-range 1-34 --expected-schedules 7
```

**Important:** a successful validator run confirms configured structural checks only. LM 2011 remains `ocr_pending_review` until the designated review process is completed. Do not treat a passing structural validation as human legal/OCR verification.

---

## 9. Tests and Validation

Run the complete test suite from the repository root:

```bash
python -m pytest -q
```

Run focused ingestion tests when changing PDF routing or hierarchy parsing:

```bash
python -m pytest tests/test_page_router.py tests/test_hierarchy.py tests/test_lm2011_golden.py -q
```

The current project status reports **72 passing tests**. This is the reported baseline, not a guarantee that a different checkout or later change will produce the same result. Always use the output from your local test run as the source of truth.

The validator should fail the build for configured integrity errors such as:

- Missing rule numbers or incorrect expected schedule count.
- Duplicate records where the validator's duplicate policy applies.
- Non-unique `seq` values within a document.
- Table Markdown leaking into ordinary prose.
- Degenerate one-row tables or malformed table structure.
- Excluded OCR-review/failed pages when the build policy disallows them.
- Residual illegible or unprocessed LaTeX markers.

Review the validator's actual checks before relying on a particular failure condition; the validator cannot establish that OCR has interpreted a legal table correctly.

---

## 10. Database and Embedding Strategy

### Planned database loading

The next persistence stage is `scripts/load_clauses.py`. It should idempotently load:

- `Source` and `Document` metadata;
- `Clause` rows keyed by `(document_sha256, seq)`;
- `ClauseAsset` rows and their source/page references;
- verification status and provenance metadata.

The loader must be safe to rerun. It must not create duplicate clauses or overwrite verified human-review metadata with an unreviewed ingestion result.

### Embedding model decision

The embedding model and dimension must be fixed before the first production embedding write. The current recommendation for a new implementation is:

```text
Model:       gemini-embedding-2
Dimensions:  768
Storage:     pgvector vector(768)
Distance:    cosine
Index:       HNSW (when corpus size/query volume justifies approximate indexing)
```

`gemini-embedding-001` at 768 dimensions is a valid text-only alternative. Do not mix embeddings from different model families in the same retrieval space. If the team selects a different model after vectors have been generated, re-embed the complete corpus and queries with the same model/configuration.

The standard pgvector `vector` type supports HNSW/IVFFlat indexing up to 2,000 dimensions; `768` is within that limit. See the [pgvector indexing documentation](https://github.com/pgvector/pgvector#hnsw) and [Google's Gemini Embeddings documentation](https://ai.google.dev/gemini-api/docs/embeddings).

Example SQL for the intended 768-dimensional index:

```sql
CREATE INDEX IF NOT EXISTS ix_clauses_embedding_hnsw
ON clauses
USING hnsw (embedding vector_cosine_ops);
```

Before implementing the loader, confirm that the SQLAlchemy model and applied Alembic schema both use `vector(768)`. If an earlier migration has already been applied with another dimension (for example, `vector(1024)`), create a new migration; do not silently edit an already-applied migration. Since embedding generation is not yet part of the confirmed current baseline, keep embedding writes disabled until this schema/configuration decision is completed.

### Retrieval is not legal evaluation

Vector similarity can help retrieve candidate clauses. A final compliance verdict must come from explicit obligation rules, applicability filters, version dates, and structured facts—not from the nearest embedding or a generated legal summary.

---

## 11. Verification and Compliance Engine Roadmap

### Step 1 — Idempotent corpus loader

Implement `scripts/load_clauses.py` to persist source documents, clauses, and assets. Add a dry-run mode and tests for idempotency, transaction rollback, document identity, and stable `seq` handling.

### Step 2 — Verification gate

Implement `scripts/verify_clauses.py` with reviewer identity, dry-run support, document/citation/sequence filters, and append-only audit events. The intended transitions are:

```text
native_unreviewed  -> native_verified
ocr_pending_review -> ocr_verified
```

Only verified clauses should be eligible for executable obligation authoring. The gate should preserve the source document hash and reviewer/action metadata.

### Step 3 — Deterministic obligation authoring

Create atomic obligations with:

- Explicit rule identifier and statutory `Clause` reference;
- Product/category applicability;
- Valid-from and valid-to dates;
- Required fact and comparison logic;
- Exemption conditions;
- Expected outcome and evidence requirements.

Start with a small, reviewed set of requirements. Do not build Legal Metrology Schedule II standard-pack-size obligations until its table has been manually verified and the relevant clauses have passed the verification gate.

### Step 4 — Package-image quality and extraction

Implement the planned OpenCV gate for minimum dimensions, blur/sharpness, and glare/overexposure. After quality checks pass, extract structured facts from multiple views such as `front`, `back`, `nutrition`, and `side`. Preserve view, bounding-box, confidence, and source-image references for each fact.

### Step 5 — Inspection API and audit trail

Expose a versioned inspection endpoint after the rule engine and persistence path are ready. The intended workflow is:

```text
upload views -> quality gate -> fact extraction -> fact merge
             -> applicable obligations -> deterministic evaluation
             -> Finding + AuditLog persistence -> response
```

The result vocabulary should distinguish `PASS`, `FAIL`, `NEEDS_REVIEW`, and `NOT_APPLICABLE`. Insufficient image evidence or ambiguous extracted facts should not be silently converted into a legal pass.

---

## 12. Operational Guardrails

- Keep `.env`, API keys, credentials, and personally identifying inspection data out of Git.
- Pin dependency versions and review upgrades to OCR, PDF, database, and embedding libraries.
- Store the source PDF hash and ingestion/configuration provenance with every document build.
- Preserve raw OCR output and reviewed overrides for auditability.
- Never silently overwrite an applied Alembic migration.
- Keep legal source version and validity dates explicit; amendments may change obligations over time.
- Log API failures and ingestion errors without logging secrets or unnecessary user-uploaded image content.
- Treat `NEEDS_REVIEW` as a valid safe outcome when evidence is incomplete or uncertain.

---

## 13. References

- [Legal Metrology (Packaged Commodities) Rules, 2011](https://consumeraffairs.nic.in/)
- [FSSAI official regulations and notices](https://www.fssai.gov.in/)
- [Gemini Embeddings documentation](https://ai.google.dev/gemini-api/docs/embeddings)
- [pgvector documentation](https://github.com/pgvector/pgvector)
- [FastAPI documentation](https://fastapi.tiangolo.com/)
- [SQLAlchemy documentation](https://docs.sqlalchemy.org/)

> Regulatory source PDFs and Gazette amendments included in `FoodLaws/` should be treated as the authoritative inputs for ingestion. Verify each source's exact title, notification number, amendment date, and applicability before creating or changing executable obligations.
