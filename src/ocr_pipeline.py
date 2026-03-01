"""
Simple PDF OCR Implementation - Quick Start
Direct translation of the original code with minimal enhancements
"""

from pdf2image import convert_from_path
import easyocr
import numpy as np
from PIL import Image, ImageDraw
from IPython.display import display
from loguru import logger
import spacy
from spacy import displacy
import yaml
import re
import os

# Get project root directory (parent of src/)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def draw_boxes(image, bounds, color='yellow', width=2):
    """
    Draw bounding boxes on image

    Args:
        image: PIL Image object
        bounds: List of bounding box coordinates from EasyOCR
        color: Color of the boxes (default: yellow)
        width: Width of the box lines (default: 2)

    Returns:
        PIL Image with drawn boxes
    """
    draw = ImageDraw.Draw(image)
    for bound in bounds:
        # bound[0] contains the 4 corner points: [(x1,y1), (x2,y2), (x3,y3), (x4,y4)]
        p0, p1, p2, p3 = bound[0]
        # Draw polygon connecting all points and back to start
        draw.line([*p0, *p1, *p2, *p3, *p0], fill=color, width=width)
    return image


def extract_text_from_bounds(bounds):
    """
    Extract text from OCR bounds

    Args:
        bounds: List of OCR results from easyocr.readtext()

    Returns:
        Dictionary with text and confidence scores
    """
    results = []
    for bound in bounds:
        text = bound[1]
        confidence = bound[2]
        results.append({
            'text': text,
            'confidence': confidence
        })
    return results


def extract_resume_entities(nlp, full_text: str, logger):
    """
    Extract resume-specific entities using spaCy NLP

    Args:
        nlp: spaCy language model
        full_text: Extracted text from OCR
        logger: Loguru logger instance

    Returns:
        Tuple of (resume_data dict, spaCy doc object)
    """
    logger.info("Processing text with spaCy NLP...")
    doc = nlp(full_text)

    # Extract entities
    entities = [(ent.text, ent.label_) for ent in doc.ents]
    logger.debug(f"Found {len(entities)} entities")

    # Initialize resume template
    resume_data = {
        'personal_info': {
            'name': None,
            'email': None,
            'phone': None,
            'location': None
        },
        'skills': [],
        'experience': [],
        'education': [],
        'certifications': [],
        'raw_entities': []
    }

    # Map entities to resume fields
    for text, label in entities:
        resume_data['raw_entities'].append({'text': text, 'label': label})

        if label == 'PERSON':
            if resume_data['personal_info']['name'] is None:
                resume_data['personal_info']['name'] = text
        elif label == 'ORG':
            # Organizations likely indicate work experience or education
            resume_data['experience'].append({'organization': text, 'role': None, 'period': None})
        elif label == 'GPE':  # Geopolitical entity (location)
            if resume_data['personal_info']['location'] is None:
                resume_data['personal_info']['location'] = text
        elif label == 'DATE':
            # Dates associated with experience/education
            if resume_data['experience'] and resume_data['experience'][-1]['period'] is None:
                resume_data['experience'][-1]['period'] = text

    # Extract email and phone using regex patterns
    email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    phone_pattern = r'\b\d{4}-\d{3}-\d{4}\b|\b\d{3}-\d{3}-\d{4}\b'

    emails = re.findall(email_pattern, full_text)
    phones = re.findall(phone_pattern, full_text)

    if emails:
        resume_data['personal_info']['email'] = emails[0]
    if phones:
        resume_data['personal_info']['phone'] = phones[0]

    # Extract skills section (simple keyword matching)
    skills_keywords = ['skills', 'technical skills', 'competencies']
    lines = full_text.split('\n')
    in_skills_section = False

    for i, line in enumerate(lines):
        if any(kw in line.lower() for kw in skills_keywords):
            in_skills_section = True
            continue
        if in_skills_section and line.strip():
            # Stop at next section header
            section_headers = ['experience', 'education', 'work', 'certifications', 'qualifications']
            if any(header in line.lower() for header in section_headers):
                in_skills_section = False
            else:
                resume_data['skills'].append(line.strip())

    logger.success(f"Extracted: {resume_data['personal_info']['name'] or 'Unknown'}")

    return resume_data, doc


