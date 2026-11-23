from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, send_from_directory, current_app
from flask_login import login_required, current_user
from sqlalchemy import func
from sqlalchemy.orm import joinedload

from extensions import db
from models.job import Job
from models.application import Application
from models.resume import Resume
from utils.helpers import fits_text_column
from utils.ranking import explain_skills, job_text_sections, refresh_job_scores, resume_text

recruiter_bp = Blueprint('recruiter', __name__, url_prefix='/recruiter')


def require_recruiter():
    """Abort with 403 if the current user is not a recruiter."""
    if not current_user.is_authenticated or current_user.role != 'recruiter':
        abort(403)


# ─── Dashboard ────────────────────────────────────────────────────────────────

@recruiter_bp.route('/dashboard')
@login_required
def dashboard():
    require_recruiter()
    jobs = Job.query.filter_by(recruiter_id=current_user.id).order_by(Job.created_at.desc(), Job.id.desc()).all()

    counts = db.session.execute(
        db.select(Application.job_id, func.count(Application.id))
        .join(Job)
        .where(Job.recruiter_id == current_user.id)
        .group_by(Application.job_id)
    ).all()
    application_counts = dict(counts)
    return render_template(
        'recruiter/dashboard.html',
        jobs=jobs,
        application_counts=application_counts,
        total_applications=sum(application_counts.values()),
    )


def job_form_fields(default_company):
    fields = {
        'title': request.form.get('title', '').strip(),
        'company': request.form.get('company', default_company).strip(),
        'location': request.form.get('location', '').strip(),
        'job_type': request.form.get('job_type', 'Full-time'),
        'description': request.form.get('description', '').strip(),
        'requirements': request.form.get('requirements', '').strip(),
        'salary_range': request.form.get('salary_range', '').strip(),
        'skills_required': request.form.get('skills_required', '').strip(),
    }
    if any(not fields[name] for name in ('title', 'company', 'location', 'description', 'requirements')):
        raise ValueError('Fill in the title, company, location, description, and requirements.')
    if fields['job_type'] not in Job.__table__.c.job_type.type.enums:
        raise ValueError('Choose a valid job type.')
    for name, limit in (('title', 200), ('company', 150), ('location', 150), ('salary_range', 100)):
        if len(fields[name]) > limit:
            raise ValueError(f'Keep the {name.replace("_", " ")} to {limit} characters or fewer.')
    for name in ('description', 'requirements', 'skills_required'):
        if not fits_text_column(fields[name]):
            raise ValueError(f'The {name.replace("_", " ")} is too long. Shorten it and try again.')
    return fields


def job_evidence_fields(job=None):
    fields = ('evidence_prompt', 'evidence_criteria')
    previous = {field: getattr(job, field, None) for field in fields}
    submitted = {field: request.form[field].strip() or None for field in fields if field in request.form}
    proposed = previous | submitted
    if job and job.evidence_locked and proposed != previous:
        raise ValueError('The evidence prompt and criteria lock after the first application.')
    prompt, criteria = (proposed[field] for field in fields)
    if bool(prompt) != bool(criteria):
        raise ValueError('Add both an evidence prompt and review criteria, or leave both blank.')
    if len(prompt or '') > 500 or len(criteria or '') > 350:
        raise ValueError('Use up to 500 characters for the prompt and 350 for the review criteria.')
    return proposed


# ─── Post Job ─────────────────────────────────────────────────────────────────

@recruiter_bp.route('/post-job', methods=['GET', 'POST'])
@login_required
def post_job():
    require_recruiter()
    company = current_user.company_name or ''

    if request.method == 'POST':
        try:
            fields = job_form_fields(company)
            fields.update(job_evidence_fields())
        except ValueError as error:
            flash(str(error), 'danger')
            return render_template('recruiter/post_job.html', company=company)

        job = Job(**fields, recruiter_id=current_user.id)
        db.session.add(job)
        db.session.commit()

        flash('Job posted successfully!', 'success')
        return redirect(url_for('recruiter.dashboard'))

    return render_template('recruiter/post_job.html', company=company)


# ─── Edit Job ─────────────────────────────────────────────────────────────────

