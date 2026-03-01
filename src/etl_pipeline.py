"""
ETL Pipeline: JSON Resume Data to DuckDB
Transforms extracted resume JSON files into a queryable analytical database.
"""

import os
import json
import re
from datetime import datetime
from typing import Optional
import duckdb
from loguru import logger

# Project paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUT_FOLDER = os.path.join(PROJECT_ROOT, "data", "output")
DB_PATH = os.path.join(PROJECT_ROOT, "data", "resume.duckdb")

# Configure logging
log_path = os.path.join(PROJECT_ROOT, 'logs', 'etl_pipeline.log')
os.makedirs(os.path.dirname(log_path), exist_ok=True)
logger.add(log_path, rotation="10 MB", level="DEBUG",
           format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}")


def create_schema(con: duckdb.DuckDBPyConnection):
    """Create database tables."""
    logger.info("Creating database schema...")

    con.execute("""
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY,
            name VARCHAR,
            email VARCHAR,
            phone VARCHAR,
            address VARCHAR,
            category VARCHAR,
            professional_summary TEXT,
            source_file VARCHAR,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS work_experience (
            id INTEGER PRIMARY KEY,
            resume_id INTEGER,
            company VARCHAR,
            title VARCHAR,
            start_date VARCHAR,
            end_date VARCHAR,
            duration_months INTEGER,
            responsibilities TEXT,
            FOREIGN KEY (resume_id) REFERENCES resumes(id)
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS education (
            id INTEGER PRIMARY KEY,
            resume_id INTEGER,
            institution VARCHAR,
            degree VARCHAR,
            field_of_study VARCHAR,
            graduation_date VARCHAR,
            honors VARCHAR,
            FOREIGN KEY (resume_id) REFERENCES resumes(id)
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS skills (
            id INTEGER PRIMARY KEY,
            name VARCHAR UNIQUE,
            skill_type VARCHAR
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS resume_skills (
            resume_id INTEGER,
            skill_id INTEGER,
            PRIMARY KEY (resume_id, skill_id),
            FOREIGN KEY (resume_id) REFERENCES resumes(id),
            FOREIGN KEY (skill_id) REFERENCES skills(id)
        )
    """)

    con.execute("""
        CREATE TABLE IF NOT EXISTS certifications (
            id INTEGER PRIMARY KEY,
            resume_id INTEGER,
            name VARCHAR,
            issuing_body VARCHAR,
            date_obtained VARCHAR,
            FOREIGN KEY (resume_id) REFERENCES resumes(id)
        )
    """)

    # Create sequences for auto-increment
    con.execute("CREATE SEQUENCE IF NOT EXISTS resume_seq START 1")
    con.execute("CREATE SEQUENCE IF NOT EXISTS work_exp_seq START 1")
    con.execute("CREATE SEQUENCE IF NOT EXISTS edu_seq START 1")
    con.execute("CREATE SEQUENCE IF NOT EXISTS skill_seq START 1")
    con.execute("CREATE SEQUENCE IF NOT EXISTS cert_seq START 1")

    logger.success("Schema created successfully")


def parse_date(date_str: Optional[str]) -> Optional[str]:
    """Parse various date formats to YYYY-MM or YYYY."""
    if not date_str or date_str.lower() in ['present', 'current', 'ongoing', 'null']:
        return None

    date_str = str(date_str).strip()

    # Already in good format
    if re.match(r'^\d{4}$', date_str):
        return date_str
    if re.match(r'^\d{4}-\d{2}$', date_str):
        return date_str

    # Try common formats
    formats = [
        '%B %Y',      # January 2024
        '%b %Y',      # Jan 2024
        '%m/%Y',      # 01/2024
        '%Y-%m-%d',   # 2024-01-15
        '%d/%m/%Y',   # 15/01/2024
    ]

    for fmt in formats:
        try:
            dt = datetime.strptime(date_str, fmt)
            return dt.strftime('%Y-%m')
        except ValueError:
            continue

    # Extract year if present
    year_match = re.search(r'\b(19|20)\d{2}\b', date_str)
    if year_match:
        return year_match.group()

    return date_str  # Return as-is if unparseable


def calculate_duration(start: Optional[str], end: Optional[str]) -> Optional[int]:
    """Calculate duration in months between two dates."""
    if not start:
        return None

    try:
        # Parse start date
        if len(start) == 4:
            start_dt = datetime(int(start), 1, 1)
        else:
            start_dt = datetime.strptime(start[:7], '%Y-%m')

        # Parse end date (use current date if ongoing)
        if not end:
            end_dt = datetime.now()
        elif len(end) == 4:
            end_dt = datetime(int(end), 12, 31)
        else:
            end_dt = datetime.strptime(end[:7], '%Y-%m')

        months = (end_dt.year - start_dt.year) * 12 + (end_dt.month - start_dt.month)
        return max(0, months)
    except (ValueError, TypeError):
        return None


