# Resume Data Extraction from PDF Files

Extract structured data from PDF resumes using OCR and LLM-based approaches.

## Author
A. N. M. Sajedul Alam

## Features

- **OCR Pipeline**: Uses EasyOCR + spaCy NER for text extraction and entity recognition
- **LLM Pipeline**: Uses Google Gemini API for semantic extraction to JSON format
- Outputs structured YAML/JSON suitable for HR systems

## Project Structure

```
├── src/                    # Source code
│   ├── ocr_pipeline.py     # OCR-based extraction
│   ├── gemini_pipeline.py  # Gemini LLM-based extraction
│   └── __init__.py
├── notebooks/              # Jupyter notebooks
│   └── analysis.ipynb      # Development and analysis notebook
├── data/
│   ├── input/              # Input PDF resumes
│   └── output/             # Extracted data (JSON/YAML)
├── logs/                   # Application logs
├── docs/                   # Documentation
│   └── ARCHITECTURE.md     # Detailed architecture docs
├── .env.example            # Environment template
└── requirements.txt        # Python dependencies
```

## Setup

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   python -m spacy download en_core_web_sm
   ```

2. **Install Poppler** (required for PDF to image conversion):
   - Windows: Download from [poppler releases](https://github.com/osber/poppler/releases)
   - macOS: `brew install poppler`
   - Linux: `apt-get install poppler-utils`

3. **Configure API key** (for Gemini pipeline):
   ```bash
   cp .env.example .env
   # Edit .env and add your GEMINI_API_KEY
   ```

## Usage

### OCR Pipeline
```python
from src.ocr_pipeline import main
results = main('path/to/resume.pdf')
```

### Gemini Pipeline
```python
from src.gemini_pipeline import process_cvs
process_cvs()  # Processes all PDFs in data/input/
```

## Important Notes

- Works only with English language resumes
- Sample resumes are collected from the web for testing purposes
- See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed architecture documentation
