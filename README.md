# JobNest

JobNest is a recruiting workspace that lets hiring teams consider work evidence before résumé scores. Job seekers can find openings, apply with a short response or a résumé depending on the role, and track decisions. Recruiters can publish roles and review applications from one dashboard.

![JobNest job board with search, a résumé-optional filter, and a software engineering internship preview](docs/screenshots/job-board.webp)

## The problem

Résumé-based screening can miss people whose strongest experience comes from coursework, personal projects, volunteering, or another career. JobNest gives these candidates a way to show how they approach a task that matters for the role. Its shared question and rating criteria draw on structured assessment guidance. [Harvard Business School’s Hidden Workers study](https://www.hbs.edu/managing-the-future-of-work/research/hidden-workers-untapped-talent) · [OPM’s structured assessment guidance](https://www.opm.gov/policy-data-oversight/assessment-and-selection/structured-interviews/)

## Skills-first applications

1. **Publish a role.** The recruiter writes one job-related question and explains what a strong response shows. Both are public and lock after the first application.
2. **Submit work evidence.** Applicants answer the same question in up to 1,200 characters. A résumé is optional for these roles.
3. **Review the evidence.** Responses appear in submission order, with candidate details and résumé scores behind an expandable panel. The recruiter records a rating against the published criteria before shortlisting or rejecting.

Written examples are self-reported and can contain identifying details. Recruiters can use the response as a starting point for discussion with the candidate.

| Job seeker | Recruiter |
| --- | --- |
| ![Application form displaying the work question, review criteria, and résumé-optional submission](docs/screenshots/skills-first-application.webp) | ![Recruiter review showing a work response alongside the published criteria and rating controls](docs/screenshots/recruiter-review.webp) |

## Run locally

Use Python 3.11. The demo can run on SQLite.

~~~bash
python -m venv .venv
# Activate on Windows PowerShell: .venv\Scripts\Activate.ps1
# Activate on macOS or Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python -c "import secrets; print(secrets.token_hex(32))"
~~~

Copy `.env.example` to `.env`, set `SECRET_KEY` to the generated value, and uncomment `DATABASE_URL=sqlite:///jobnest.db`. Flask creates the database under `instance/` during initialization.

~~~bash
python -m flask --app app init-db
python -m flask --app app seed-demo
python -m flask --app app run
~~~

The optional seed command prompts for a password and creates fictional jobs, applicants, and résumés. Open [JobNest locally](http://127.0.0.1:5000/).

### Demo both roles

1. Sign in as `seeker@jobnest.example` with the password you entered. On the job board, select **Résumé optional**, open **Software Engineering Intern**, and apply with a short debugging example.
2. In a second browser session, sign in as `recruiter@jobnest.example` with the same password. Open the internship’s applicant review, rate the response, and save a shortlist decision.
3. Return to the seeker’s career log to see the status change. The **Backend Engineer** listing demonstrates the résumé-based workflow.

### MySQL and existing installations

For MySQL, create the database, set the `DB_*` values in `.env`, and leave `DATABASE_URL` unset. Run `python -m flask --app app init-db` before starting the app. On an existing SQLite or MySQL database, the same command adds the skills-first fields without replacing existing records. Set `HTTPS_ONLY=1` when serving the app through HTTPS.

## Implementation

- **Stack** · Flask, Jinja, vanilla JavaScript, SQLAlchemy, SQLite or MySQL, pdfplumber, and scikit-learn.
- **Résumé matching** · For attached PDFs, JobNest compares extracted text with the job using TF-IDF and cosine similarity. Scores measure text overlap and are independent of the other applicants. Skills listed as unverified may be absent from the extracted text or phrased differently.
- **Application data** · Each seeker can have one application per job at a time. Résumé downloads are limited to the recruiter who owns the job.

## Tests

~~~bash
python -m unittest discover -s tests -v
~~~

The suite uses SQLite and isolated upload directories. It covers résumé access, PDF validation, job closure, ranking stability, skills-first decisions, and repeatable database upgrades.

## Author

Ashhab Quddusi · [LinkedIn](https://www.linkedin.com/in/ashhab-quddusi/)
