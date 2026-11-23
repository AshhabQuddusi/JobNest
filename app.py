import os

import click
from flask import Flask, render_template
from flask_wtf.csrf import CSRFError
from sqlalchemy import inspect, text

from config import Config
from extensions import csrf, db, login_manager


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    if not app.config['SECRET_KEY']:
        raise RuntimeError('Set SECRET_KEY in the environment or in .env before starting JobNest.')

    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from models.user import User
    from routes.auth import auth_bp
    from routes.jobs import jobs_bp
    from routes.main import main_bp
    from routes.recruiter import recruiter_bp
    from routes.seeker import seeker_bp

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(jobs_bp)
    app.register_blueprint(recruiter_bp)
    app.register_blueprint(seeker_bp)

    @app.errorhandler(403)
    def forbidden(error):
        return render_template('errors/403.html'), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def server_error(error):
        return render_template('errors/500.html'), 500

    @app.errorhandler(CSRFError)
    def expired_form(error):
        return render_template(
            'errors/request.html',
            title='Form expired',
            message='Return to the previous page, refresh it, and try your submission again.',
        ), 400

    @app.errorhandler(413)
    def oversized_upload(error):
        size_mb = app.config['MAX_CONTENT_LENGTH'] / (1024 * 1024)
        return render_template(
            'errors/request.html',
            title='File too large',
            message=f'Choose a PDF smaller than {size_mb:g} MB and try again.',
        ), 413

    @app.cli.command('init-db')
    def init_db():
        """Create the tables and add missing skills-evidence fields."""
        db.create_all()
        additions = {
            'jobs': {
                'evidence_prompt': 'TEXT',
                'evidence_criteria': 'TEXT',
                'evidence_locked': 'BOOLEAN NOT NULL DEFAULT FALSE',
            },
            'applications': {
                'evidence_response': 'TEXT',
                'evidence_rating': 'VARCHAR(24)',
            },
        }
        with db.engine.begin() as connection:
            inspector = inspect(connection)
            for table, fields in additions.items():
                existing = {column['name'] for column in inspector.get_columns(table)}
                for name, sql_type in fields.items():
                    if name not in existing:
                        connection.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {sql_type}'))
            connection.execute(text(
                'UPDATE jobs SET evidence_locked = TRUE WHERE evidence_locked = FALSE '
                'AND EXISTS (SELECT 1 FROM applications WHERE applications.job_id = jobs.id)'
            ))
        click.echo('JobNest tables are ready.')

    @app.cli.command('seed-demo')
    @click.option('--password', prompt=True, hide_input=True, confirmation_prompt=True)
    def seed_demo(password):
        """Add fictional jobs and set the demo recruiter password."""
        from utils.demo_data import seed_demo_data

        if len(password) < 8:
            raise click.ClickException('Use a password with at least 8 characters.')
        seed_demo_data(password)
        click.echo('Demo recruiter: recruiter@jobnest.example')

    @app.cli.command('refresh-scores')
    def refresh_scores():
        """Recalculate all stored application scores after upgrading."""
        from models.job import Job
        from utils.ranking import refresh_job_scores

        for job in db.session.scalars(db.select(Job)):
            refresh_job_scores(job)
        db.session.commit()
        click.echo('Application scores refreshed.')

    return app


if __name__ == '__main__':
    create_app().run(port=5000)
