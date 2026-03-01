"""
Analytics Module: Resume Data Queries and Metrics
Provides analytical queries for the resume database.
"""

import os
import duckdb
import pandas as pd

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(PROJECT_ROOT, "data", "resume.duckdb")


def get_connection() -> duckdb.DuckDBPyConnection:
    """Get database connection."""
    return duckdb.connect(DB_PATH, read_only=True)


def get_resume_count_by_category() -> pd.DataFrame:
    """Count resumes by category."""
    con = get_connection()
    return con.execute("""
        SELECT category, COUNT(*) as count
        FROM resumes
        GROUP BY category
        ORDER BY count DESC
    """).df()


def get_top_skills(limit: int = 20) -> pd.DataFrame:
    """Get most common skills across all resumes."""
    con = get_connection()
    return con.execute("""
        SELECT s.name, s.skill_type, COUNT(*) as frequency
        FROM skills s
        JOIN resume_skills rs ON s.id = rs.skill_id
        GROUP BY s.name, s.skill_type
        ORDER BY frequency DESC
        LIMIT ?
    """, [limit]).df()


def get_skills_by_category() -> pd.DataFrame:
    """Get skill distribution by job category."""
    con = get_connection()
    return con.execute("""
        SELECT r.category, s.name as skill, s.skill_type, COUNT(*) as count
        FROM resumes r
        JOIN resume_skills rs ON r.id = rs.resume_id
        JOIN skills s ON s.id = rs.skill_id
        GROUP BY r.category, s.name, s.skill_type
        ORDER BY r.category, count DESC
    """).df()


def get_experience_stats_by_category() -> pd.DataFrame:
    """Get average experience duration by category."""
    con = get_connection()
    return con.execute("""
        SELECT
            r.category,
            COUNT(DISTINCT r.id) as candidate_count,
            ROUND(AVG(total_exp.total_months), 1) as avg_experience_months,
            ROUND(AVG(total_exp.total_months) / 12.0, 1) as avg_experience_years,
            COUNT(DISTINCT w.id) as total_positions
        FROM resumes r
        LEFT JOIN work_experience w ON r.id = w.resume_id
        LEFT JOIN (
            SELECT resume_id, SUM(COALESCE(duration_months, 0)) as total_months
            FROM work_experience
            GROUP BY resume_id
        ) total_exp ON r.id = total_exp.resume_id
        GROUP BY r.category
        ORDER BY avg_experience_months DESC
    """).df()


def get_education_distribution() -> pd.DataFrame:
    """Get education level distribution."""
    con = get_connection()
    return con.execute("""
        SELECT
            CASE
                WHEN LOWER(degree) LIKE '%phd%' OR LOWER(degree) LIKE '%doctor%' THEN 'PhD/Doctorate'
                WHEN LOWER(degree) LIKE '%master%' OR LOWER(degree) LIKE '%mba%' THEN 'Masters'
                WHEN LOWER(degree) LIKE '%bachelor%' OR LOWER(degree) LIKE '%bs %' OR LOWER(degree) LIKE '%ba %' THEN 'Bachelors'
                WHEN LOWER(degree) LIKE '%associate%' THEN 'Associates'
                WHEN LOWER(degree) LIKE '%high school%' OR LOWER(degree) LIKE '%secondary%' THEN 'High School'
                ELSE 'Other/Certificate'
            END as education_level,
            COUNT(*) as count
        FROM education
        WHERE degree IS NOT NULL
        GROUP BY education_level
        ORDER BY count DESC
    """).df()


def get_certifications_by_category() -> pd.DataFrame:
    """Get certification counts by category."""
    con = get_connection()
    return con.execute("""
        SELECT
            r.category,
            COUNT(DISTINCT r.id) as candidates,
            COUNT(c.id) as total_certifications,
            ROUND(COUNT(c.id) * 1.0 / COUNT(DISTINCT r.id), 2) as avg_certs_per_candidate
        FROM resumes r
        LEFT JOIN certifications c ON r.id = c.resume_id
        GROUP BY r.category
        ORDER BY avg_certs_per_candidate DESC
    """).df()


