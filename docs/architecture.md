# PDF Anonymizer — Architecture Document

## Overview

The PDF Anonymizer is a desktop application for detecting and irreversibly redacting sensitive data from PDF documents, with primary focus on Italian administrative, insurance, and legal documents.

## Architecture Principles

1. **Document-centric pipeline**: Processing revolves around a Document Intermediate Representation (IR), not raw text
2. **Modular detection**: Multiple detection strategies combined, not a single approach
3. **Irreversible redaction**: PyMuPDF's content-stream removal, not overlay-based
4. **Verification-by-default**: Every redaction is automatically verified
5. **Separation of concerns**: Core engine is fully independent of GUI

## System Components

```
┌─────────────────────────────────────────────────────┐
│                     GUI (PySide6)                     │
│  File selection, settings, entity table, progress     │
└──────────────────────┬──────────────────────────────┘
                       │ uses
┌──────────────────────▼──────────────────────────────┐
│              Pipeline Orchestrator                    │
│  Coordinates all stages, progress callbacks           │
└──┬──┬──┬──┬──┬──┬──┬──┬──┬──────────────────────────┘
   │  │  │  │  │  │  │  │  │
   ▼  ▼  ▼  ▼  ▼  ▼  ▼  ▼  ▼
┌────┐┌────┐┌───┐┌──────┐┌─────────┐┌──────────┐┌──────┐┌────────┐┌──────────┐
│Load││Ext.││OCR││Layout││Detection││Resolution││Policy││Redact. ││Verifica. │
│    ││    ││   ││      ││         ││          ││      ││        ││          │
│PDF ││Text││   ││      ││Pattern  ││Entity    ││Mode  ││PyMuPDF ││Text leak │
│val.││+bb ││Tes││Block ││NER      ││grouping  ││rules ││redact  ││Metadata  │
│    ││    ││ser││class ││Composite││          ││      ││annots  ││Annots    │
└────┘└────┘└───┘└──────┘└─────────┘└──────────┘└──────┘└────────┘└──────────┘
```

## Document IR

The Document IR is the central data structure:

```
DocumentIR
├── source_path, file_hash
├── document_type (native/scanned/hybrid)
├── metadata
├── pages[]
│   ├── PageIR
│   │   ├── blocks[]
│   │   │   ├── TextBlock
│   │   │   │   ├── lines[]
│   │   │   │   │   ├── TextLine
│   │   │   │   │   │   ├── spans[]
│   │   │   │   │   │   │   ├── TextSpan
│   │   │   │   │   │   │   │   ├── text (original)
│   │   │   │   │   │   │   │   ├── text_normalized
│   │   │   │   │   │   │   │   ├── bbox (coordinates)
│   │   │   │   │   │   │   │   ├── font info
│   │   │   │   │   │   │   │   └── char_offset_map
│   │   ├── image_regions[]
│   │   ├── has_native_text, needs_ocr
```

## Detection Pipeline

Multi-level detection combining:

1. **Pattern Detector**: Regex + checksum validation for structured Italian data (CF, P.IVA, IBAN, email, phone, addresses, plates, dates). All patterns are case-insensitive and OCR-noise tolerant.

2. **NER Detector**: spaCy Italian model (`it_core_news_lg`) for person names, locations. Handles uppercase text via title-case preprocessing fallback.

3. **Composite Detector**: Merges results, resolves overlaps, boosts confidence for multi-source detections.

## Key Technical Decisions

### Why PyMuPDF for redaction?
- `add_redact_annot()` + `apply_redactions()` physically removes content from the PDF content stream
- Not a cosmetic overlay — the original text is deleted
- Supports coordinate-based operations with bbox precision
- Also handles metadata cleanup, annotation removal

### Why spaCy (not a generic LLM)?
- Deterministic, reproducible results
- Works offline (no data leaves the machine)
- Italian model available and performant
- Sub-second processing per page
- LLM is optional fallback only

### Why PySide6?
- Most mature Python Qt binding
- Professional widget set
- Excellent Windows support
- Straightforward packaging with PyInstaller
- Native look and feel

### Case-insensitivity strategy
- All regex patterns use `re.IGNORECASE`
- Text normalization produces lowercase with offset mapping
- NER receives both original and title-cased text
- Entity resolution compares normalized (lowercased) forms
- Name matching is order-independent ("Mario Rossi" = "Rossi Mario")

## Trade-offs

| Decision | Benefit | Cost |
|----------|---------|------|
| PyMuPDF over pdf-redactor | True content removal | Larger dependency |
| spaCy Italian model | Offline, fast, deterministic | Requires model download (~500MB) |
| No mandatory LLM | Privacy, speed, reliability | May miss highly contextual entities |
| Black-box redaction default | Maximum security | Less readable than pseudonymization |
| Verification always-on | Catches redaction failures | Slight performance overhead |

## Residual Risks

1. **OCR quality**: Low-quality scans may produce garbled text that defeats detection
2. **NER coverage**: spaCy Italian model may miss unusual names or rare entity formats
3. **Embedded images**: Text within raster images that is not OCR'd won't be detected
4. **Font encoding**: Some PDFs use custom encodings that may produce extraction artifacts
5. **Cross-page entities**: An entity split across a page break may not be fully matched

## Extension Points

- Additional detector implementations (plug in via `BaseDetector` interface)
- Custom pattern rules via configuration
- Alternative OCR engines (e.g., EasyOCR, Google Vision)
- LLM integration for ambiguous cases
- Fine-tuned NER models for specific domains
- Additional output formats (DOCX, redaction overlay preview)
