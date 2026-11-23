from urllib.parse import urlsplit

from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from sqlalchemy.exc import IntegrityError
from extensions import db
from models.user import User

auth_bp = Blueprint('auth', __name__)


@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))

    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        role = request.form.get('role', 'seeker')
        company_name = request.form.get('company_name', '').strip()

        # Validation
        if not full_name or not email or not password:
            flash('All fields are required.', 'danger')
            return render_template('register.html')

        if len(full_name) > 120 or len(email) > 150 or len(company_name) > 150:
            flash('Use a name up to 120 characters and an email and company up to 150 characters.', 'danger')
            return render_template('register.html')

        if password != confirm:
            flash('Passwords do not match.', 'danger')
            return render_template('register.html')

        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
            return render_template('register.html')

        if role not in ('seeker', 'recruiter'):
            flash('Invalid role selected.', 'danger')
            return render_template('register.html')

        if User.query.filter_by(email=email).first():
            flash('An account with this email already exists.', 'danger')
            return render_template('register.html')

        user = User(
            full_name=full_name,
            email=email,
            role=role,
            company_name=company_name if role == 'recruiter' else None,
        )
        user.set_password(password)
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            if not User.query.filter_by(email=email).first():
                raise
            flash('An account with this email already exists.', 'danger')
            return render_template('register.html')

        flash('Account created! Please log in.', 'success')
        return redirect(url_for('auth.login'))

    return render_template('register.html')


@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        remember = bool(request.form.get('remember'))

        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            login_user(user, remember=remember)
            next_page = local_redirect_path(request.form.get('next') or request.args.get('next'))
            flash(f'Welcome back, {user.full_name}!', 'success')
            return redirect(next_page or url_for('main.index'))

        flash('Invalid email or password.', 'danger')

    return render_template('login.html')


def local_redirect_path(target):
    if not target or not target.startswith('/') or target.startswith('//') or '\\' in target:
        return None
    if any(ord(character) <= 32 for character in target):
        return None
    parsed = urlsplit(target)
    return target if not parsed.netloc and not parsed.scheme else None


@auth_bp.post('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('auth.login'))
