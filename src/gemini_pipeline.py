import os
import json
from google import genai
from pypdf import PdfReader
from dotenv import load_dotenv
from loguru import logger

# Get project root directory (parent of src/)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Load environment variables from .env file (in project root)
load_dotenv(os.path.join(PROJECT_ROOT, '.env'))

# Configure loguru
log_path = os.path.join(PROJECT_ROOT, 'logs', 'gemini_extraction.log')
os.makedirs(os.path.dirname(log_path), exist_ok=True)
logger.add(
    log_path,
    rotation="10 MB",
    retention="7 days",
    level="DEBUG",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}"
)

# 1. Setup Configuration
logger.info("Initializing Gemini client...")
client = genai.Client(api_key=os.getenv('GEMINI_API_KEY'))
logger.success("Gemini client initialized successfully")

INPUT_FOLDER = os.path.join(PROJECT_ROOT, "data", "input", "Resume")
OUTPUT_FOLDER = os.path.join(PROJECT_ROOT, "data", "output")

# Ensure output folder exists
if not os.path.exists(OUTPUT_FOLDER):
    os.makedirs(OUTPUT_FOLDER)
    logger.info(f"Created output folder: {OUTPUT_FOLDER}")
else:
    logger.debug(f"Output folder exists: {OUTPUT_FOLDER}")

# 2. Define the extraction prompt
SYSTEM_PROMPT = """
You are an expert HR Data Analyst. Extract all information from the provided CV text
into a clean, structured JSON format. Ensure you capture:
- Contact Information
- Professional Summary
- Work Experience (Company, Title, Dates, Responsibilities)
- Education (Institution, Degree, Dates)
- Skills (Technical and Soft Skills)
- Certifications
"""

# Updated for v1beta API - Use actual available models
MODEL_NAME = 'gemini-2.5-flash'  # Latest Flash model (fast and cost-effective)

# Alternative models (from available list):
# MODEL_NAME = 'gemini-flash-latest'   # Always uses latest Flash version
# MODEL_NAME = 'gemini-2.5-pro'        # More capable Pro model
# MODEL_NAME = 'gemini-2.0-flash'      # Previous generation Flash
# MODEL_NAME = 'gemini-pro-latest'     # Always uses latest Pro version

# To list all available models again, uncomment:
# for model in client.models.list(): logger.info(f"Available: {model.name}")


def process_cvs():
    logger.info(f"Starting batch processing from: {INPUT_FOLDER}")

    # Collect all PDF files recursively
    pdf_files = []
    for root, dirs, files in os.walk(INPUT_FOLDER):
        for filename in files:
            if filename.endswith(".pdf"):
                pdf_path = os.path.join(root, filename)
                # Get relative path from INPUT_FOLDER for output structure
                rel_path = os.path.relpath(pdf_path, INPUT_FOLDER)
                pdf_files.append((pdf_path, rel_path))

    logger.info(f"Found {len(pdf_files)} PDF files to process")

    skipped = 0
    for pdf_path, rel_path in pdf_files:
        # Skip if already processed
        output_rel_path = rel_path.replace(".pdf", ".json")
        output_path = os.path.join(OUTPUT_FOLDER, output_rel_path)
        if os.path.exists(output_path):
            logger.debug(f"Skipping (already processed): {rel_path}")
            skipped += 1
            continue

        logger.info(f"Processing: {rel_path}")

        # Extract text from PDF
        try:
            reader = PdfReader(pdf_path)
            cv_text = ""
            for page in reader.pages:
                cv_text += page.extract_text()
            logger.debug(f"Extracted {len(cv_text)} characters from {rel_path}")

            # Send to Gemini
            logger.debug(f"Sending to Gemini API with model: {MODEL_NAME}")
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=f"{SYSTEM_PROMPT}\n\nCV TEXT:\n{cv_text}"
            )

            # Clean the response (remove markdown code blocks if present)
            json_string = response.text.replace('```json', '').replace('```', '').strip()
            json_data = json.loads(json_string)
            logger.debug(f"Successfully parsed JSON response")

            # Save JSON (preserve folder structure)
            # Create output subdirectory if needed
            os.makedirs(os.path.dirname(output_path), exist_ok=True)

            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(json_data, f, indent=4)

            logger.success(f"Successfully processed: {rel_path} -> {output_rel_path}")

        except FileNotFoundError as e:
            logger.error(f"File not found: {rel_path} - {e}")
        except json.JSONDecodeError as e:
            logger.error(f"JSON parsing error for {rel_path}: {e}")
        except Exception as e:
            logger.exception(f"Error processing {rel_path}: {e}")

    if skipped > 0:
        logger.info(f"Skipped {skipped} already processed files")

if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("Starting Gemini CV Extraction Pipeline")
    logger.info("=" * 60)

    try:
        process_cvs()
        logger.success("=" * 60)
        logger.success("Batch processing complete!")
        logger.success("=" * 60)
    except Exception as e:
        logger.exception(f"Fatal error during batch processing: {e}")
        raise
