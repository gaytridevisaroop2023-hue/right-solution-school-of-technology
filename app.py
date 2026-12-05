import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

import click
from flask import (
    Flask, abort, flash, g, redirect, render_template, request, send_from_directory,
    session, url_for,
)
from markupsafe import Markup
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

ROOT = Path(__file__).resolve().parent
DATABASE = ROOT / "instance" / "school.sqlite3"
UPLOAD_DIR = ROOT / "uploads"
ALLOWED_RECEIPTS = {"png", "jpg", "jpeg", "pdf"}
ALLOWED_MATERIALS = {"pdf", "png", "jpg", "jpeg", "txt", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "zip", "mp4", "webm"}

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=40 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "").lower() == "true",
)

COURSES = [
    ("Basic Computer Skills", "Build confidence using computers, files, email and everyday productivity tools.", "6 weeks", 5000, "Digital skills"),
    ("MS Word", "Create polished documents, reports and letters with Microsoft Word.", "4 weeks", 3500, "Office productivity"),
    ("MS Excel", "Learn spreadsheets, formulas, charts and practical data skills.", "6 weeks", 4500, "Office productivity"),
    ("MS PowerPoint", "Design clear, engaging presentations from outline to delivery.", "3 weeks", 3000, "Office productivity"),
    ("Computer Programming (C++)", "Learn programming fundamentals, problem solving and object-oriented C++.", "10 weeks", 8000, "Programming"),
    ("Python Programming", "Start coding with Python and build practical projects step by step.", "10 weeks", 8500, "Programming"),
    ("Web Development (HTML, CSS, JavaScript)", "Build responsive websites with the foundations of the modern web.", "12 weeks", 10000, "Development"),
    ("Graphic Designing", "Explore visual design, composition, typography and creative software workflows.", "8 weeks", 7000, "Creative"),
    ("Computer Fundamentals", "Understand computer hardware, software, operating systems and safe computing.", "4 weeks", 3500, "Digital skills"),
    ("Internet and Digital Skills", "Use the internet safely, communicate online and work confidently with digital services.", "4 weeks", 3500, "Digital skills"),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('student','teacher','admin')),
    approved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    duration TEXT NOT NULL,
    fee INTEGER NOT NULL DEFAULT 0 CHECK (fee >= 0),
    category TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS teacher_courses (
    teacher_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    PRIMARY KEY (teacher_id, course_id)
);
CREATE TABLE IF NOT EXISTS enrollments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','active')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, course_id)
);
CREATE TABLE IF NOT EXISTS payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    enrollment_id INTEGER NOT NULL REFERENCES enrollments(id) ON DELETE CASCADE,
    amount INTEGER NOT NULL,
    method TEXT NOT NULL,
    reference TEXT NOT NULL,
    receipt TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','verified','rejected')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TEXT
);
CREATE TABLE IF NOT EXISTS live_classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    teacher_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    starts_at TEXT NOT NULL,
    meeting_url TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS materials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    teacher_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL CHECK (kind IN ('lecture','notes','assignment')),
    filename TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS progress (
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(student_id, material_id)
);
CREATE TABLE IF NOT EXISTS attendance (
    class_id INTEGER NOT NULL REFERENCES live_classes(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    present INTEGER NOT NULL DEFAULT 1,
    marked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(class_id, student_id)
);
CREATE TABLE IF NOT EXISTS submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id INTEGER NOT NULL REFERENCES materials(id) ON DELETE CASCADE,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted','reviewed')),
    feedback TEXT NOT NULL DEFAULT '',
    submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TEXT,
    UNIQUE(material_id, student_id)
);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at TEXT
);
"""


def get_db():
    if "db" not in g:
        DATABASE.parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript(SCHEMA)
    db.executemany(
        "INSERT OR IGNORE INTO courses(title, description, duration, fee, category) VALUES (?, ?, ?, ?, ?)",
        COURSES,
    )
    db.commit()


def current_user():
    if "user" not in g:
        user_id = session.get("user_id")
        g.user = get_db().execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone() if user_id else None
    return g.user


@app.before_request
def protect_post_requests():
    if request.method == "POST":
        expected = session.get("csrf_token", "")
        supplied = request.form.get("csrf_token", "")
        if not expected or not supplied or not secrets.compare_digest(expected, supplied):
            abort(400)


@app.context_processor
def inject_user():
    token = session.setdefault("csrf_token", secrets.token_urlsafe(32))
    return {
        "current_user": current_user(),
        "csrf_field": lambda: Markup(f'<input type="hidden" name="csrf_token" value="{token}">'),
    }


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = current_user()
        if not user:
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login", next=request.path))
        if not user["approved"]:
            session.clear()
            flash("Your account is awaiting administrator approval.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user()["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def has_course_access(user_id, course_id):
    return get_db().execute(
        """SELECT 1 FROM enrollments
           WHERE student_id=? AND course_id=? AND status='active'""",
        (user_id, course_id),
    ).fetchone() is not None


def can_manage_course(user, course_id):
    if user["role"] == "admin":
        return True
    return get_db().execute(
        "SELECT 1 FROM teacher_courses WHERE teacher_id=? AND course_id=?",
        (user["id"], course_id),
    ).fetchone() is not None


def allowed_file(filename, extensions):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in extensions


def save_upload(file, extensions):
    if not file or not file.filename or not allowed_file(file.filename, extensions):
        return None
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    original = secure_filename(file.filename)
    stored = f"{uuid.uuid4().hex}_{original}"
    file.save(UPLOAD_DIR / stored)
    return stored


def notify(user_id, message):
    get_db().execute("INSERT INTO notifications(user_id, message) VALUES (?, ?)", (user_id, message))


@app.get("/")
def home():
    courses = get_db().execute("SELECT * FROM courses ORDER BY id").fetchall()
    return render_template("home.html", courses=courses)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 10:
            flash("Enter your name and email, and choose a password with at least 10 characters.", "error")
            return render_template("auth.html", mode="register")
        try:
            get_db().execute(
                "INSERT INTO users(name,email,password_hash,role,approved) VALUES(?,?,?,'student',0)",
                (name, email, generate_password_hash(password)),
            )
            get_db().commit()
        except sqlite3.IntegrityError:
            flash("An account with that email already exists.", "error")
            return render_template("auth.html", mode="register")
        flash("Registration received. An administrator must approve your account before you can sign in.", "success")
        return redirect(url_for("login"))
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email, password = request.form.get("email", "").strip().lower(), request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Email or password is incorrect.", "error")
        elif not user["approved"]:
            flash("Your account is awaiting administrator approval.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("dashboard"))
    return render_template("auth.html", mode="login")


@app.post("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.get("/dashboard")
@login_required
def dashboard():
    db, user = get_db(), current_user()
    courses = db.execute("SELECT * FROM courses ORDER BY title").fetchall()
    if user["role"] == "admin":
        students = db.execute("SELECT * FROM users WHERE role='student' ORDER BY created_at DESC").fetchall()
        teachers = db.execute("SELECT * FROM users WHERE role='teacher' ORDER BY name").fetchall()
        payments = db.execute(
            """SELECT p.*, u.name student_name, c.title course_title
               FROM payments p JOIN enrollments e ON e.id=p.enrollment_id
               JOIN users u ON u.id=e.student_id JOIN courses c ON c.id=e.course_id
               ORDER BY p.created_at DESC"""
        ).fetchall()
        return render_template("dashboard.html", view="admin", courses=courses, students=students, teachers=teachers, payments=payments)
    if user["role"] == "teacher":
        assigned = db.execute(
            """SELECT c.* FROM courses c JOIN teacher_courses tc ON tc.course_id=c.id
               WHERE tc.teacher_id=? ORDER BY c.title""", (user["id"],)
        ).fetchall()
        ids = [course["id"] for course in assigned]
        classes = []
        learners = []
        materials = []
        submissions = []
        if ids:
            marks = ",".join("?" for _ in ids)
            classes = db.execute(f"SELECT lc.*, c.title course_title FROM live_classes lc JOIN courses c ON c.id=lc.course_id WHERE lc.course_id IN ({marks}) ORDER BY lc.starts_at", ids).fetchall()
            learners = db.execute(f"""SELECT DISTINCT u.id,u.name,u.email,c.title course_title FROM enrollments e
                JOIN users u ON u.id=e.student_id JOIN courses c ON c.id=e.course_id
                WHERE e.status='active' AND e.course_id IN ({marks}) ORDER BY c.title,u.name""", ids).fetchall()
            materials = db.execute(f"SELECT m.*,c.title course_title FROM materials m JOIN courses c ON c.id=m.course_id WHERE m.course_id IN ({marks}) ORDER BY m.created_at DESC", ids).fetchall()
            submissions = db.execute(f"""SELECT s.*,m.title assignment_title,u.name student_name,c.title course_title
                FROM submissions s JOIN materials m ON m.id=s.material_id JOIN users u ON u.id=s.student_id
                JOIN courses c ON c.id=m.course_id WHERE m.course_id IN ({marks}) ORDER BY s.submitted_at DESC""", ids).fetchall()
        return render_template("dashboard.html", view="teacher", courses=assigned, classes=classes, learners=learners, materials=materials, submissions=submissions)

    enrolled = db.execute(
        """SELECT c.*,e.status enrollment_status,e.id enrollment_id FROM enrollments e
           JOIN courses c ON c.id=e.course_id WHERE e.student_id=? ORDER BY c.title""", (user["id"],)
    ).fetchall()
    active_ids = [c["id"] for c in enrolled if c["enrollment_status"] == "active"]
    classes, materials, payments, attendance, notifications = [], [], [], [], []
    if active_ids:
        marks = ",".join("?" for _ in active_ids)
        classes = db.execute(f"""SELECT lc.*,c.title course_title FROM live_classes lc JOIN courses c ON c.id=lc.course_id
            WHERE lc.course_id IN ({marks}) ORDER BY lc.starts_at""", active_ids).fetchall()
        materials = db.execute(f"""SELECT m.*,c.title course_title, p.completed_at,s.status submission_status,s.feedback
            FROM materials m JOIN courses c ON c.id=m.course_id
            LEFT JOIN progress p ON p.material_id=m.id AND p.student_id=?
            LEFT JOIN submissions s ON s.material_id=m.id AND s.student_id=?
            WHERE m.course_id IN ({marks}) ORDER BY m.created_at DESC""",
            [user["id"], user["id"], *active_ids]).fetchall()
        attendance = db.execute(f"""SELECT a.present,a.marked_at,lc.title,lc.starts_at,c.title course_title
            FROM attendance a JOIN live_classes lc ON lc.id=a.class_id JOIN courses c ON c.id=lc.course_id
            WHERE a.student_id=? AND lc.course_id IN ({marks}) ORDER BY lc.starts_at DESC""", [user["id"], *active_ids]).fetchall()
    payments = db.execute("""SELECT p.*,c.title course_title FROM payments p JOIN enrollments e ON e.id=p.enrollment_id
        JOIN courses c ON c.id=e.course_id WHERE e.student_id=? ORDER BY p.created_at DESC""", (user["id"],)).fetchall()
    notifications = db.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 10", (user["id"],)).fetchall()
    return render_template("dashboard.html", view="student", courses=courses, enrolled=enrolled, classes=classes, materials=materials, payments=payments, attendance=attendance, notifications=notifications)


@app.post("/enroll/<int:course_id>")
@roles_required("student")
def enroll(course_id):
    db = get_db()
    course = db.execute("SELECT * FROM courses WHERE id=?", (course_id,)).fetchone()
    if not course:
        abort(404)
    db.execute("INSERT OR IGNORE INTO enrollments(student_id,course_id) VALUES(?,?)", (current_user()["id"], course_id))
    db.commit()
    flash(f"Enrollment request for {course['title']} created. Submit payment details to request access.", "success")
    return redirect(url_for("dashboard"))


@app.post("/payments/<int:enrollment_id>")
@roles_required("student")
def submit_payment(enrollment_id):
    db = get_db()
    enrollment = db.execute("""SELECT e.*,c.fee,c.title FROM enrollments e JOIN courses c ON c.id=e.course_id
        WHERE e.id=? AND e.student_id=?""", (enrollment_id, current_user()["id"])).fetchone()
    if not enrollment:
        abort(404)
    reference = request.form.get("reference", "").strip()
    method = request.form.get("method", "")
    if method not in {"Easypaisa", "JazzCash", "Bank Transfer"} or not reference:
        flash("Select a payment method and provide the transaction reference.", "error")
        return redirect(url_for("dashboard"))
    receipt = save_upload(request.files.get("receipt"), ALLOWED_RECEIPTS)
    if not receipt:
        flash("Upload a JPG, PNG or PDF payment receipt.", "error")
        return redirect(url_for("dashboard"))
    db.execute("INSERT INTO payments(enrollment_id,amount,method,reference,receipt) VALUES(?,?,?,?,?)",
               (enrollment_id, enrollment["fee"], method, reference, receipt))
    db.commit()
    flash("Payment submitted for manual verification. Course access remains locked until an administrator approves it.", "success")
    return redirect(url_for("dashboard"))


@app.get("/admin/payments/<int:payment_id>/receipt")
@roles_required("admin")
def admin_receipt(payment_id):
    payment = get_db().execute("SELECT receipt FROM payments WHERE id=?", (payment_id,)).fetchone()
    if not payment or not payment["receipt"]:
        abort(404)
    return send_from_directory(UPLOAD_DIR, payment["receipt"], as_attachment=True)


@app.post("/admin/users/<int:user_id>/approve")
@roles_required("admin")
def approve_user(user_id):
    db = get_db()
    db.execute("UPDATE users SET approved=1 WHERE id=? AND role IN ('student','teacher')", (user_id,))
    notify(user_id, "Your account has been approved. You can now sign in.")
    db.commit()
    flash("Account approved.", "success")
    return redirect(url_for("dashboard"))


@app.post("/admin/teachers")
@roles_required("admin")
def create_teacher():
    name, email, password = (request.form.get(k, "").strip() for k in ("name", "email", "password"))
    if not name or not email or len(password) < 10:
        flash("Teacher name, email and a password of at least 10 characters are required.", "error")
        return redirect(url_for("dashboard"))
    try:
        db = get_db()
        db.execute("INSERT INTO users(name,email,password_hash,role,approved) VALUES(?,?,?,'teacher',1)",
                   (name, email.lower(), generate_password_hash(password)))
        db.commit()
        flash("Teacher account created.", "success")
    except sqlite3.IntegrityError:
        flash("That email address is already in use.", "error")
    return redirect(url_for("dashboard"))


@app.post("/admin/courses/<int:course_id>")
@roles_required("admin")
def update_course(course_id):
    try:
        fee = max(0, int(request.form.get("fee", "")))
    except ValueError:
        flash("Enter a valid non-negative course fee.", "error")
        return redirect(url_for("dashboard"))
    db = get_db()
    db.execute("UPDATE courses SET fee=? WHERE id=?", (fee, course_id))
    db.commit()
    flash("Course fee updated.", "success")
    return redirect(url_for("dashboard"))


@app.post("/admin/assign")
@roles_required("admin")
def assign_teacher():
    try:
        teacher_id, course_id = int(request.form["teacher_id"]), int(request.form["course_id"])
    except (KeyError, ValueError):
        abort(400)
    db = get_db()
    teacher = db.execute("SELECT id FROM users WHERE id=? AND role='teacher'", (teacher_id,)).fetchone()
    course = db.execute("SELECT id FROM courses WHERE id=?", (course_id,)).fetchone()
    if not teacher or not course:
        abort(400)
    db.execute("INSERT OR IGNORE INTO teacher_courses(teacher_id,course_id) VALUES(?,?)", (teacher_id, course_id))
    db.commit()
    flash("Teacher assigned to course.", "success")
    return redirect(url_for("dashboard"))


@app.post("/admin/payments/<int:payment_id>/<decision>")
@roles_required("admin")
def review_payment(payment_id, decision):
    if decision not in {"verify", "reject"}:
        abort(404)
    db = get_db()
    payment = db.execute("""SELECT p.*,e.student_id,e.course_id,c.title FROM payments p
        JOIN enrollments e ON e.id=p.enrollment_id JOIN courses c ON c.id=e.course_id
        WHERE p.id=? AND p.status='pending'""", (payment_id,)).fetchone()
    if not payment:
        abort(404)
    status = "verified" if decision == "verify" else "rejected"
    db.execute("UPDATE payments SET status=?,reviewed_at=? WHERE id=?",
               (status, datetime.now(timezone.utc).isoformat(timespec="minutes"), payment_id))
    if status == "verified":
        db.execute("UPDATE enrollments SET status='active' WHERE id=?", (payment["enrollment_id"],))
    notify(payment["student_id"], f"Your payment for {payment['title']} was {status}.")
    db.commit()
    flash(f"Payment {status}.", "success")
    return redirect(url_for("dashboard"))


@app.post("/classes")
@roles_required("teacher", "admin")
def schedule_class():
    db, user = get_db(), current_user()
    try:
        course_id = int(request.form["course_id"])
    except (KeyError, ValueError):
        abort(400)
    title = request.form.get("title", "").strip()
    starts_at = request.form.get("starts_at", "").strip()
    meeting_url = request.form.get("meeting_url", "").strip()
    if not title or not starts_at or not meeting_url.startswith(("https://meet.google.com/", "https://zoom.us/")):
        flash("Enter a title, start time, and a valid Google Meet or Zoom URL.", "error")
        return redirect(url_for("dashboard"))
    if not can_manage_course(user, course_id):
        abort(403)
    db.execute("INSERT INTO live_classes(course_id,teacher_id,title,starts_at,meeting_url) VALUES(?,?,?,?,?)",
               (course_id, user["id"], title, starts_at, meeting_url))
    db.commit()
    flash("Live class scheduled.", "success")
    return redirect(url_for("dashboard"))


@app.get("/classes/<int:class_id>/join")
@roles_required("student", "teacher", "admin")
def join_class(class_id):
    db, user = get_db(), current_user()
    live_class = db.execute("SELECT * FROM live_classes WHERE id=?", (class_id,)).fetchone()
    if not live_class:
        abort(404)
    if user["role"] == "student" and not has_course_access(user["id"], live_class["course_id"]):
        abort(403)
    if user["role"] == "teacher" and not can_manage_course(user, live_class["course_id"]):
        abort(403)
    return redirect(live_class["meeting_url"])


@app.post("/materials")
@roles_required("teacher", "admin")
def upload_material():
    db, user = get_db(), current_user()
    try:
        course_id = int(request.form["course_id"])
    except (KeyError, ValueError):
        abort(400)
    if not can_manage_course(user, course_id):
        abort(403)
    kind = request.form.get("kind", "")
    if kind not in {"lecture", "notes", "assignment"}:
        abort(400)
    file = request.files.get("file")
    filename = save_upload(file, ALLOWED_MATERIALS)
    if not filename:
        flash("Choose a supported file (PDF, office document, image, ZIP or MP4/WebM video).", "error")
        return redirect(url_for("dashboard"))
    title = request.form.get("title", "").strip()
    if not title:
        (UPLOAD_DIR / filename).unlink(missing_ok=True)
        flash("A title is required.", "error")
        return redirect(url_for("dashboard"))
    db.execute("INSERT INTO materials(course_id,teacher_id,title,description,kind,filename) VALUES(?,?,?,?,?,?)",
               (course_id, user["id"], title, request.form.get("description", "").strip(), kind, filename))
    db.commit()
    flash("Learning material uploaded.", "success")
    return redirect(url_for("dashboard"))


@app.get("/materials/<int:material_id>/download")
@roles_required("student", "teacher", "admin")
def download_material(material_id):
    db, user = get_db(), current_user()
    material = db.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
    if not material:
        abort(404)
    if user["role"] == "student" and not has_course_access(user["id"], material["course_id"]):
        abort(403)
    if user["role"] == "teacher" and not can_manage_course(user, material["course_id"]):
        abort(403)
    return send_from_directory(UPLOAD_DIR, material["filename"], as_attachment=material["kind"] != "lecture")


@app.post("/materials/<int:material_id>/complete")
@roles_required("student")
def complete_material(material_id):
    db = get_db()
    material = db.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
    if not material:
        abort(404)
    if not has_course_access(current_user()["id"], material["course_id"]):
        abort(403)
    db.execute("INSERT OR IGNORE INTO progress(student_id,material_id) VALUES(?,?)",
               (current_user()["id"], material_id))
    db.commit()
    flash("Lesson marked complete.", "success")
    return redirect(url_for("dashboard"))


@app.post("/assignments/<int:material_id>/submit")
@roles_required("student")
def submit_assignment(material_id):
    db = get_db()
    assignment = db.execute(
        "SELECT * FROM materials WHERE id=? AND kind='assignment'", (material_id,)
    ).fetchone()
    if not assignment:
        abort(404)
    student_id = current_user()["id"]
    if not has_course_access(student_id, assignment["course_id"]):
        abort(403)
    filename = save_upload(request.files.get("file"), ALLOWED_MATERIALS - {"mp4", "webm"})
    if not filename:
        flash("Choose a supported assignment file (PDF, office document, image, ZIP or text file).", "error")
        return redirect(url_for("dashboard"))
    db.execute("""INSERT INTO submissions(material_id,student_id,filename) VALUES(?,?,?)
        ON CONFLICT(material_id,student_id) DO UPDATE SET filename=excluded.filename,status='submitted',
        feedback='',submitted_at=CURRENT_TIMESTAMP,reviewed_at=NULL""",
        (material_id, student_id, filename))
    db.commit()
    flash("Assignment submitted to your teacher.", "success")
    return redirect(url_for("dashboard"))


@app.get("/submissions/<int:submission_id>/download")
@roles_required("student", "teacher", "admin")
def download_submission(submission_id):
    db, user = get_db(), current_user()
    submission = db.execute("""SELECT s.*,m.course_id FROM submissions s JOIN materials m ON m.id=s.material_id
        WHERE s.id=?""", (submission_id,)).fetchone()
    if not submission:
        abort(404)
    if user["role"] == "student" and submission["student_id"] != user["id"]:
        abort(403)
    if user["role"] == "teacher" and not can_manage_course(user, submission["course_id"]):
        abort(403)
    return send_from_directory(UPLOAD_DIR, submission["filename"], as_attachment=True)


@app.post("/submissions/<int:submission_id>/review")
@roles_required("teacher", "admin")
def review_submission(submission_id):
    db, user = get_db(), current_user()
    submission = db.execute("""SELECT s.*,m.course_id FROM submissions s
        JOIN materials m ON m.id=s.material_id WHERE s.id=?""", (submission_id,)).fetchone()
    if not submission:
        abort(404)
    if not can_manage_course(user, submission["course_id"]):
        abort(403)
    feedback = request.form.get("feedback", "").strip()
    db.execute("UPDATE submissions SET status='reviewed',feedback=?,reviewed_at=CURRENT_TIMESTAMP WHERE id=?",
               (feedback, submission_id))
    notify(submission["student_id"], "Your teacher reviewed an assignment submission.")
    db.commit()
    flash("Assignment feedback saved.", "success")
    return redirect(url_for("dashboard"))


@app.post("/classes/<int:class_id>/attendance")
@roles_required("teacher", "admin")
def mark_attendance(class_id):
    db, user = get_db(), current_user()
    live_class = db.execute("SELECT * FROM live_classes WHERE id=?", (class_id,)).fetchone()
    if not live_class:
        abort(404)
    if not can_manage_course(user, live_class["course_id"]):
        abort(403)
    student_id = request.form.get("student_id", type=int)
    present = request.form.get("present") == "1"
    if not student_id or not has_course_access(student_id, live_class["course_id"]):
        abort(400)
    db.execute("""INSERT INTO attendance(class_id,student_id,present) VALUES(?,?,?)
        ON CONFLICT(class_id,student_id) DO UPDATE SET present=excluded.present,marked_at=CURRENT_TIMESTAMP""",
        (class_id, student_id, int(present)))
    db.commit()
    flash("Attendance saved.", "success")
    return redirect(url_for("dashboard"))


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="You don't have permission to access this resource."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="We couldn't find that page."), 404


@app.cli.command("init-db")
def init_db_command():
    init_db()
    click.echo("Database initialized.")


@app.cli.command("create-admin")
@click.option("--name", prompt=True)
@click.option("--email", prompt=True)
@click.password_option()
def create_admin(name, email, password):
    init_db()
    db = get_db()
    try:
        db.execute("INSERT INTO users(name,email,password_hash,role,approved) VALUES(?,?,?,'admin',1)",
                   (name.strip(), email.strip().lower(), generate_password_hash(password)))
        db.commit()
    except sqlite3.IntegrityError as exc:
        raise click.ClickException("That email address is already registered.") from exc
    click.echo("Administrator account created.")


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
