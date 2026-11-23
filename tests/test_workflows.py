from io import BytesIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from sqlalchemy import inspect

from app import create_app
from extensions import db
from models.application import Application
from models.job import Job
from models.resume import Resume
from models.user import User
from utils.helpers import fits_text_column
from utils.ranking import explain_skills, score_resumes


FIXTURES = Path(__file__).resolve().parents[1] / 'demo' / 'resumes'
PASSWORD = 'test-password'


class JobNestWorkflowTests(unittest.TestCase):
    def setUp(self):
        uploads = TemporaryDirectory()
        self.addCleanup(uploads.cleanup)
        self.app = create_app({
            'TESTING': True,
            'SECRET_KEY': 'test-only',
            'SQLALCHEMY_DATABASE_URI': 'sqlite://',
            'UPLOAD_FOLDER': uploads.name,
        })
        runner = self.app.test_cli_runner()
        result = runner.invoke(args=['init-db'])
        self.assertEqual(result.exit_code, 0, result.exception)
        result = runner.invoke(args=['seed-demo', '--password', PASSWORD])
        self.assertEqual(result.exit_code, 0, result.exception)

    def csrf_token(self, client, path):
        response = client.get(path)
        self.assertEqual(response.status_code, 200)
        return re.search(rb'name="csrf_token" value="([^"]+)"', response.data)[1].decode()

    def login(self, client, email):
        csrf = self.csrf_token(client, '/login')
        response = client.post('/login', data={'csrf_token': csrf, 'email': email, 'password': PASSWORD})
        self.assertEqual(response.status_code, 302)

    def test_submit_score_update_and_close_job(self):
        recruiter = self.app.test_client()
        seeker = self.app.test_client()
        self.login(recruiter, 'recruiter@jobnest.example')
        self.login(seeker, 'seeker@jobnest.example')

        fields = {
            'title': 'Flask developer',
            'company': 'Example Studio',
            'location': 'Remote',
            'job_type': 'Full-time',
            'description': 'Build APIs using Python and Flask',
            'requirements': 'Experience with Python and Flask',
            'skills_required': 'Python, Flask',
        }
        post_url = '/recruiter/post-job'
        self.assertEqual(recruiter.post(post_url, data=fields).status_code, 400)
        response = recruiter.post(post_url, data={**fields, 'csrf_token': self.csrf_token(recruiter, post_url)})
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            job_id = Job.query.filter_by(title=fields['title']).one().id
            seeker_id = User.query.filter_by(email='seeker@jobnest.example').one().id
            resume_id = Resume.query.filter_by(user_id=seeker_id).one().id
        apply_url = f'/seeker/apply/{job_id}'
        token = self.csrf_token(seeker, apply_url)
        data = {'csrf_token': token, 'resume_id': resume_id}
        self.assertEqual(seeker.post(apply_url, data=data).status_code, 302)
        self.assertEqual(seeker.post(apply_url, data=data).status_code, 302)

        with self.app.app_context():
            application = Application.query.filter_by(job_id=job_id).one()
            app_id = application.id
            self.assertGreater(application.similarity_score, 0)

        applicants_url = f'/recruiter/job/{job_id}/applicants'
        decision = recruiter.post(f'/recruiter/application/{app_id}/status', data={
            'csrf_token': self.csrf_token(recruiter, applicants_url),
            'status': 'shortlisted',
        })
        self.assertEqual(decision.status_code, 302)
        self.assertIn(b'Shortlisted', seeker.get('/seeker/dashboard').data)
        download = recruiter.get(f'/recruiter/resume/{resume_id}/download')
        self.assertEqual(download.status_code, 200)
        self.assertTrue(download.data.startswith(b'%PDF'))
        download.close()

        edit_url = f'/recruiter/job/{job_id}/edit'
        response = recruiter.post(edit_url, data={
            **fields,
            'csrf_token': self.csrf_token(recruiter, edit_url),
            'title': 'Cellist',
            'description': 'Perform chamber music',
            'requirements': 'Experience playing cello',
            'skills_required': 'Cello',
        })
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertEqual(db.session.get(Application, app_id).similarity_score, 0)
        later_seeker = self.app.test_client()
        self.login(later_seeker, 'sam@jobnest.example')
        response = later_seeker.post(apply_url, data={'csrf_token': self.csrf_token(later_seeker, '/seeker/dashboard')})
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.location.endswith(f'/jobs/{job_id}'))
        with self.app.app_context():
            self.assertEqual(Application.query.filter_by(job_id=job_id).count(), 1)

    def test_resume_upload_validation_and_recruiter_isolation(self):
        recruiter = self.app.test_client()
        seeker = self.app.test_client()
        self.login(recruiter, 'recruiter@jobnest.example')
        self.login(seeker, 'seeker@jobnest.example')
        upload_url = '/seeker/resume/upload'
        csrf = self.csrf_token(seeker, upload_url)
        upload_folder = Path(self.app.config['UPLOAD_FOLDER'])
        files_before = set(upload_folder.iterdir())

        invalid = seeker.post(upload_url, data={
            'csrf_token': csrf,
            'resume_file': (BytesIO(b'plain text'), 'invalid.pdf'),
        }, follow_redirects=True)
        self.assertIn(b'could not be read as a PDF', invalid.data)
        self.assertEqual(set(upload_folder.iterdir()), files_before)

        with (FIXTURES / 'avery.pdf').open('rb') as pdf:
            valid = seeker.post(upload_url, data={'csrf_token': csrf, 'resume_file': (pdf, 'Another Resume.pdf')})
        self.assertEqual(valid.status_code, 302)

        with self.app.app_context():
            new_resume = Resume.query.filter_by(original_name='Another Resume.pdf').one()
            resume_id = new_resume.id
            self.assertIn('Python', new_resume.extracted_text)
            attached_resume_id = Application.query.first().resume_id
            other = User(full_name='Other Recruiter', role='recruiter', email='other@jobnest.example')
            other.set_password(PASSWORD)
            db.session.add(other)
            db.session.commit()
        self.assertEqual(recruiter.get(f'/recruiter/resume/{resume_id}/download').status_code, 404)
        other_recruiter = self.app.test_client()
        self.login(other_recruiter, 'other@jobnest.example')
        self.assertEqual(other_recruiter.get(f'/recruiter/resume/{attached_resume_id}/download').status_code, 404)

    def test_ranking_is_stable_and_explains_punctuated_skills(self):
        job = Job(title='Developer', description='Build Python and C++ services', requirements='SQL', skills_required='Python, C++, C#')
        resume = 'Built Python services with C++.'
        score, = score_resumes(job, [resume])
        self.assertGreaterEqual(score, 0.0)
        self.assertLessEqual(score, 1.0)
        self.assertEqual(score_resumes(job, [resume, 'SQL C#'])[0], score)
        self.assertEqual(explain_skills(job, resume), (['Python', 'C++'], ['C#']))

    def test_mysql_text_limit_counts_utf8_bytes(self):
        self.assertTrue(fits_text_column('a' * 65535))
        self.assertFalse(fits_text_column('🐈' * 16384))

    def test_init_db_upgrades_existing_records_and_can_be_repeated(self):
        old_tables = {
            'jobs': ('evidence_prompt', 'evidence_criteria', 'evidence_locked'),
            'applications': ('evidence_response', 'evidence_rating'),
        }
        with self.app.app_context(), db.engine.begin() as connection:
            legacy_id = Job.query.filter_by(title='Backend Engineer').one().id
            for table, columns in old_tables.items():
                for field in columns:
                    connection.exec_driver_sql(f'ALTER TABLE {table} DROP COLUMN {field}')

        runner = self.app.test_cli_runner()
        for _ in range(2):
            result = runner.invoke(args=['init-db'])
            self.assertEqual(result.exit_code, 0, result.exception)
        with self.app.app_context():
            schema = inspect(db.engine)
            for table, columns in old_tables.items():
                self.assertTrue(set(columns) <= {item['name'] for item in schema.get_columns(table)})
            legacy = db.session.get(Job, legacy_id)
            self.assertEqual(legacy.title, 'Backend Engineer')
            self.assertTrue(legacy.evidence_locked)
            self.assertIsNone(legacy.evidence_prompt)
            self.assertEqual(Application.query.filter_by(job_id=legacy_id).count(), 3)

    def test_skills_first_application_without_resume_and_rated_decision(self):
        recruiter = self.app.test_client()
        seeker = self.app.test_client()
        self.login(recruiter, 'recruiter@jobnest.example')
        self.login(seeker, 'starter@jobnest.example')

        post_url = '/recruiter/post-job'
        fields = {
            'title': 'Junior Backend Intern',
            'company': 'Fieldwork Studio',
            'location': 'Remote',
            'job_type': 'Internship',
            'description': 'Help maintain Python services.',
            'requirements': 'Practice debugging small services.',
            'evidence_prompt': 'Describe a bug you fixed and how you verified it.',
            'evidence_criteria': 'Explains a hypothesis and a repeatable test.',
        }
        token = self.csrf_token(recruiter, post_url)
        recruiter.post(post_url, data={**fields, 'csrf_token': token, 'evidence_criteria': ''})
        with self.app.app_context():
            self.assertIsNone(Job.query.filter_by(title=fields['title']).first())

        published = recruiter.post(post_url, data={**fields, 'csrf_token': token})
        self.assertEqual(published.status_code, 302)
        with self.app.app_context():
            job = Job.query.filter_by(title=fields['title']).one()
            job_id = job.id
            initial_revision = job.evidence_revision
            seeker_id = User.query.filter_by(email='starter@jobnest.example').one().id
            self.assertEqual(Resume.query.filter_by(user_id=seeker_id).count(), 0)

        board = seeker.get('/jobs?resume_optional=1&job_type=Internship')
        self.assertIn(b'Junior Backend Intern', board.data)
        self.assertNotIn(b'Product Design Intern', board.data)
        edit_url = f'/recruiter/job/{job_id}/edit'
        new_prompt = 'Describe a bug from a class project and how you verified the fix.'
        edit_data = {**fields, 'csrf_token': self.csrf_token(recruiter, edit_url), 'is_active': 'on'}
        recruiter.post(edit_url, data={**edit_data, 'evidence_prompt': new_prompt})

        apply_url = f'/seeker/apply/{job_id}'
        apply_token = self.csrf_token(seeker, apply_url)
        answer = 'I reproduced a date-filter bug with two inputs and kept both in a regression test.'
        seeker.post(apply_url, data={
            'csrf_token': apply_token, 'evidence_revision': initial_revision, 'evidence_response': answer,
        })
        with self.app.app_context():
            self.assertEqual(Application.query.filter_by(job_id=job_id).count(), 0)
            current_revision = db.session.get(Job, job_id).evidence_revision
            self.assertNotEqual(initial_revision, current_revision)

        apply_data = {'csrf_token': apply_token, 'evidence_revision': current_revision}
        for response in ('   ', 'a' * 1201):
            seeker.post(apply_url, data={**apply_data, 'evidence_response': response})
        with self.app.app_context():
            self.assertEqual(Application.query.filter_by(job_id=job_id).count(), 0)

        submitted = seeker.post(apply_url, data={**apply_data, 'evidence_response': answer})
        self.assertEqual(submitted.status_code, 302)
        with self.app.app_context():
            application = Application.query.filter_by(job_id=job_id).one()
            self.assertEqual(application.evidence_response, answer)
            self.assertIsNone(application.resume_id)
            self.assertTrue(db.session.get(Job, job_id).evidence_locked)
            app_id = application.id

        applicants_url = f'/recruiter/job/{job_id}/applicants'
        status_url = f'/recruiter/application/{app_id}/status'
        self.assertIn(answer.encode(), recruiter.get(applicants_url).data)
        status_data = {'csrf_token': self.csrf_token(recruiter, applicants_url), 'status': 'shortlisted'}
        for rating in ('', 'invented'):
            recruiter.post(status_url, data={**status_data, 'evidence_rating': rating})
        with self.app.app_context():
            application = db.session.get(Application, app_id)
            self.assertEqual(application.status, 'pending')
            self.assertIsNone(application.evidence_rating)

        decision = recruiter.post(status_url, data={**status_data, 'evidence_rating': 'clear'})
        self.assertEqual(decision.status_code, 302)
        with self.app.app_context():
            application = db.session.get(Application, app_id)
            self.assertEqual((application.status, application.evidence_rating), ('shortlisted', 'clear'))

        seeker.post(f'/seeker/application/{app_id}/withdraw', data={
            'csrf_token': self.csrf_token(seeker, '/seeker/dashboard'),
        })
        recruiter.post(edit_url, data={**edit_data, 'evidence_prompt': 'A different question.'})
        with self.app.app_context():
            self.assertEqual(Application.query.filter_by(job_id=job_id).count(), 0)
            self.assertEqual(db.session.get(Job, job_id).evidence_prompt, new_prompt)


if __name__ == '__main__':
    unittest.main()
