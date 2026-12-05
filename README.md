# Right Solution School of Technology

A responsive online computer-classes platform built with Flask, SQLite, HTML, CSS and JavaScript.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app init-db
flask --app app create-admin
flask --app app run
```

Open `http://127.0.0.1:5000`. Student registrations are held for administrator approval. Create the first admin with the interactive CLI command; do not add default credentials to the application.

## Included workflows

- Ten seeded courses, public course catalog, responsive homepage and student registration/login.
- Password-hashed accounts with student, teacher and admin roles, approval checks, protected dashboards and CSRF tokens on form submissions.
- Student enrollment requests and receipt uploads for Easypaisa, JazzCash or bank transfer. Payment status stays pending and course access stays locked until an administrator manually verifies it.
- Admin course fee editing, student approval, teacher creation and course assignment, payment review and access-controlled receipt downloads.
- Teacher scheduling for Google Meet or Zoom, learning-material uploads, assigned-student lists, attendance and assignment review.
- Student access to live-class links, recorded lessons, notes, assignments, progress and payment history only for verified courses.
- Uploaded files are stored outside the static web root and delivered through role- and enrollment-checked routes.

## Configuration and production notes

Set a stable, private `SECRET_KEY` before deployment. Set `COOKIE_SECURE=true` when serving the application over HTTPS. The built-in Flask development server is for local development only; run behind a production WSGI server and HTTPS in deployment. Back up `instance/school.sqlite3` and the `uploads/` directory.

Payments are not processed by a gateway: staff must verify each uploaded receipt and transaction reference. Meeting links are provided by teachers; OAuth/API provisioning for Google Meet or Zoom is not configured. Configure institution-specific contact details, payment instructions, course imagery and policies before public launch.