def normalize_skills(data: dict) -> list[tuple[str, str]]:
    """Normalize skills from various JSON formats."""
    skills = []

    skills_data = data.get('skills', {})

    if isinstance(skills_data, dict):
        # Format: {"technical_skills": [...], "soft_skills": [...]}
        for skill in skills_data.get('technical_skills', []):
            if skill:
                skills.append((str(skill).strip(), 'technical'))
        for skill in skills_data.get('soft_skills', []):
            if skill:
                skills.append((str(skill).strip(), 'soft'))
        # Also check for 'technical' and 'soft' keys
        for skill in skills_data.get('technical', []):
            if skill:
                skills.append((str(skill).strip(), 'technical'))
        for skill in skills_data.get('soft', []):
            if skill:
                skills.append((str(skill).strip(), 'soft'))
    elif isinstance(skills_data, list):
        # Format: ["skill1", "skill2", ...]
        for skill in skills_data:
            if isinstance(skill, str) and skill:
                skills.append((skill.strip(), 'general'))
            elif isinstance(skill, dict) and skill.get('name'):
                skills.append((skill['name'].strip(), skill.get('type', 'general')))

    return skills


def extract_contact_info(data: dict) -> dict:
    """Extract contact information handling various formats."""
    personal = data.get('personal_information', {})
    contact = personal.get('contact_information', {})

    # Handle phone (can be string, array, or in different fields)
    phone = contact.get('phone') or contact.get('mobile') or personal.get('phone')
    if isinstance(phone, list):
        phone = phone[0] if phone else None

    return {
        'name': personal.get('name', '').strip() if personal.get('name') else None,
        'email': contact.get('email') or personal.get('email'),
        'phone': phone,
        'address': contact.get('address') or personal.get('address'),
    }


def load_json_files() -> list[tuple[dict, str, str]]:
    """Load all JSON files from output directory."""
    files = []

    for root, dirs, filenames in os.walk(INPUT_FOLDER):
        for filename in filenames:
            if filename.endswith('.json'):
                filepath = os.path.join(root, filename)
                rel_path = os.path.relpath(filepath, INPUT_FOLDER)

                # Extract category from folder structure
                parts = rel_path.split(os.sep)
                category = parts[0] if len(parts) > 1 else 'Uncategorized'

                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    files.append((data, category, rel_path))
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse {rel_path}: {e}")

    return files


def insert_resume(con: duckdb.DuckDBPyConnection, data: dict, category: str, source_file: str) -> int:
    """Insert a single resume and return its ID."""
    contact = extract_contact_info(data)

    resume_id = con.execute("SELECT nextval('resume_seq')").fetchone()[0]

    con.execute("""
        INSERT INTO resumes (id, name, email, phone, address, category, professional_summary, source_file)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, [
        resume_id,
        contact['name'],
        contact['email'],
        contact['phone'],
        contact['address'],
        category,
        data.get('professional_summary'),
        source_file
    ])

    return resume_id


def insert_work_experience(con: duckdb.DuckDBPyConnection, resume_id: int, experiences: list):
    """Insert work experience records."""
    for exp in experiences or []:
        if not isinstance(exp, dict):
            continue

        # Handle date variations
        start = parse_date(exp.get('start_date') or exp.get('dates', '').split('-')[0].strip())
        end_raw = exp.get('end_date')
        if not end_raw and exp.get('dates'):
            parts = exp.get('dates', '').split('-')
            end_raw = parts[1].strip() if len(parts) > 1 else None
        end = parse_date(end_raw)

        duration = calculate_duration(start, end)

        # Handle responsibilities
        resp = exp.get('responsibilities', [])
        if isinstance(resp, list):
            resp_text = '\n'.join(str(r) for r in resp if r)
        else:
            resp_text = str(resp) if resp else None

        exp_id = con.execute("SELECT nextval('work_exp_seq')").fetchone()[0]
        con.execute("""
            INSERT INTO work_experience (id, resume_id, company, title, start_date, end_date, duration_months, responsibilities)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, [exp_id, resume_id, exp.get('company'), exp.get('title'), start, end, duration, resp_text])


