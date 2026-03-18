# PDF Sensitive Data Anonymizer

Enterprise-grade desktop application for detecting and irreversibly redacting sensitive data from PDF documents, with native Italian language support.

## Features

- **Multi-level detection**: Pattern/regex with checksum validation + spaCy NER + optional LLM fallback
- **Italian-first**: Codice Fiscale, Partita IVA, IBAN, Italian addresses, phone numbers, license plates, and more
- **Case-insensitive**: Works on UPPERCASE, lowercase, and mixed-case documents (common in Italian admin/OCR docs)
- **Irreversible redaction**: Uses PyMuPDF's content-stream removal — not a cosmetic overlay
- **Adaptive OCR**: Tesseract OCR only on pages/regions without native text
- **Post-redaction verification**: Automatically checks for text leaks, metadata, annotations, form fields
- **Audit reports**: JSON + HTML reports with full entity provenance and verification results
- **Desktop GUI**: Clean PySide6 interface with drag & drop, entity table, progress tracking
- **Batch processing**: Process multiple PDFs with per-file error handling
- **Three policy modes**: Strict / Balanced / Conservative

## Quick Start

### Prerequisites

- Python 3.10+
- (Optional) Tesseract OCR installed and on PATH — needed only for scanned PDFs
- (Optional) spaCy Italian model — needed for NER detection

### Installation

```bash
# Clone the repository
git clone <repository-url>
cd pdf-anonymizer

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/Mac

# Install dependencies
pip install -r requirements.txt

# (Optional) Install spaCy Italian model for NER
python -m spacy download it_core_news_lg
```

### Run the GUI

```bash
python -m app.main
# or
python scripts/run.py
```

### Run from CLI

```bash
python scripts/run_cli.py document.pdf -m balanced -o output/
python scripts/run_cli.py *.pdf -m strict --no-ocr
```

## Architecture

```
app/
├── gui/              # PySide6 desktop interface
├── core/
│   ├── ingestion/    # PDF loading, validation, classification
│   ├── pdf/          # Text extraction with coordinates (PyMuPDF)
│   ├── ocr/          # Adaptive Tesseract OCR
│   ├── layout/       # Document structure analysis
│   ├── detection/    # Pattern + NER + composite detection
│   ├── resolution/   # Entity grouping and deduplication
│   ├── policy/       # Redaction decision engine
│   ├── redaction/    # Irreversible PDF redaction
│   ├── verification/ # Post-redaction leak checking
│   └── reporting/    # JSON + HTML audit reports
├── models/           # Pydantic domain models (Document IR, entities, config)
├── services/         # Pipeline orchestrator
├── config/           # Configuration loading
└── utils/            # Text normalization, validators, hashing
```

Core engine is completely independent of the GUI.

## Configuration

Edit `config.yaml` to customize behavior:

```yaml
policy_mode: balanced  # strict | balanced | conservative

ocr:
  enabled: true
  adaptive: true        # Only OCR pages without native text
  language: ita
  min_confidence: 40

detection:
  patterns_enabled: true
  ner_enabled: true
  llm_enabled: false    # Disabled by default

redaction:
  style: black_box      # black_box | placeholder_text
  color: [0, 0, 0]
```

### Policy Modes

| Mode | Threshold | Behavior |
|------|-----------|----------|
| **Strict** | 0.3 | Aggressive. Minimizes false negatives. Always redacts valid structured data even at low confidence. |
| **Balanced** | 0.5 | Good trade-off. Partial redaction for borderline detections. |
| **Conservative** | 0.7 | Only high-confidence detections. Skips invalid (checksum-failed) entities. |

## Detection Capabilities

### Pattern-Based (with validation)

| Entity | Format | Validation |
|--------|--------|------------|
| Codice Fiscale | 16 chars alphanumeric | Checksum algorithm |
| Partita IVA | 11 digits | Luhn variant |
| IBAN | IT + 25 chars | mod-97 (ISO 13616) |
| Email | standard | Format validation |
| Phone | Italian formats | Prefix + length check |
| License Plate | AA 000 AA | Format validation |
| Date of Birth | Italian date formats | Context-aware |
| Place of Birth | With Italian context | Context-aware |
| Addresses | Via/Piazza/Corso/... | Italian prefix patterns |
| Document Numbers | CI/Passaporto/Patente | Context-aware |
| Policy Numbers | N° polizza/sinistro/pratica | Context-aware |

### NER-Based (spaCy)

- Person names (PER)
- Locations (LOC, GPE)
- Handles uppercase via title-case preprocessing

### Case Handling

All detection operates case-insensitively:
- Regex patterns use `re.IGNORECASE`
- NER processes both original and title-cased text
- Entity resolution normalizes case for grouping
- "MARIO ROSSI", "mario rossi", "Mario Rossi" → same entity

## Redaction Security

The redaction engine uses PyMuPDF's `add_redact_annot()` + `apply_redactions()`:

1. **Content removal**: Text is physically removed from the PDF content stream
2. **Image handling**: Images under redaction areas are removed
3. **Metadata cleanup**: Author, subject, keywords cleared
4. **Annotation removal**: All annotations deleted
5. **Form field cleanup**: Form field values cleared
6. **Garbage collection**: Maximum PDF cleanup on save

This is **not** an overlay — the original content is irrecoverable.

## Post-Redaction Verification

Automatic verification checks:

1. **Text leak detection**: Re-extracts text from output PDF, searches for entity strings
2. **Metadata check**: Verifies sensitive metadata fields are empty
3. **Annotation check**: Confirms no annotations remain
4. **Form field check**: Verifies form fields have no values

Verification results are included in the audit report.

## Reports

Each processed file generates:

- **JSON report**: Machine-readable with full entity details, hashes, verification results
- **HTML report**: Human-readable with summary statistics, entity table, verification status

## Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test modules
pytest tests/test_validators.py
pytest tests/test_patterns.py
pytest tests/test_pipeline.py
```

## Troubleshooting

### "No Italian spaCy model found"
```bash
python -m spacy download it_core_news_lg
```

### "pytesseract not available"
Install Tesseract OCR:
- Windows: Download from https://github.com/UB-Mannheim/tesseract/wiki
- Add to PATH
- Install Italian language data

### "PDF is encrypted"
Provide the password when prompted, or use CLI with appropriate options.

### Low OCR confidence warnings
- Ensure Tesseract is installed with Italian language pack
- Try increasing DPI in config (`ocr.dpi: 300` or higher)
- Check scan quality

## Dependencies

| Package | Purpose |
|---------|---------|
| PyMuPDF | PDF extraction + irreversible redaction |
| PySide6 | Desktop GUI |
| pydantic | Data models + config validation |
| spaCy | NER (Named Entity Recognition) |
| pytesseract | OCR (via Tesseract) |
| Pillow | Image processing for OCR |
| Jinja2 | HTML report templates |
| PyYAML | Configuration files |
| structlog | Structured logging |

## Roadmap

- [ ] PDF page preview with highlighted entities in GUI
- [ ] Pseudonymization with consistent fake data generation
- [ ] Custom entity type definitions via config
- [ ] Fine-tuned NER model for insurance/legal domain
- [ ] EasyOCR as alternative OCR engine
- [ ] LLM fallback integration (local models via Ollama)
- [ ] PyInstaller packaging for single-exe distribution
- [ ] Batch scheduling and watch-folder mode
- [ ] Multi-language support beyond Italian
- [ ] Table-aware detection for structured documents
- [ ] PDF/A output compliance option

## License

MIT
