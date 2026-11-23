from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_required, current_user
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import joinedload
from extensions import db
from models.job import Job
from models.application import Application
from models.resume import Resume
from utils.helpers import save_uploaded_file, delete_file_if_exists, fits_text_column, get_upload_path
from utils.ranking import resume_text, score_resumes
from utils.resume_parser import parse_resume

seeker_bp = Blueprint('seeker', __name__, url_prefix='/seeker')


def require_seeker():
    if not current_user.is_authenticated or current_user.role != 'seeker':
        abort(403)


# ─── Dashboard ────────────────────────────────────────────────────────────────

@seeker_bp.route('/dashboard')
@login_required
def dashboard():
    require_seeker()
    applications = (
        Application.query
        .options(joinedload(Application.job), joinedload(Application.resume))
        .filter_by(user_id=current_user.id)
        .order_by(Application.applied_at.desc())
        .all()
    )
    resumes = Resume.query.filter_by(user_id=current_user.id).order_by(
        Resume.uploaded_at.desc(), Resume.id.desc()
    ).all()
    score_map = {
        application.id: application.similarity_score if resume_text(application) else None
        for application in applications
    }
    return render_template('seeker/dashboard.html',
                           applications=applications,
                           resumes=resumes, score_map=score_map)


# ─── Upload Resume ────────────────────────────────────────────────────────────

@seeker_bp.route('/resume/upload', methods=['GET', 'POST'])
@login_required
def upload_resume():
    require_seeker()
    job_id = request.args.get('job_id', type=int)
    return_job = Job.query.filter_by(id=job_id, is_active=True).first() if job_id else None

    if request.method == 'POST':
        file = request.files.get('resume_file')

        try:
            unique_name = save_uploaded_file(file)
            try:
                parsed = parse_resume(get_upload_path(unique_name))
                if not fits_text_column(parsed['text']):
                    raise ValueError('This PDF contains too much text. Upload a shorter résumé.')
            except ValueError:
                delete_file_if_exists(unique_name)
                raise
        except ValueError as e:
            flash(str(e), 'danger')
            return redirect(url_for('seeker.upload_resume', job_id=return_job.id if return_job else None))

        resume = Resume(
            user_id=current_user.id,
            filename=unique_name,
            original_name=file.filename[:255],
            extracted_text=parsed['text'],
            extracted_skills=', '.join(parsed['skills']),
        )
        db.session.add(resume)
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            delete_file_if_exists(unique_name)
            raise

        flash('Resume uploaded and parsed successfully!', 'success')
        if return_job:
            return redirect(url_for('seeker.apply', job_id=return_job.id))
        return redirect(url_for('seeker.dashboard'))

    return render_template('seeker/upload_resume.html', return_job=return_job)


# ─── Delete Resume ────────────────────────────────────────────────────────────

@seeker_bp.route('/resume/<int:resume_id>/delete', methods=['POST'])
@login_required
def delete_resume(resume_id):
    require_seeker()
    resume = Resume.query.get_or_404(resume_id)

    if resume.user_id != current_user.id:
        abort(403)

    filename = resume.filename
    for application in resume.applications:
        application.similarity_score = 0.0
    db.session.delete(resume)
    db.session.commit()
    delete_file_if_exists(filename)
    flash('Resume deleted.', 'info')
    return redirect(url_for('seeker.dashboard'))


# ─── Apply for a Job ──────────────────────────────────────────────────────────

@seeker_bp.route('/apply/<int:job_id>', methods=['GET', 'POST'])
@login_required
def apply(job_id):
    require_seeker()
    job_query = Job.query.filter_by(id=job_id)
    if request.method == 'POST':
        job_query = job_query.with_for_update()
    job = job_query.first_or_404()

    # Prevent duplicate applications
    existing = Application.query.filter_by(
        job_id=job_id, user_id=current_user.id
    ).first()
    if existing:
        flash('You have already applied for this job.', 'warning')
        return redirect(url_for('jobs.job_detail', job_id=job_id))

    if not job.is_active:
        flash('This job is closed to new applications.', 'warning')
        return redirect(url_for('jobs.job_detail', job_id=job_id))

    resumes = Resume.query.filter(Resume.user_id == current_user.id, Resume.extracted_text != '').all()
    resumes = [resume for resume in resumes if resume.extracted_text.strip()]
    if request.method == 'POST' and request.form.get('evidence_revision', '') != job.evidence_revision:
        flash('The application requirements changed. Review this opening before submitting again.', 'warning')
        return redirect(url_for('seeker.apply', job_id=job_id))
    if not resumes and not job.evidence_prompt:
        flash('Please upload a readable resume before applying.', 'warning')
        return redirect(url_for('seeker.upload_resume', job_id=job.id))

    if request.method == 'POST':
        evidence_response = request.form.get('evidence_response', '').strip() if job.evidence_prompt else None
        if job.evidence_prompt and not evidence_response:
            flash('Answer the evidence prompt before submitting this application.', 'danger')
            return render_template('seeker/apply.html', job=job, resumes=resumes)
        if evidence_response and len(evidence_response) > 1200:
            flash('Keep your evidence response to 1,200 characters or fewer.', 'danger')
            return render_template('seeker/apply.html', job=job, resumes=resumes)

        resume_id = request.form.get('resume_id', type=int)
        cover_letter = request.form.get('cover_letter', '').strip()
        if not fits_text_column(cover_letter):
            flash('Your cover letter is too long. Shorten it and try again.', 'danger')
            return render_template('seeker/apply.html', job=job, resumes=resumes)

        resume = next((resume for resume in resumes if resume.id == resume_id), None)
        if not resume and (request.form.get('resume_id') or not job.evidence_prompt):
            flash('Invalid resume selected.', 'danger')
            return render_template('seeker/apply.html', job=job, resumes=resumes)

        # Lock the criteria and confirm the job still matches this submission.
        updated = db.session.execute(
            db.update(Job).where(
                Job.id == job_id, Job.is_active.is_(True),
                Job.evidence_prompt == job.evidence_prompt,
                Job.evidence_criteria == job.evidence_criteria,
            ).values(evidence_locked=True)
        )
        if not updated.rowcount:
            db.session.rollback()
            flash('The application requirements changed. Review this opening before submitting again.', 'warning')
            return redirect(url_for('seeker.apply', job_id=job_id))

        application = Application(
            job_id=job_id,
            user_id=current_user.id,
            resume_id=resume.id if resume else None,
            cover_letter=cover_letter,
            evidence_response=evidence_response,
            similarity_score=score_resumes(job, [resume.extracted_text])[0] if resume else 0.0,
            status='pending',
        )
        db.session.add(application)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            if not Application.query.filter_by(job_id=job_id, user_id=current_user.id).first():
                raise
            flash('You have already applied for this job.', 'warning')
            return redirect(url_for('jobs.job_detail', job_id=job_id))

        flash('Application submitted successfully!', 'success')
        return redirect(url_for('seeker.dashboard'))

    return render_template('seeker/apply.html', job=job, resumes=resumes)


# ─── Withdraw Application ─────────────────────────────────────────────────────

@seeker_bp.route('/application/<int:app_id>/withdraw', methods=['POST'])
@login_required
def withdraw(app_id):
    require_seeker()
    app = Application.query.get_or_404(app_id)

    if app.user_id != current_user.id:
        abort(403)

    db.session.delete(app)
    db.session.commit()
    flash('Application withdrawn.', 'info')
    return redirect(url_for('seeker.dashboard'))
