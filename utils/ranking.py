"""Rank applications by TF-IDF cosine similarity against fixed job text."""

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import joinedload

from models.application import Application
from utils.resume_parser import skill_in_text


def job_text_sections(job):
    return [job.title or '', job.description or '', job.requirements or '', job.skills_required or '']


def score_resumes(job, texts):
    """Score each résumé independently of the other applicants."""
    if not texts:
        return []
    sections = job_text_sections(job)
    vectorizer = TfidfVectorizer(
        stop_words=sorted(ENGLISH_STOP_WORDS - {'go'}),
        token_pattern=r'(?u)(?:[a-z]\+\+|[a-z]#|\.net|\w+)',
        ngram_range=(1, 2),
        max_features=10000,
        sublinear_tf=True,
    )
    try:
        vectorizer.fit([section for section in sections if section.strip()])
    except ValueError:
        return [0.0 for text in texts]
    job_vector = vectorizer.transform([' '.join(sections)])
    similarities = cosine_similarity(job_vector, vectorizer.transform(texts))[0]
    return [round(min(1.0, max(0.0, float(score))), 4) for score in similarities]


def resume_text(application):
    return (application.resume.extracted_text or '').strip() if application.resume else ''


def refresh_job_scores(job):
    applications = Application.query.options(joinedload(Application.resume)).filter_by(
        job_id=job.id
    ).with_for_update().all()
    if not applications:
        return
    scores = score_resumes(job, [resume_text(application) for application in applications])
    for application, score in zip(applications, scores):
        application.similarity_score = score


def explain_skills(job, text):
    matched = []
    unverified = []
    for skill in dict.fromkeys(job.skills_list()):
        group = matched if skill_in_text(skill, text) else unverified
        group.append(skill)
    return matched, unverified
