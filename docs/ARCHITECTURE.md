# Resume Data Extraction Pipeline Architecture

## Project Overview

This project extracts structured data from PDF resumes using two complementary approaches:
1. **OCR-based extraction** with computer vision and NLP
2. **LLM-based extraction** using Google Gemini API

### Technology Stack

**OCR Pipeline (2.py)**:
- `pdf2image` + `poppler` - PDF to image conversion
- `EasyOCR` - Optical character recognition with beamsearch decoder
- `spaCy` - Named entity recognition (NER)
- `displacy` - Entity visualization
- `PyYAML` - Structured data output

**LLM Pipeline (gemini_extraction.py)**:
- `pypdf` (PdfReader) - Direct PDF text extraction
- `google.genai` - Gemini 2.5-flash API client
- `python-dotenv` - Environment configuration
- `loguru` - Advanced logging

**Shared Dependencies**:
- `loguru` - Structured logging with rotation
- Python 3.12+

---

## Current State: Two Independent Pipelines

### Pipeline 1: OCR-Based Extraction (2.py)

```
┌─────────┐    ┌──────────┐    ┌───────────┐    ┌──────┐    ┌──────────┐
│   PDF   │ -> │ pdf2image│ -> │  EasyOCR  │ -> │spaCy │ -> │   YAML   │
│  Input  │    │ (poppler)│    │(beamsearch)│   │ NER  │    │ template │
└─────────┘    └──────────┘    └───────────┘    └──────┘    └──────────┘
                                     ↓
                              [Text Extraction]
                              • Confidence scores
                              • Bounding boxes
                              • Visual OCR output
                              • Entity visualization
```

**Strengths**:
- ✅ Works offline (no API costs)
- ✅ Provides visual feedback (bounding boxes, entity highlighting)
- ✅ High transparency (can inspect OCR confidence)
- ✅ Good for structured/clean documents

**Weaknesses**:
- ❌ Slower processing (image conversion + OCR)
- ❌ Lower accuracy on handwritten/poor scans
- ❌ Requires poppler installation
- ❌ Limited semantic understanding

**Output Format**: YAML
```yaml
resume:
  personal_information:
    name: "..."
    email: "..."
    phone: "..."
    location: "..."
  skills:
    technical: [...]
  work_experience: [...]
  metadata:
    extraction_method: "OCR + spaCy NER"
    confidence: "medium"
```

---

### Pipeline 2: LLM-Based Extraction (gemini_extraction.py)

```
┌─────────┐    ┌──────────┐    ┌─────────────┐    ┌──────────────┐
│   PDF   │ -> │  pypdf   │ -> │   Gemini    │ -> │ Clean JSON   │
│  Input  │    │PdfReader │    │ 2.5-flash   │    │  Structured  │
└─────────┘    └──────────┘    └─────────────┘    └──────────────┘
                    ↓
              [Text Only]
              • No visual processing
              • Fast text extraction
              • Direct to LLM
```

**Strengths**:
- ✅ High accuracy (semantic understanding)
- ✅ Fast processing
- ✅ Handles complex layouts/handwriting better
- ✅ Self-correcting (fixes OCR-like errors)
- ✅ Structured JSON output

**Weaknesses**:
- ❌ API costs (pay per request)
- ❌ Requires internet connection
- ❌ Less transparent (black box LLM)
- ❌ No visual feedback

**Output Format**: JSON
```json
{
  "personal_information": {
    "name": "...",
    "contact_information": {
      "phone": [...],
      "email": "...",
      "address": "..."
    }
  },
  "professional_summary": "...",
  "work_experience": [...],
  "skills": {
    "technical_skills": [...],
    "soft_skills": [...]
  }
}
```

---

## Proposed Integration Architectures

### Option A: Sequential Fallback (OCR → Gemini on Failure)

```
                                    ┌─────────────┐
                                    │   Success?  │
                                    │  Confidence │
                                    │   > 0.8?    │
                                    └──────┬──────┘
                                           │
                              ┌────────────┴────────────┐
                              │                         │
                            YES                        NO
                              │                         │
                              ▼                         ▼
┌─────────┐    ┌──────────┐    ┌───────────┐    ┌─────────────┐
│   PDF   │ -> │  OCR +   │ -> │   YAML    │    │   Gemini    │
│  Input  │    │  spaCy   │    │  Output   │    │  Fallback   │
└─────────┘    └──────────┘    └───────────┘    └─────────────┘
                                                         │
                                                         ▼
                                                  ┌─────────────┐
                                                  │    JSON     │
                                                  │   Output    │
                                                  └─────────────┘
```

**Use Case**: Cost-effective approach - only use Gemini when OCR struggles

**When to Use Gemini**:
- OCR confidence < 80%
- Failed to extract key fields (name, email, phone)
- Detected handwritten content
- User manually requests fallback