def save_to_yaml(data: dict, output_path: str, logger):
    """
    Save structured resume data to YAML file

    Args:
        data: Resume data dictionary
        output_path: Path to save YAML file
        logger: Loguru logger instance
    """
    logger.info(f"Saving resume data to YAML: {output_path}")

    # Create LLM-friendly template
    yaml_template = {
        'resume': {
            'personal_information': data['personal_info'],
            'professional_summary': None,  # To be filled by LLM
            'skills': {
                'technical': data['skills'],
                'soft_skills': []  # To be extracted by LLM
            },
            'work_experience': data['experience'],
            'education': data['education'],
            'certifications': data['certifications'],
            'metadata': {
                'extraction_method': 'OCR + spaCy NER',
                'confidence': 'medium',
                'requires_llm_refinement': True
            },
            'raw_entities': data['raw_entities']
        }
    }

    with open(output_path, 'w', encoding='utf-8') as f:
        yaml.dump(yaml_template, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

    logger.success(f"YAML file saved: {output_path}")


# ============================================================================
# MAIN EXECUTION
# ============================================================================

def main(pdf_path=None):
    """
    Main OCR pipeline

    Args:
        pdf_path: Path to PDF file (relative to data/input/ or absolute)
    """
    # Default input path
    if pdf_path is None:
        pdf_path = os.path.join(PROJECT_ROOT, 'data', 'input', 'Resume', 'Accounting & Treasury', 'CV_Resume.pdf')
    elif not os.path.isabs(pdf_path):
        pdf_path = os.path.join(PROJECT_ROOT, 'data', 'input', pdf_path)

    # Configure loguru
    log_path = os.path.join(PROJECT_ROOT, 'logs', 'ocr_pipeline.log')
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    logger.add(
        log_path,
        rotation="10 MB",
        retention="7 days",
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}"
    )

    # Initialize spaCy NLP
    logger.info("Loading spaCy model...")
    try:
        nlp = spacy.load('en_core_web_sm')
        logger.success("spaCy model loaded successfully")
    except OSError:
        logger.error("spaCy model not found. Installing...")
        import subprocess
        import sys
        subprocess.run([sys.executable, "-m", "spacy", "download", "en_core_web_sm"])
        nlp = spacy.load('en_core_web_sm')
        logger.success("spaCy model installed and loaded")

    try:
        # Initialize OCR reader
        logger.info("Initializing EasyOCR reader...")
        reader = easyocr.Reader(['en'])

        # Convert PDF to images
        logger.info(f"Converting PDF to images: {pdf_path}")
        images = convert_from_path(pdf_path)
        logger.success(f"Total pages: {len(images)}")

        # Process first page
        logger.info("Processing first page...")

        # Display original image
        display(images[0])

        # Extract text with OCR
        logger.debug("Running OCR with beamsearch decoder...")
        bounds = reader.readtext(
            np.array(images[0]),
            min_size=0,
            slope_ths=0.2,
            ycenter_ths=0.7,
            height_ths=0.6,
            width_ths=0.8,
            decoder='beamsearch',
            beamWidth=10
        )

        logger.success(f"Detected {len(bounds)} text elements")

        # Draw boxes on image
        image_with_boxes = draw_boxes(images[0].copy(), bounds)
        display(image_with_boxes)

        # Extract and display text
        text_results = extract_text_from_bounds(bounds)

        logger.info("=== Extracted Text ===")
        for i, result in enumerate(text_results, 1):
            logger.debug(f"{i}. {result['text']} (confidence: {result['confidence']:.2f})")

        # Combine all text
        full_text = '\n'.join([result['text'] for result in text_results])
        logger.info("=== Full Text ===")
        logger.info(f"\n{full_text}")

        # Perform NLP entity extraction
        logger.info("Extracting entities with spaCy...")
        resume_data, doc = extract_resume_entities(nlp, full_text, logger)

        # Visualize entities with displacy
        logger.info("Rendering entity visualization...")
        try:
            # Render to HTML string (jupyter=False to get HTML string for file)
            html = displacy.render(doc, style='ent', jupyter=False, options={'distance': 90})

            # Save HTML for later viewing
            html_output_path = os.path.join(PROJECT_ROOT, 'data', 'output', 'resume_entities.html')
            with open(html_output_path, 'w', encoding='utf-8') as f:
                f.write(html)
            logger.success(f"Entity visualization saved: {html_output_path}")
        except Exception as e:
            logger.warning(f"Could not render visualization: {e}")
            # Continue without visualization (non-critical)

        # Save to YAML
        yaml_output_path = os.path.join(PROJECT_ROOT, 'data', 'output', 'resume_extracted.yaml')
        save_to_yaml(resume_data, yaml_output_path, logger)

        return {
            'images': images,
            'bounds': bounds,
            'text_results': text_results,
            'full_text': full_text,
            'resume_data': resume_data,
            'spacy_doc': doc,
            'yaml_output': yaml_output_path
        }

    except FileNotFoundError:
        logger.error(f"PDF file not found: {pdf_path}")
        raise
    except Exception as e:
        logger.exception(f"An error occurred during OCR processing: {e}")
        raise


if __name__ == "__main__":
    # Run the pipeline
    results = main()
