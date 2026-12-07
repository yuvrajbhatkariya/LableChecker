# Food Label Verifier — regulatory PDF ingestion

This package is the small, organized ingestion foundation for the project. It keeps
PDF extraction, OCR provider calls, hierarchy parsing, and the CLI in separate places
without introducing service layers or abstractions that are not needed yet.

## Project layout

```text
app/
├── config.py                    # .env loading and typed application settings
├── integrations/
│   └── gemini_ocr.py            # Gemini API, local OCR adapter, cache and OCR validation
├── prompts/
│   └── pdf_ocr.md               # OCR prompt and its purpose
└── ingestion/
    ├── blocks.py                # Native PDF text blocks, language labels, overprint cleanup
    ├── page_router.py            # Page classification, OCR routing, figures and tables
    └── hierarchy.py             # Chapter/regulation/clause parser
scripts/
└── ingest_pdf.py                # Runs routing and hierarchy parsing end to end
tests/
├── test_ocr.py
├── test_page_router.py
└── test_hierarchy.py
.env.example
.gitignore
pyproject.toml
requirements.txt
requirements-dev.txt
requirements-ocr-local.txt
```

## 1. Environment

From the repository root:

```bash
cp .env.example .env
```

Set `GEMINI_API_KEY` in `.env`. Keep `.env` out of Git; `.gitignore` already excludes it.

Install core dependencies:

```bash
python -m pip install -r requirements.txt
```

Install test dependencies:

```bash
python -m pip install -r requirements-dev.txt
```

For the optional local Tesseract backend:

```bash
python -m pip install -r requirements-ocr-local.txt
```

The Tesseract executable and Hindi/English language data must also be installed at OS level.
Check them with:

```bash
tesseract --version
tesseract --list-langs
```

## 2. Run tests

```bash
python -m pytest -q
```

The test suite uses synthetic PDFs and injected OCR responses. It does not make Gemini
requests and does not validate your real regulatory PDFs.

## 3. Run the real PDF ingestion pipeline

Run from the repository root:

```bash
python -m scripts.ingest_pdf FoodLaws/Fassai_ad_label_claims.pdf
```

Optional arguments:

```bash
python -m scripts.ingest_pdf FoodLaws/your_file.pdf \
    --hindi-mode ocr \
    --ocr-backend gemini \
    --asset-dir clause_assets \
    --json build/page_routing.json \
    --clauses-json build/parsed_clauses.json
```

To use local Tesseract instead:

```bash
python -m scripts.ingest_pdf FoodLaws/your_file.pdf --ocr-backend tesseract
```

### Exit codes

- `0`: ingestion completed without pages requiring manual review.
- `1`: reports were written, but one or more OCR/transcription or mixed pages need human review, or OCR failed.
- `2`: input/configuration/runtime failure prevented normal ingestion.

The CLI writes both reports even when some pages need review. OCR transcriptions are draft evidence and cause exit code 1 until human verification.

## 4. Outputs

- `build/page_routing.json`: page text, status, language, warnings, tables, figure metadata and source hash.
- `build/parsed_clauses.json`: hierarchy records from native or accepted OCR text.
- `build/ocr_cache/`: Gemini transcriptions keyed by image, model and prompt content.
- `clause_assets/<safe-file-name>_<sha-prefix>/`: figure crops and rejected/review OCR text.

OCR pages are labelled as transcriptions and are not automatically legally approved.
Pages with `ocr_review`, `ocr_failed`, or unresolved `mixed_review` status are excluded
from `hierarchy.parse()` by default. Review text is retained in the page JSON and, where
applicable, in `clause_assets` for inspection.

Schedules are represented as `schedule` records so their numbered table cells are not
misread as regulations. Native and OCR tables remain in `page_routing.json` as structured
rows; a later chunker should turn those table rows into searchable schedule chunks.

## 5. Important design choices

- The default `--hindi-mode ocr` runs OCR on every Hindi body page, even when a
  Unicode text layer exists. This is deliberate: a PDF can expose Devanagari code
  points while its embedded font mapping still changes the actual printed words.
- `--hindi-mode native` explicitly bypasses Hindi OCR and trusts the embedded text
  layer; use it only after visually validating that particular source PDF.
  `--hindi-mode skip` explicitly omits Hindi pages.
- Running headers and the Gazette masthead are removed from language classification
  and clause parsing, but remain represented in the page report.
- On a mixed transition page, Hindi is OCRed only when its text blocks occupy a
  distinct vertical region. The English translation is retained as native text.
  If the regions overlap or cannot be separated, the page is retained for review.
- On a bilingual page, source-review status is language-specific: OCR-derived Hindi
  records require human verification, while native English records on the same page
  are not incorrectly labelled as OCR-derived.
- The OCR validator distinguishes `ok`, `warn`, and `reject`. Warnings are retained
  for human inspection but excluded from hierarchy parsing by default.
- A PDF page render has a pixel ceiling. Oversized pages are rendered at a lower scale
  rather than allocating unbounded memory.
- OCR requests use a disk cache, bounded retries, deterministic generation settings,
  disabled automatic function calling, and a truncation check.
- Repeated header/footer lines are removed only when their position metadata shows
  that they are in a page margin. Legal stems and numbered provisions are protected.
- Native table detection filters text-layout false positives made from wrapped legal
  paragraphs, while preserving ruled tables and wide text tables.
- Rule-number candidates use limited look-ahead; a rejected candidate does not advance
  the accepted rule counter. Ambiguous source layouts still require manual validation.

## 6. Scope and known limitations

This is an ingestion foundation, not a complete legal interpretation system.

- Tables detected by PyMuPDF are stored separately; schedule-table chunking is a later step.
- Same-page bilingual regions that cannot be separated by block position are marked
  for review rather than merged into one language stream.
- OCR output remains a transcription candidate. The legal source image must be checked
  before extracted text is promoted to an authoritative rule or compliance condition.
- Inline Roman markers `(i)`, `(ii)` are structurally ambiguous in some regulations.
  The parser uses the preceding clause's list-introducer wording; ambiguous pages must
  be checked against the PDF before legal rules are approved.
- Image crops are extracted and linked by page/bounding box metadata; this package does
  not yet generate AI descriptions or populate your SQL `clause_asset` table.
- No code here activates legal obligations or produces a compliance verdict.
