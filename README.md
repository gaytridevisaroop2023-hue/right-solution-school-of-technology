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

## Online preview

[PythonAnywhere app](https://gayatridevi1234.pythonanywhere.com) — deployment URL; availability depends on completing the Web tab configuration and reloading the app.

[Deploy this repository to Render](https://render.com/deploy?repo=https://github.com/gaytridevisaroop2023-hue/right-solution-school-of-technology) using the included `render.yaml`. Sign in to Render, connect the GitHub repository, and click **Apply**; Render will build the app and provide its public URL when deployment finishes. The free preview uses ephemeral storage, so its SQLite database and uploaded files can reset when the service restarts or redeploys. Use persistent storage before relying on it for real students or payments.

### Free PythonAnywhere option

PythonAnywhere's [Beginner plan](https://www.pythonanywhere.com/pricing/) is listed at $0/month and includes one web app. Since this repository is public, you can clone it directly from PythonAnywhere instead of uploading the ZIP:

1. Open **Consoles → Bash** and clone the project:

   ```bash
   git clone https://github.com/gaytridevisaroop2023-hue/right-solution-school-of-technology.git
   cd right-solution-school-of-technology
   ```

2. In the **Web** tab, check which Python version is available. In the Bash console, create a virtual environment using that same version (this example uses Python 3.13), then install the requirements:

   ```bash
   mkvirtualenv --python=/usr/bin/python3.13 school-env
   pip install -r requirements.txt
   ```

3. In **Web**, add a manually configured web app using that same Python version. Set **Source code** to `/home/YOUR_USERNAME/right-solution-school-of-technology` and **Virtualenv** to `/home/YOUR_USERNAME/.virtualenvs/school-env`.
4. Open the WSGI configuration file linked on the Web tab and replace its contents with the following, changing the project path and setting a private, stable `SECRET_KEY`:

   ```python
   import os
   import sys

   project_dir = "/home/YOUR_USERNAME/right-solution-school-of-technology"
   if project_dir not in sys.path:
       sys.path.insert(0, project_dir)

   os.environ["SECRET_KEY"] = "REPLACE_WITH_A_LONG_RANDOM_SECRET"
   os.environ["COOKIE_SECURE"] = "true"

   from app import app as application
   ```

5. In the Bash console, create the administrator with `flask --app app create-admin`, then reload the web app from the Web tab. Your public address will be `https://YOUR_USERNAME.pythonanywhere.com`.

The free tier has resource and outbound-network limits. This is suitable for a preview, not production student records or payments; read the current plan limits before using real data.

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
