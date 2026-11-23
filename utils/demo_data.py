"""Fictional records for the two-role JobNest walkthrough."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
from shutil import copyfile

from extensions import db
from models.application import Application
from models.job import Job
from models.resume import Resume
from models.user import User
from utils.helpers import get_upload_path
from utils.ranking import refresh_job_scores
from utils.resume_parser import parse_resume


DEMO_JOBS = (
    ('Backend Engineer', 'Fieldwork Studio', 'Bengaluru', 'Full-time', '₹10–14 LPA',
     'Build Python services for a team making public spaces easier to navigate.',
     'Experience building REST APIs with Flask and relational databases. Write automated tests and work with Git.',
     'Python, Flask, SQL, REST API, Git'),
    ('Product Design Intern', 'Common Thread', 'Mumbai', 'Internship', '₹25,000/month',
     'Prototype mobile tools that help independent makers find customers.',
     'Share a case study that covers research, wireframes, and usability testing.',
     'Figma, Prototyping, User research'),
    ('Data Analyst', 'Northline Mobility', 'Pune', 'Full-time', '₹7–10 LPA',
     'Turn transit data into clear weekly reports for city planners.',
     'Use Python and SQL to clean datasets, track trends, and communicate results.',
     'SQL, Python, Excel, Data visualization'),
    ('Frontend Engineer', 'Loomline Labs', 'Remote', 'Remote', '₹9–13 LPA',
     'Build accessible interfaces for a small team serving independent publishers.',
     'Ship responsive interfaces and demonstrate keyboard accessibility.',
     'HTML, CSS, JavaScript, React'),
    ('Community Operations Associate', 'Open Garden', 'Hyderabad', 'Part-time', '₹30,000/month',
     'Help coordinate events and onboard volunteers for community gardens.',
     'Organize several moving pieces and report on attendance and feedback.',
     'Communication, Excel, Project management'),
)

INTERN_PROMPT = (
    'Tell us about a bug you tracked down in a course, personal, or work project. '
    'What did you check first, and how did you verify the fix?'
)
INTERN_CRITERIA = (
    'Names a plausible cause, describes a check that narrowed it down, '
    'and explains a repeatable way to confirm the fix.'
)


def demo_user(email, name, role, password, company=None):
    user = User.query.filter_by(email=email).first()
    if user is None:
        user = User(email=email, full_name=name, role=role, company_name=company)
        db.session.add(user)
    elif user.role != role:
        raise ValueError(f'The demonstration address {email} is already registered with another role.')
    user.set_password(password)
    db.session.flush()
    return user


def seed_demo_data(password):
    recruiter = demo_user('recruiter@jobnest.example', 'Mara Patel', 'recruiter', password, 'Fieldwork Studio')
    jobs = []
    for index, details in enumerate(DEMO_JOBS):
        title, company, location, job_type, salary_range, description, requirements, skills = details
        job = Job.query.filter_by(recruiter_id=recruiter.id, title=title, company=company).first()
        if job is None:
            job = Job(
                recruiter_id=recruiter.id, title=title, company=company, location=location,
                job_type=job_type, salary_range=salary_range, description=description,
                requirements=requirements, skills_required=skills,
                created_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=index),
            )
            db.session.add(job)
        jobs.append(job)
    db.session.flush()

    fixtures = Path(__file__).resolve().parents[1] / 'demo' / 'resumes'
    sample_resumes = {}
    for email, name, file_name, status, letter in (
        ('seeker', 'Avery Morgan', 'avery', 'pending',
         'I learned Flask by building a volunteer scheduling API and would like to bring that experience to Fieldwork.'),
        ('sam', 'Sam Rivera', 'sam', 'reviewed',
         'I build reporting tools and enjoy turning messy data into something a team can act on.'),
        ('jordan', 'Jordan Lee', 'jordan', 'shortlisted',
         'I have worked across design and engineering and would like to build useful tools for public spaces.'),
    ):
        person = demo_user(f'{email}@jobnest.example', name, 'seeker', password)
        original_name = f'{name} - Example Resume.pdf'
        resume = Resume.query.filter_by(user_id=person.id, original_name=original_name).first()
        if resume is None:
            filename = f'demo-{file_name}.pdf'
            copyfile(fixtures / f'{file_name}.pdf', get_upload_path(filename))
            parsed = parse_resume(get_upload_path(filename))
            resume = Resume(
                user_id=person.id, filename=filename, original_name=original_name,
                extracted_text=parsed['text'], extracted_skills=', '.join(parsed['skills']),
            )
            db.session.add(resume)
            db.session.flush()
        sample_resumes[email] = resume
        if Application.query.filter_by(job_id=jobs[0].id, user_id=person.id).first() is None:
            db.session.add(Application(
                job_id=jobs[0].id, user_id=person.id, resume_id=resume.id, status=status, cover_letter=letter,
            ))

    refresh_job_scores(jobs[0])
    seed_skills_first_role(recruiter, sample_resumes['sam'], password)
    db.session.commit()


def seed_skills_first_role(recruiter, sample_resume, password):
    role = Job.query.filter_by(
        recruiter_id=recruiter.id, title='Software Engineering Intern', company='Fieldwork Studio'
    ).first()
    if role is None:
        role = Job(
            recruiter_id=recruiter.id, title='Software Engineering Intern',
            company='Fieldwork Studio', location='Remote', job_type='Internship',
            salary_range='₹25,000/month',
            description='Help maintain a Python service that makes public spaces easier to navigate.',
            requirements='Comfort debugging small programs. Coursework and personal projects count.',
            skills_required='Python, Debugging, Testing',
            evidence_prompt=INTERN_PROMPT, evidence_criteria=INTERN_CRITERIA,
        )
        db.session.add(role)
        db.session.flush()

    starter = demo_user('starter@jobnest.example', 'Priya Kumar', 'seeker', password)
    samples = (
        (starter.id, None,
         'In a class project, a Flask endpoint returned an empty list for valid bookings. '
         'I thought the date filter excluded midnight, so I made a tiny dataset with a booking '
         'at midnight and one at noon. I reproduced the bug, changed the boundary check, '
         'and kept both cases in a regression test.', None),
        (sample_resume.user_id, sample_resume.id,
         'I debugged a Python reporting tool. I checked the logs, corrected the date filter, '
         'and ran the report again to see if the totals looked right.', 'partial'),
    )
    for user_id, resume_id, response, rating in samples:
        if Application.query.filter_by(job_id=role.id, user_id=user_id).first() is None:
            db.session.add(Application(
                job_id=role.id, user_id=user_id, resume_id=resume_id,
                evidence_response=response, evidence_rating=rating,
                status='reviewed' if rating else 'pending',
            ))
    role.evidence_locked = True
    refresh_job_scores(role)