**Pros**:
- ✅ Minimizes API costs
- ✅ Fast for high-quality PDFs
- ✅ Automatic quality detection

**Cons**:
- ❌ Inconsistent output format (YAML vs JSON)
- ❌ Need confidence threshold tuning
- ❌ Poor-quality documents require full reprocessing

---

### Option B: Hybrid Refinement (OCR → Gemini Enhancement)

```
┌─────────┐    ┌──────────┐    ┌───────────┐    ┌─────────────┐    ┌──────────────┐
│   PDF   │ -> │  OCR +   │ -> │   YAML    │ -> │   Gemini    │ -> │ Enhanced     │
│  Input  │    │  spaCy   │    │ Template  │    │  Refine &   │    │ JSON Output  │
└─────────┘    └──────────┘    └───────────┘    │  Structure  │    └──────────────┘
                                                  └─────────────┘
                                                         ↑
                                            Prompt: "Refine this
                                            YAML, fill missing gaps,
                                            fix errors, standardize
                                            format to JSON schema"
```

**Use Case**: Always get best quality - use OCR for extraction, Gemini for refinement

**Gemini Enhancement Prompt**:
```
You are an HR data quality specialist. The following YAML was extracted
via OCR + spaCy NER from a resume. Your task:

1. Fix OCR errors (typos, misrecognized characters)
2. Fill in missing fields (professional summary, soft skills)
3. Standardize date formats
4. Correct entity misclassifications
5. Output clean JSON following this schema: {...}

YAML Input:
{yaml_content}
```

**Pros**:
- ✅ Best accuracy (combines OCR + LLM)
- ✅ Consistent JSON output
- ✅ Fills gaps OCR misses
- ✅ Fixes OCR errors automatically

**Cons**:
- ❌ Higher API costs (every document)
- ❌ Slower (sequential processing)
- ❌ More complex pipeline

---

### Option C: Parallel with Priority Merge

```
                    ┌─────────┐
                    │   PDF   │
                    │  Input  │
                    └────┬────┘
                         │
          ┌──────────────┴──────────────┐
          │                             │
          ▼                             ▼
    ┌──────────┐                 ┌─────────────┐
    │  OCR +   │                 │   Gemini    │
    │  spaCy   │                 │ 2.5-flash   │
    └────┬─────┘                 └──────┬──────┘
         │                              │
         ▼                              ▼
    ┌─────────┐                  ┌─────────────┐
    │  YAML   │                  │    JSON     │
    └────┬────┘                  └──────┬──────┘
         │                              │
         └──────────────┬───────────────┘
                        ▼
                 ┌─────────────┐
                 │   Merger    │
                 │  Algorithm  │
                 │  • Gemini   │
                 │    priority │
                 │  • Conf.    │
                 │    weighting│
                 └──────┬──────┘
                        ▼
                 ┌─────────────┐
                 │   Final     │
                 │   Output    │
                 └─────────────┘
```

**Use Case**: Maximum accuracy - run both, merge with intelligent conflict resolution

**Merge Algorithm**:
1. **For each field**, compare OCR vs Gemini values
2. **Conflict resolution**:
   - If OCR confidence > 95% AND values match → Use OCR
   - If values differ → Use Gemini (LLM semantic understanding)
   - If Gemini found additional data → Add to output
3. **Output**: Combined JSON with metadata about sources

**Pros**:
- ✅ Highest accuracy
- ✅ Fault tolerance (if one fails, other succeeds)
- ✅ Can run in parallel (faster)
- ✅ Confidence metadata for downstream validation

**Cons**:
- ❌ Highest API costs (every document)
- ❌ Most complex implementation
- ❌ Requires conflict resolution logic

---

### Option D: Smart Router (Pre-Classification)

```
┌─────────┐    ┌──────────────┐
│   PDF   │ -> │  Classifier  │
│  Input  │    │ • Image      │
└─────────┘    │   quality    │
               │ • Text       │
               │   density    │
               │ • Handwriting│
               │   detection  │
               └───────┬───────┘
                       │
         ┌─────────────┴─────────────┐
         │                           │
    High Quality              Poor Quality
    Clear Text               Scanned/Handwritten
    Structured               Complex Layout
         │                           │
         ▼                           ▼
   ┌──────────┐              ┌─────────────┐
   │  OCR +   │              │   Gemini    │
   │  spaCy   │              │  (Direct)   │
   └──────────┘              └─────────────┘
```

**Use Case**: Smart routing - choose best pipeline based on PDF characteristics

**Classification Criteria**:
| Metric | OCR Route | Gemini Route |
|--------|-----------|--------------|
| Image DPI | > 200 DPI | < 200 DPI |
| Text extractability | Clean pypdf extract | Scanned image |
| Handwriting detected | No | Yes |
| Layout complexity | Simple/Standard | Complex/Multi-column |
| File size | < 5MB | Any |

