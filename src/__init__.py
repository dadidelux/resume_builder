# Resume Data Extraction Package
"""
This package provides tools for extracting structured data from PDF resumes using:
- OCR-based extraction (ocr_pipeline.py)
- LLM-based extraction with Google Gemini (gemini_pipeline.py)
"""

from .ocr_pipeline import main as ocr_extract
from .gemini_pipeline import process_cvs as gemini_extract

__all__ = ['ocr_extract', 'gemini_extract']
