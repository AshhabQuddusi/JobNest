from flask import Blueprint, render_template, redirect, url_for
from flask_login import current_user
from models.job import Job

main_bp = Blueprint('main', __name__)


@main_bp.route('/')
def index():
    if current_user.is_authenticated:
        if current_user.role == 'recruiter':
            return redirect(url_for('recruiter.dashboard'))
        return redirect(url_for('seeker.dashboard'))
    featured_jobs = (
        Job.query.filter_by(is_active=True)
        .order_by(Job.created_at.desc(), Job.id.desc())
        .limit(3)
        .all()
    )
    return render_template('index.html', featured_jobs=featured_jobs)