@recruiter_bp.route('/job/<int:job_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_job(job_id):
    require_recruiter()
    job_query = Job.query.filter_by(id=job_id)
    if request.method == 'POST':
        job_query = job_query.with_for_update()
    job = job_query.first_or_404()

    if job.recruiter_id != current_user.id:
        abort(403)

    if request.method == 'POST':
        try:
            fields = job_form_fields(job.company)
            evidence_fields = job_evidence_fields(job)
        except ValueError as error:
            flash(str(error), 'danger')
            return render_template(
                'recruiter/post_job.html', job=job, company=job.company,
                evidence_locked=job.evidence_locked,
            )

        if any(getattr(job, field) != value for field, value in evidence_fields.items()):
            # The condition also protects SQLite, which has no SELECT FOR UPDATE.
            updated = db.session.execute(
                db.update(Job).where(Job.id == job.id, Job.evidence_locked.is_(False)).values(**evidence_fields)
            )
            if not updated.rowcount:
                db.session.rollback()
                flash('An application arrived while you were editing. The evidence prompt and criteria are now locked.', 'warning')
                return redirect(url_for('recruiter.edit_job', job_id=job_id))

        previous_sections = job_text_sections(job)
        for name, value in fields.items():
            setattr(job, name, value)
        job.is_active = 'is_active' in request.form

        if job_text_sections(job) != previous_sections:
            refresh_job_scores(job)
        db.session.commit()
        flash('Job updated successfully.', 'success')
        return redirect(url_for('recruiter.dashboard'))

    return render_template(
        'recruiter/post_job.html', job=job, company=job.company, evidence_locked=job.evidence_locked,
    )


# ─── Delete Job ───────────────────────────────────────────────────────────────

@recruiter_bp.route('/job/<int:job_id>/delete', methods=['POST'])
@login_required
def delete_job(job_id):
    require_recruiter()
    job = Job.query.get_or_404(job_id)

    if job.recruiter_id != current_user.id:
        abort(403)

    db.session.delete(job)
    db.session.commit()
    flash('Job deleted.', 'info')
    return redirect(url_for('recruiter.dashboard'))


# ─── View Applicants with Ranking ─────────────────────────────────────────────

@recruiter_bp.route('/job/<int:job_id>/applicants')
@login_required
def view_applicants(job_id):
    require_recruiter()
    job = Job.query.get_or_404(job_id)

    if job.recruiter_id != current_user.id:
        abort(403)

    chronological = (Application.applied_at, Application.id)
    order = chronological if job.evidence_prompt else (Application.similarity_score.desc(), *chronological)
    applications = (
        Application.query.options(joinedload(Application.resume), joinedload(Application.applicant))
        .filter_by(job_id=job_id)
        .order_by(*order)
        .all()
    )

    score_map = {}
    ranked = []
    unscored = []
    for application in applications:
        text = resume_text(application)
        matched, unverified = explain_skills(job, text)
        score = application.similarity_score
        if text and score is not None:
            ranked.append(application)
            rank = len(ranked)
        else:
            unscored.append(application)
            score = rank = None
        score_map[application.id] = {
            'score': score,
            'rank': rank,
            'matched_skills': matched,
            'unverified_skills': unverified,
        }

    return render_template(
        'recruiter/applicants.html',
        job=job,
        applications=applications if job.evidence_prompt else ranked + unscored,
        score_map=score_map,
    )


# ─── Update Application Status ────────────────────────────────────────────────

@recruiter_bp.route('/application/<int:app_id>/status', methods=['POST'])
@login_required
def update_status(app_id):
    require_recruiter()
    application = Application.query.filter_by(id=app_id).with_for_update().first_or_404()
    job = Job.query.get_or_404(application.job_id)

    if job.recruiter_id != current_user.id:
        abort(403)

    new_status = request.form.get('status')
    rating = request.form.get('evidence_rating') or application.evidence_rating
    if rating and (not application.evidence_response or rating not in Application.evidence_rating_choices):
        flash('Choose a valid evidence rating for this response.', 'danger')
    elif new_status not in ('pending', 'reviewed', 'shortlisted', 'rejected'):
        flash('Choose a valid application status.', 'danger')
    elif application.evidence_response and new_status in ('shortlisted', 'rejected') and not rating:
        flash('Rate the evidence response before shortlisting or rejecting this application.', 'warning')
    else:
        application.evidence_rating = rating
        application.status = new_status
        db.session.commit()
        flash(f'Application status updated to "{new_status}".', 'success')

    anchor = f'application-{application.id}' if application.evidence_response else None
    return redirect(url_for('recruiter.view_applicants', job_id=job.id, _anchor=anchor))


# ─── Download Resume ──────────────────────────────────────────────────────────

@recruiter_bp.route('/resume/<int:resume_id>/download')
@login_required
def download_resume(resume_id):
    require_recruiter()
    resume = (
        Resume.query.join(Application, Application.resume_id == Resume.id)
        .join(Job, Job.id == Application.job_id)
        .filter(Resume.id == resume_id, Job.recruiter_id == current_user.id)
        .first_or_404()
    )
    response = send_from_directory(
        current_app.config['UPLOAD_FOLDER'],
        resume.filename,
        as_attachment=True,
        download_name=resume.original_name,
    )
    response.cache_control.private = True
    response.cache_control.no_store = True
    return response