**Pros**:
- ✅ Optimized cost/accuracy balance
- ✅ Fast classification (< 1s)
- ✅ Scalable strategy

**Cons**:
- ❌ Requires classifier training/tuning
- ❌ Misclassification risk
- ❌ More upfront development

---

## Comparison Table

| Feature | Option A: Fallback | Option B: Refinement | Option C: Parallel Merge | Option D: Smart Router |
|---------|-------------------|---------------------|-------------------------|----------------------|
| **Accuracy** | Medium-High | Highest | Highest | Medium-High |
| **Cost (API)** | Low | Medium | High | Low-Medium |
| **Speed** | Fast (OCR only) | Medium | Medium (parallel) | Fast |
| **Complexity** | Low | Medium | High | Medium |
| **Consistency** | Inconsistent | Consistent JSON | Consistent JSON | Mixed |
| **Best For** | Budget-conscious | Quality-focused | Mission-critical | Scale/Production |
| **Development Time** | 1 day | 2 days | 3-4 days | 2-3 days |

---

## Recommendations

### For Immediate Implementation: **Option B - Hybrid Refinement**

**Reasoning**:
1. **Best balance** of accuracy and cost
2. **Simple architecture** - linear pipeline, easy to debug
3. **Consistent output** - always JSON format
4. **Incremental improvement** - builds on existing OCR pipeline
5. **Cost-effective** - Gemini 2.5-flash is fast and cheap

**Implementation Steps**:
1. Keep existing `2.py` OCR pipeline as-is
2. Add Gemini refinement step after YAML generation
3. Create refinement prompt template
4. Convert final output to JSON
5. Add confidence scoring to track improvements

### Migration Path

**Phase 1** (Week 1): Hybrid Refinement
- Implement Option B
- Test on 100 sample resumes
- Measure accuracy vs OCR-only

**Phase 2** (Week 2-3): Optimization
- Add confidence thresholds
- Implement selective refinement (only refine low-confidence extractions)
- Move toward Option A architecture

**Phase 3** (Month 2): Smart Routing
- Collect performance data
- Train classifier
- Implement Option D for production scale

---

## Configuration Example

Future unified pipeline configuration (`config.yaml`):

```yaml
pipeline:
  mode: "hybrid_refinement"  # Options: ocr_only, gemini_only, fallback, hybrid_refinement, parallel, smart_router

  ocr:
    enabled: true
    confidence_threshold: 0.8
    decoder: "beamsearch"
    beam_width: 10

  gemini:
    enabled: true
    model: "gemini-2.5-flash"
    api_key_env: "GEMINI_API_KEY"
    refinement_prompt: "prompts/refine_resume.txt"

  output:
    format: "json"  # Options: json, yaml, both
    include_metadata: true
    save_intermediate: false

  fallback:
    trigger_on_low_confidence: true
    confidence_threshold: 0.75
```

---

## Cost Analysis (Gemini 2.5-flash)

**Pricing** (as of 2026):
- Input: $0.075 per 1M tokens
- Output: $0.30 per 1M tokens

**Estimated Resume Processing**:
- Average resume: ~2000 tokens input + 500 tokens output
- Cost per resume: **~$0.0003** (3 cents per 100 resumes)

**Monthly Costs**:
| Volume | Option A (Fallback) | Option B (Refinement) | Option C (Parallel) |
|--------|--------------------|-----------------------|---------------------|
| 100 resumes | $0.02 | $0.03 | $0.06 |
| 1,000 resumes | $0.15 | $0.30 | $0.60 |
| 10,000 resumes | $1.50 | $3.00 | $6.00 |

**Conclusion**: Even Option C (most expensive) costs < $10/month for 10k resumes.

---

## Next Steps

1. **Review this architecture** - Choose preferred integration option
2. **Set up test dataset** - Collect 50-100 diverse resume samples
3. **Implement chosen option** - Start with Option B (recommended)
4. **Measure baseline** - Compare accuracy: OCR-only vs Hybrid vs Gemini-only
5. **Iterate** - Optimize prompts and thresholds based on results

---

## Appendix: File Structure

```
Data-Extraction-from-PDF-files-of-Resume/
├── 2.py                          # OCR pipeline (EasyOCR + spaCy)
├── gemini_extraction.py          # LLM pipeline (Gemini API)
├── ARCHITECTURE.md              # This file
├── .env                         # API keys
├── requirements.txt             # Dependencies
├── cv_pdfs/                     # Input folder
├── cv_results/                  # Output folder (JSON)
├── resume_extracted.yaml        # OCR output (YAML)
├── resume_entities.html         # Entity visualization
├── ocr_pipeline.log             # OCR logs
└── gemini_extraction.log        # Gemini logs
```

---

**Last Updated**: 2026-01-16
**Status**: Architecture Design Complete - Ready for Implementation
**Recommended Approach**: Option B - Hybrid Refinement
