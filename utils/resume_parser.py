"""
Resume parser utility.
Extracts raw text from PDF files using pdfplumber,
then identifies skills from a curated keyword list.
"""

import re
from pathlib import Path

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect

# -----------------------------------------------------------------
# Comprehensive skill keyword dictionary used for extraction
# -----------------------------------------------------------------
SKILL_KEYWORDS = [
    # Programming languages
    'python', 'java', 'javascript', 'typescript', 'c++', 'c#', 'c', 'ruby',
    'php', 'swift', 'kotlin', 'go', 'rust', 'scala', 'r', 'matlab',
    # Web
    'html', 'css', 'react', 'angular', 'vue', 'node', 'nodejs', 'express',
    'django', 'flask', 'fastapi', 'spring', 'asp.net', 'laravel',
    # Databases
    'mysql', 'postgresql', 'sqlite', 'mongodb', 'redis', 'oracle',
    'cassandra', 'dynamodb', 'sql', 'nosql',
    # Data / ML
    'machine learning', 'deep learning', 'nlp', 'tensorflow', 'pytorch',
    'keras', 'scikit-learn', 'pandas', 'numpy', 'matplotlib', 'seaborn',
    'data analysis', 'data science', 'computer vision', 'neural network',
    # Cloud / DevOps
    'aws', 'azure', 'gcp', 'docker', 'kubernetes', 'jenkins', 'ci/cd',
    'terraform', 'ansible', 'linux', 'bash', 'git', 'github', 'devops',
    # Soft / Other
    'agile', 'scrum', 'rest api', 'graphql', 'microservices', 'excel',
    'powerpoint', 'project management', 'communication', 'leadership',
    'problem solving', 'teamwork',
]


def extract_text_from_pdf(filepath: Path) -> str:
    """
    Open a PDF and concatenate text from every page.
    Raises a validation error for a PDF without usable text.
    """
    try:
        with pdfplumber.open(filepath) as pdf:
            text = '\n'.join(page.extract_text() or '' for page in pdf.pages).strip()
    except PDFPasswordIncorrect as error:
        raise ValueError('This PDF is password-protected. Upload an unlocked copy.') from error
    except Exception as error:
        raise ValueError('This file could not be read as a PDF. Re-export it and try again.') from error
    if not text:
        raise ValueError('No selectable text was found. Upload a text-based PDF instead of a scan.')
    return text


def extract_skills(text: str) -> list:
    """
    Scan extracted text for known skill keywords (case-insensitive).
    Returns a deduplicated list of found skills.
    """
    if not text:
        return []

    return [skill for skill in SKILL_KEYWORDS if skill_in_text(skill, text)]


def skill_in_text(skill: str, text: str) -> bool:
    pattern = r'(?<![\w+#])' + r'\s+'.join(re.escape(word) for word in skill.split()) + r'(?![\w+#])'
    return bool(re.search(pattern, text, flags=re.IGNORECASE))


def parse_resume(filepath: Path) -> dict:
    """
    Main entry point.
    Returns dict with 'text' (full extracted text) and 'skills' (list).
    """
    text = extract_text_from_pdf(filepath)
    skills = extract_skills(text)
    return {
        'text': text,
        'skills': skills,
    }