def get_skill_type_distribution() -> pd.DataFrame:
    """Get distribution of technical vs soft skills."""
    con = get_connection()
    return con.execute("""
        SELECT skill_type, COUNT(*) as count
        FROM skills s
        JOIN resume_skills rs ON s.id = rs.skill_id
        GROUP BY skill_type
    """).df()


def get_companies_frequency(limit: int = 15) -> pd.DataFrame:
    """Get most common employers."""
    con = get_connection()
    return con.execute("""
        SELECT company, COUNT(*) as employee_count
        FROM work_experience
        WHERE company IS NOT NULL AND company != ''
        GROUP BY company
        ORDER BY employee_count DESC
        LIMIT ?
    """, [limit]).df()


def get_job_titles_frequency(limit: int = 15) -> pd.DataFrame:
    """Get most common job titles."""
    con = get_connection()
    return con.execute("""
        SELECT title, COUNT(*) as count
        FROM work_experience
        WHERE title IS NOT NULL AND title != ''
        GROUP BY title
        ORDER BY count DESC
        LIMIT ?
    """, [limit]).df()


def get_skills_heatmap_data() -> pd.DataFrame:
    """Get data for skills vs category heatmap."""
    con = get_connection()
    return con.execute("""
        WITH top_skills AS (
            SELECT s.name
            FROM skills s
            JOIN resume_skills rs ON s.id = rs.skill_id
            GROUP BY s.name
            ORDER BY COUNT(*) DESC
            LIMIT 15
        )
        SELECT r.category, s.name as skill, COUNT(*) as count
        FROM resumes r
        JOIN resume_skills rs ON r.id = rs.resume_id
        JOIN skills s ON s.id = rs.skill_id
        WHERE s.name IN (SELECT name FROM top_skills)
        GROUP BY r.category, s.name
    """).df()


def get_all_resumes() -> pd.DataFrame:
    """Get all resume records."""
    con = get_connection()
    return con.execute("""
        SELECT id, name, email, category, professional_summary, source_file
        FROM resumes
        ORDER BY category, name
    """).df()


def get_resume_details(resume_id: int) -> dict:
    """Get complete details for a single resume."""
    con = get_connection()

    resume = con.execute("SELECT * FROM resumes WHERE id = ?", [resume_id]).df()
    experience = con.execute("SELECT * FROM work_experience WHERE resume_id = ?", [resume_id]).df()
    education = con.execute("SELECT * FROM education WHERE resume_id = ?", [resume_id]).df()
    skills = con.execute("""
        SELECT s.name, s.skill_type
        FROM skills s
        JOIN resume_skills rs ON s.id = rs.skill_id
        WHERE rs.resume_id = ?
    """, [resume_id]).df()
    certs = con.execute("SELECT * FROM certifications WHERE resume_id = ?", [resume_id]).df()

    return {
        'resume': resume,
        'experience': experience,
        'education': education,
        'skills': skills,
        'certifications': certs
    }


def get_summary_stats() -> dict:
    """Get overall database summary statistics."""
    con = get_connection()

    return {
        'total_resumes': con.execute("SELECT COUNT(*) FROM resumes").fetchone()[0],
        'total_categories': con.execute("SELECT COUNT(DISTINCT category) FROM resumes").fetchone()[0],
        'total_work_experiences': con.execute("SELECT COUNT(*) FROM work_experience").fetchone()[0],
        'total_education_records': con.execute("SELECT COUNT(*) FROM education").fetchone()[0],
        'unique_skills': con.execute("SELECT COUNT(*) FROM skills").fetchone()[0],
        'total_certifications': con.execute("SELECT COUNT(*) FROM certifications").fetchone()[0],
        'avg_skills_per_resume': con.execute("""
            SELECT ROUND(AVG(skill_count), 1)
            FROM (SELECT COUNT(*) as skill_count FROM resume_skills GROUP BY resume_id)
        """).fetchone()[0],
    }


if __name__ == "__main__":
    # Quick test
    print("Database Summary:")
    stats = get_summary_stats()
    for key, value in stats.items():
        print(f"  {key}: {value}")

    print("\nResumes by Category:")
    print(get_resume_count_by_category().to_string(index=False))

    print("\nTop 10 Skills:")
    print(get_top_skills(10).to_string(index=False))