def insert_education(con: duckdb.DuckDBPyConnection, resume_id: int, education: list):
    """Insert education records."""
    for edu in education or []:
        if not isinstance(edu, dict):
            continue

        grad_date = parse_date(edu.get('graduation_date') or edu.get('dates'))

        # Handle honors/notes
        honors = edu.get('honors') or edu.get('notes')
        if isinstance(honors, list):
            honors = ', '.join(str(h) for h in honors)

        edu_id = con.execute("SELECT nextval('edu_seq')").fetchone()[0]
        con.execute("""
            INSERT INTO education (id, resume_id, institution, degree, field_of_study, graduation_date, honors)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, [
            edu_id, resume_id,
            edu.get('institution'),
            edu.get('degree'),
            edu.get('field_of_study') or edu.get('major') or edu.get('program'),
            grad_date,
            honors
        ])


def insert_skills(con: duckdb.DuckDBPyConnection, resume_id: int, skills: list[tuple[str, str]]):
    """Insert skills with deduplication."""
    for skill_name, skill_type in skills:
        if not skill_name:
            continue

        # Check if skill exists
        existing = con.execute("SELECT id FROM skills WHERE name = ?", [skill_name]).fetchone()

        if existing:
            skill_id = existing[0]
        else:
            skill_id = con.execute("SELECT nextval('skill_seq')").fetchone()[0]
            con.execute("INSERT INTO skills (id, name, skill_type) VALUES (?, ?, ?)",
                       [skill_id, skill_name, skill_type])

        # Link skill to resume (ignore duplicates)
        try:
            con.execute("INSERT INTO resume_skills (resume_id, skill_id) VALUES (?, ?)",
                       [resume_id, skill_id])
        except duckdb.ConstraintException:
            pass  # Already linked


def insert_certifications(con: duckdb.DuckDBPyConnection, resume_id: int, certifications: list):
    """Insert certification records."""
    for cert in certifications or []:
        if isinstance(cert, str):
            cert = {'name': cert}
        if not isinstance(cert, dict):
            continue

        cert_id = con.execute("SELECT nextval('cert_seq')").fetchone()[0]
        con.execute("""
            INSERT INTO certifications (id, resume_id, name, issuing_body, date_obtained)
            VALUES (?, ?, ?, ?, ?)
        """, [
            cert_id, resume_id,
            cert.get('name'),
            cert.get('issuing_body') or cert.get('organization'),
            parse_date(cert.get('date') or cert.get('year'))
        ])


def run_etl():
    """Main ETL orchestration."""
    logger.info("=" * 60)
    logger.info("Starting ETL Pipeline")
    logger.info("=" * 60)

    # Connect to DuckDB (creates file if not exists)
    con = duckdb.connect(DB_PATH)

    try:
        # Create schema
        create_schema(con)

        # Clear existing data for fresh load
        logger.info("Clearing existing data...")
        for table in ['resume_skills', 'certifications', 'education', 'work_experience', 'resumes']:
            con.execute(f"DELETE FROM {table}")
        con.execute("DELETE FROM skills")

        # Reset sequences
        con.execute("DROP SEQUENCE IF EXISTS resume_seq; CREATE SEQUENCE resume_seq START 1")
        con.execute("DROP SEQUENCE IF EXISTS work_exp_seq; CREATE SEQUENCE work_exp_seq START 1")
        con.execute("DROP SEQUENCE IF EXISTS edu_seq; CREATE SEQUENCE edu_seq START 1")
        con.execute("DROP SEQUENCE IF EXISTS skill_seq; CREATE SEQUENCE skill_seq START 1")
        con.execute("DROP SEQUENCE IF EXISTS cert_seq; CREATE SEQUENCE cert_seq START 1")

        # Load JSON files
        files = load_json_files()
        logger.info(f"Found {len(files)} JSON files to process")

        processed = 0
        for data, category, source_file in files:
            try:
                logger.debug(f"Processing: {source_file}")

                # Insert resume
                resume_id = insert_resume(con, data, category, source_file)

                # Insert related data
                insert_work_experience(con, resume_id, data.get('work_experience', []))
                insert_education(con, resume_id, data.get('education', []))
                insert_skills(con, resume_id, normalize_skills(data))
                insert_certifications(con, resume_id, data.get('certifications', []))

                processed += 1
                logger.success(f"Processed: {source_file}")

            except Exception as e:
                logger.exception(f"Error processing {source_file}: {e}")

        # Commit
        con.commit()

        # Print summary
        logger.info("=" * 60)
        logger.info("ETL Summary:")
        logger.info(f"  Resumes: {con.execute('SELECT COUNT(*) FROM resumes').fetchone()[0]}")
        logger.info(f"  Work Experience: {con.execute('SELECT COUNT(*) FROM work_experience').fetchone()[0]}")
        logger.info(f"  Education: {con.execute('SELECT COUNT(*) FROM education').fetchone()[0]}")
        logger.info(f"  Unique Skills: {con.execute('SELECT COUNT(*) FROM skills').fetchone()[0]}")
        logger.info(f"  Certifications: {con.execute('SELECT COUNT(*) FROM certifications').fetchone()[0]}")
        logger.info("=" * 60)
        logger.success(f"ETL Complete! Database: {DB_PATH}")

    finally:
        con.close()


if __name__ == "__main__":
    run_etl()
