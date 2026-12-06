import json
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from urllib.parse import quote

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
    MAX_CONTENT_LENGTH=80 * 1024 * 1024,
    SEND_FILE_MAX_AGE_DEFAULT=86400,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "").lower() == "true",
)


def compute_asset_version():
    static_dir = ROOT / "static"
    mtimes = [int(p.stat().st_mtime) for p in static_dir.glob("*") if p.is_file()]
    return str(max(mtimes)) if mtimes else "1"


ASSET_VERSION = compute_asset_version()
WHATSAPP_NUMBER = "+923313886544"
WHATSAPP_MESSAGE = "Hello Right Solution School, I want to know more about your computer courses."
WHATSAPP_URL = f"https://wa.me/{WHATSAPP_NUMBER.lstrip('+')}?text={quote(WHATSAPP_MESSAGE)}"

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

COURSE_DETAILS = {
    "Basic Computer Skills": {
        "level": "Beginner Friendly",
        "schedule_info": "3 Live Classes / Week + Recorded Videos",
        "overview": "Designed for absolute beginners, students, and professionals who want complete confidence operating a computer. You will master Windows navigation, file organization, typing, email etiquette, cloud drives, and everyday digital tools through guided step-by-step practice.",
        "syllabus": [
            {"module": "Week 1: Getting Started with Windows & Hardware", "topics": ["Computer components, keyboard shortcuts & mouse mastery", "Desktop, taskbar, settings & display personalization", "Creating, organizing & searching folders safely"]},
            {"module": "Week 2: Typing Fluency & File Management", "topics": ["Touch typing accuracy and speed drills", "USB drives, zipping/unzipping files & PDF basics", "Managing downloads, backups & storage space"]},
            {"module": "Week 3: Email & Online Communication", "topics": ["Setting up and managing Gmail professionally", "Sending attachments, CC/BCC & organizing inbox labels", "Joining Zoom and Google Meet online classes"]},
            {"module": "Week 4-6: Everyday Digital Productivity & Capstone", "topics": ["Google Drive, online forms & document sharing", "Safe browsing, password hygiene & scam awareness", "Practical computer proficiency assessment"]},
        ],
        "outcomes": [
            "Operate a Windows PC or laptop confidently and independently",
            "Organize folders, documents, PDFs, and backups without losing files",
            "Write professional emails and collaborate via cloud storage",
            "Join online classes, video meetings, and digital portals smoothly",
            "Practice safe internet habits and protect personal accounts",
        ],
    },
    "MS Word": {
        "level": "Beginner to Intermediate",
        "schedule_info": "3 Live Classes / Week + Practice Files",
        "overview": "Master Microsoft Word from clean document formatting to professional business reports, resumes, and academic papers. Learn styles, page layout, tables, mail merge, and automated tables of contents with real-world templates.",
        "syllabus": [
            {"module": "Week 1: Interface, Typography & Paragraph Formatting", "topics": ["Ribbons, quick access toolbar & keyboard shortcuts", "Font hierarchy, line spacing, alignment & borders", "Bullets, numbering & multi-level lists"]},
            {"module": "Week 2: Page Layout, Tables & Visual Elements", "topics": ["Margins, orientation, columns & section breaks", "Designing structured tables, headers & footers", "Inserting shapes, icons, charts & SmartArt"]},
            {"module": "Week 3: Long Documents & Automation", "topics": ["Heading styles & automatic Table of Contents", "Footnotes, citations, cover pages & watermarks", "Track Changes, comments & collaborative review"]},
            {"module": "Week 4: Mail Merge & Professional Templates", "topics": ["Creating CVs, official letters & invoices", "Running Mail Merge for bulk letters and certificates", "Exporting print-ready and accessible PDFs"]},
        ],
        "outcomes": [
            "Format clean, print-ready CVs, reports, and business letters",
            "Build structured multi-page documents using Styles and Table of Contents",
            "Use Mail Merge to automate personalized letters and labels",
            "Collaborate on drafts using Track Changes and review comments",
            "Export polished PDFs with consistent margins and headers",
        ],
    },
    "MS Excel": {
        "level": "Beginner to Advanced",
        "schedule_info": "3 Live Classes / Week + Real Datasets",
        "overview": "Turn raw numbers into clear decisions with Microsoft Excel. From essential formulas and conditional formatting to PivotTables, XLOOKUP/VLOOKUP, and business dashboards, this course builds job-ready spreadsheet fluency.",
        "syllabus": [
            {"module": "Week 1: Spreadsheet Foundations & Data Entry", "topics": ["Workbooks, cell referencing (relative & absolute)", "Number formatting, AutoFill & Flash Fill", "Sorting, filtering & cleaning messy lists"]},
            {"module": "Week 2: Core & Logical Formulas", "topics": ["SUM, AVERAGE, COUNT, COUNTA & MIN/MAX", "IF, nested IF, AND, OR & IFS logic", "SUMIF, COUNTIF & AVERAGEIF reporting"]},
            {"module": "Week 3: Lookup Functions & Data Validation", "topics": ["VLOOKUP, HLOOKUP & modern XLOOKUP", "Dropdown lists, data validation & error handling (IFERROR)", "Text and date functions (LEFT, RIGHT, MID, DATEDIF)"]},
            {"module": "Week 4-6: Charts, PivotTables & Dashboards", "topics": ["Conditional formatting rules & visual KPIs", "Building interactive PivotTables and Slicers", "Creating an automated monthly sales & expense dashboard"]},
        ],
        "outcomes": [
            "Write accurate formulas using IF, SUMIF, COUNTIF, and VLOOKUP/XLOOKUP",
            "Clean, validate, and structure large spreadsheets efficiently",
            "Summarize thousands of rows in seconds using PivotTables",
            "Design clear executive charts and interactive dashboards",
            "Automate repetitive office calculations and monthly reports",
        ],
    },
    "MS PowerPoint": {
        "level": "Beginner to Intermediate",
        "schedule_info": "3 Live Classes / Week + Slide Templates",
        "overview": "Learn how to plan, structure, and design persuasive presentations in Microsoft PowerPoint. Move beyond cluttered bullet slides by mastering visual hierarchy, Slide Master, custom diagrams, animations, and confident delivery.",
        "syllabus": [
            {"module": "Week 1: Storytelling & Slide Master Foundations", "topics": ["Structuring a presentation from outline to story", "Working with Slide Master, themes & brand colors", "Grid alignment, whitespace & readable typography"]},
            {"module": "Week 2: Visual Design, Charts & SmartArt", "topics": ["Transforming text into clean infographics & SmartArt", "Embedding Excel charts, tables & high-res imagery", "Iconography, shapes & custom visual callouts"]},
            {"module": "Week 3: Motion, Transitions & Delivery", "topics": ["Purposeful animations & Morph transitions", "Speaker notes, Presenter View & timing rehearsal", "Exporting handouts, PDFs & presentation videos"]},
        ],
        "outcomes": [
            "Design clean, modern slides that communicate ideas at a glance",
            "Maintain consistent branding across decks using Slide Master",
            "Present data visually with tailored charts and diagrams",
            "Use subtle animations and Morph transitions professionally",
            "Deliver business, academic, and project pitches with confidence",
        ],
    },
    "Computer Programming (C++)": {
        "level": "Beginner to Intermediate",
        "schedule_info": "3 Live Coding Classes / Week + Lab Tasks",
        "overview": "Build a rock-solid foundation in computer science and software logic using C++. You will progress from variables, loops, and functions to arrays, pointers, and Object-Oriented Programming (OOP) through hands-on coding exercises.",
        "syllabus": [
            {"module": "Week 1-2: Programming Basics & Control Flow", "topics": ["How compilers work, setting up IDE & first C++ program", "Variables, data types, operators & input/output", "If-else statements, switch cases & nested conditions"]},
            {"module": "Week 3-4: Loops, Functions & Problem Solving", "topics": ["For, while & do-while loops with pattern problems", "Functions, parameters, pass-by-value vs reference", "Recursion and modular program structure"]},
            {"module": "Week 5-7: Arrays, Strings & Pointers", "topics": ["1D & 2D arrays, searching & sorting algorithms", "Strings, structs & memory basics with pointers", "Dynamic memory allocation and file handling"]},
            {"module": "Week 8-10: Object-Oriented Programming (OOP)", "topics": ["Classes, objects, constructors & encapsulation", "Inheritance, polymorphism & virtual functions", "Final console management system project"]},
        ],
        "outcomes": [
            "Think algorithmically and break down coding problems step by step",
            "Write clean, bug-free C++ programs using loops, arrays, and functions",
            "Understand memory concepts, pointers, and file I/O",
            "Apply Object-Oriented Programming principles (classes, inheritance, polymorphism)",
            "Complete a real-world console application in C++",
        ],
    },
    "Python Programming": {
        "level": "Beginner to Intermediate",
        "schedule_info": "3 Live Coding Classes / Week + Mini Projects",
        "overview": "Start your programming career with Python—the world's most versatile language for web backends, automation, and data. Learn clean syntax, data structures, OOP, APIs, and build practical portfolio projects step by step.",
        "syllabus": [
            {"module": "Week 1-2: Python Core & Control Structures", "topics": ["Installing Python, VS Code & running scripts", "Variables, strings, numbers & user input", "Conditionals, loops & debugging common errors"]},
            {"module": "Week 3-4: Data Structures & Functions", "topics": ["Lists, tuples, dictionaries & sets", "Writing reusable functions, modules & packages", "List comprehensions & error handling (try/except)"]},
            {"module": "Week 5-7: Files, OOP & Practical Automation", "topics": ["Reading/writing CSV, JSON & text files", "Object-Oriented Programming in Python", "Automating tasks & working with external libraries"]},
            {"module": "Week 8-10: Databases, Web APIs & Capstone", "topics": ["Working with SQLite databases in Python", "Fetching live data from REST APIs using JSON", "Building and presenting a final Python project"]},
        ],
        "outcomes": [
            "Write clean, readable Python scripts for everyday automation",
            "Choose and manipulate lists, dictionaries, sets, and tuples effectively",
            "Structure larger programs with functions, modules, and OOP",
            "Read/write files, query SQLite databases, and consume web APIs",
            "Graduate with hands-on Python projects ready for your portfolio",
        ],
    },
    "Web Development (HTML, CSS, JavaScript)": {
        "level": "Beginner to Job-Ready",
        "schedule_info": "3 Live Coding Classes / Week + Portfolio Builds",
        "overview": "Learn how modern websites are engineered from scratch. Starting with semantic HTML5 and responsive CSS3 (Flexbox & Grid), you will advance into JavaScript interactivity, DOM manipulation, and deploying live websites online.",
        "syllabus": [
            {"module": "Week 1-3: Semantic HTML5 & Modern Structure", "topics": ["HTML document structure, headings, links & media", "Forms, tables, accessibility & SEO-friendly tags", "Building multi-page website layouts"]},
            {"module": "Week 4-6: CSS3 Styling, Flexbox & Grid", "topics": ["Box model, typography, colors & CSS variables", "Flexbox & CSS Grid for modern page layouts", "Responsive design with media queries for mobile & desktop"]},
            {"module": "Week 7-9: JavaScript Programming & DOM", "topics": ["Variables, functions, arrays, objects & events", "Manipulating the DOM, modals, tabs & form validation", "LocalStorage & working with JSON data"]},
            {"module": "Week 10-12: APIs, Git & Final Website Project", "topics": ["Fetching API data with async/await", "GitHub basics & hosting live projects online", "Responsive multi-section capstone website"]},
        ],
        "outcomes": [
            "Build semantic, accessible, and SEO-friendly HTML5 pages",
            "Craft responsive mobile-first layouts using Flexbox and CSS Grid",
            "Add dynamic user interactions with modern JavaScript and DOM APIs",
            "Connect frontend pages to live data with Fetch API and JSON",
            "Deploy a complete responsive portfolio website to the web",
        ],
    },
    "Graphic Designing": {
        "level": "Beginner to Intermediate",
        "schedule_info": "3 Live Studio Classes / Week + Design Critiques",
        "overview": "Develop an eye for visual communication and master industry-standard design principles. Learn composition, color theory, typography, branding, social media graphics, and print-ready layouts with personalized teacher feedback.",
        "syllabus": [
            {"module": "Week 1-2: Design Principles, Color & Typography", "topics": ["Balance, contrast, alignment, hierarchy & whitespace", "Color psychology, palettes & RGB vs CMYK", "Font pairing, readability & typographic posters"]},
            {"module": "Week 3-4: Vector Illustration & Logo Design", "topics": ["Shapes, pen tool, paths & custom vector icons", "Brand identity basics & crafting memorable logos", "Creating business cards & stationery mockups"]},
            {"module": "Week 5-6: Photo Editing & Social Media Campaigns", "topics": ["Layer masks, selections, retouching & compositing", "Designing engaging Instagram, Facebook & YouTube visuals", "Consistent visual templates for businesses"]},
            {"module": "Week 7-8: Print Design & Portfolio Showcase", "topics": ["Flyers, brochures, banners & bleed/margin setup", "Exporting web and print-ready files properly", "Final brand kit & design portfolio review"]},
        ],
        "outcomes": [
            "Apply layout, color, and typography principles like a trained designer",
            "Create clean vector logos, icons, and brand identity kits",
            "Edit, retouch, and composite photos cleanly using layers and masks",
            "Design high-converting social media posts, flyers, and brochures",
            "Prepare accurate print-ready and digital-ready export files",
        ],
    },
    "Computer Fundamentals": {
        "level": "Beginner",
        "schedule_info": "3 Live Classes / Week + Guided Labs",
        "overview": "Understand how computers actually work under the hood. Ideal for school/college students and beginners, this course covers hardware architecture, operating systems, binary logic, networking basics, and cybersecurity awareness.",
        "syllabus": [
            {"module": "Week 1: Computer Architecture & Hardware", "topics": ["CPU, RAM, ROM, storage (SSD/HDD) & motherboards", "Input, output & peripheral devices", "Understanding system specs when buying or upgrading a PC"]},
            {"module": "Week 2: Software, Operating Systems & Data", "topics": ["System software vs application software", "How operating systems manage memory, files & tasks", "Binary, bits, bytes & how data is stored"]},
            {"module": "Week 3: Computer Networks & The Internet", "topics": ["LAN, WAN, Wi-Fi, routers & IP addresses", "How web browsers, DNS & servers communicate", "Cloud computing basics"]},
            {"module": "Week 4: Digital Security & Maintenance", "topics": ["Viruses, malware, phishing & antivirus tools", "System cleanup, updates & troubleshooting common issues", "Final fundamentals review & assessment"]},
        ],
        "outcomes": [
            "Identify internal PC hardware components and explain their roles",
            "Compare operating systems, software types, and storage units",
            "Understand how networks, IP addresses, and the internet operate",
            "Troubleshoot common slowdowns and maintain a healthy computer",
            "Recognize security threats and protect systems from malware",
        ],
    },
    "Internet and Digital Skills": {
        "level": "Beginner",
        "schedule_info": "3 Live Classes / Week + Practical Exercises",
        "overview": "Navigate the modern online world safely, productively, and intelligently. Learn effective web research, Google Workspace tools, online banking/e-learning safety, digital etiquette, and essential remote-work workflows.",
        "syllabus": [
            {"module": "Week 1: Smart Web Browsing & Research", "topics": ["Search operators & finding trustworthy information", "Bookmarks, extensions, tabs & browser privacy", "Downloading and verifying safe files"]},
            {"module": "Week 2: Cloud Tools & Online Collaboration", "topics": ["Google Docs, Sheets, Forms & Drive permissions", "Calendars, reminders & scheduling online meetings", "Sharing large files securely"]},
            {"module": "Week 3: Online Safety, Privacy & Digital Citizenship", "topics": ["Strong passwords, 2-factor authentication & password managers", "Spotting phishing emails, fake links & online scams", "Managing digital footprints & privacy settings"]},
            {"module": "Week 4: Digital Services & Online Learning Readiness", "topics": ["Navigating portals, online forms & digital payments safely", "Remote communication etiquette for study and work", "Practical digital skills assessment"]},
        ],
        "outcomes": [
            "Search the web efficiently and evaluate credible online sources",
            "Collaborate smoothly using Google Drive, Docs, Forms, and Calendars",
            "Secure online accounts with 2FA and recognize phishing scams",
            "Fill out online portals, upload documents, and manage digital files",
            "Communicate professionally across email and virtual meetings",
        ],
    },
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('student','teacher','admin')),
    approved INTEGER NOT NULL DEFAULT 0,
    phone TEXT NOT NULL DEFAULT '',
    city TEXT NOT NULL DEFAULT '',
    bio TEXT NOT NULL DEFAULT '',
    qualification TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    duration TEXT NOT NULL,
    fee INTEGER NOT NULL DEFAULT 0 CHECK (fee >= 0),
    category TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'Beginner to Intermediate',
    overview TEXT NOT NULL DEFAULT '',
    syllabus_json TEXT NOT NULL DEFAULT '[]',
    outcomes_json TEXT NOT NULL DEFAULT '[]',
    schedule_info TEXT NOT NULL DEFAULT 'Live + Recorded Classes'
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
    description TEXT NOT NULL DEFAULT '',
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
    due_date TEXT NOT NULL DEFAULT '',
    video_url TEXT NOT NULL DEFAULT '',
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
CREATE TABLE IF NOT EXISTS certificates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    certificate_code TEXT NOT NULL UNIQUE,
    issued_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(student_id, course_id)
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


def ensure_column(db, table, column, definition):
    existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db():
    db = get_db()
    db.executescript(SCHEMA)

    # Non-destructive column migrations for pre-existing databases
    ensure_column(db, "users", "phone", "TEXT NOT NULL DEFAULT ''")
    ensure_column(db, "users", "city", "TEXT NOT NULL DEFAULT ''")
    ensure_column(db, "users", "bio", "TEXT NOT NULL DEFAULT ''")
    ensure_column(db, "users", "qualification", "TEXT NOT NULL DEFAULT ''")

    ensure_column(db, "courses", "level", "TEXT NOT NULL DEFAULT 'Beginner to Intermediate'")
    ensure_column(db, "courses", "overview", "TEXT NOT NULL DEFAULT ''")
    ensure_column(db, "courses", "syllabus_json", "TEXT NOT NULL DEFAULT '[]'")
    ensure_column(db, "courses", "outcomes_json", "TEXT NOT NULL DEFAULT '[]'")
    ensure_column(db, "courses", "schedule_info", "TEXT NOT NULL DEFAULT 'Live + Recorded Classes'")

    ensure_column(db, "live_classes", "description", "TEXT NOT NULL DEFAULT ''")

    ensure_column(db, "materials", "due_date", "TEXT NOT NULL DEFAULT ''")
    ensure_column(db, "materials", "video_url", "TEXT NOT NULL DEFAULT ''")

    db.executemany(
        "INSERT OR IGNORE INTO courses(title, description, duration, fee, category) VALUES (?, ?, ?, ?, ?)",
        COURSES,
    )

    for title, details in COURSE_DETAILS.items():
        row = db.execute(
            "SELECT id, overview, syllabus_json, outcomes_json FROM courses WHERE title=?",
            (title,),
        ).fetchone()
        if row:
            overview = row["overview"] or details["overview"]
            syllabus_json = row["syllabus_json"] if row["syllabus_json"] not in ("", "[]") else json.dumps(details["syllabus"])
            outcomes_json = row["outcomes_json"] if row["outcomes_json"] not in ("", "[]") else json.dumps(details["outcomes"])
            db.execute(
                """UPDATE courses
                   SET level = CASE WHEN level = '' OR level = 'Beginner to Intermediate' THEN ? ELSE level END,
                       overview = ?,
                       syllabus_json = ?,
                       outcomes_json = ?,
                       schedule_info = CASE WHEN schedule_info = '' OR schedule_info = 'Live + Recorded Classes' THEN ? ELSE schedule_info END
                   WHERE id = ?""",
                (details["level"], overview, syllabus_json, outcomes_json, details["schedule_info"], row["id"]),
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
        "asset_v": ASSET_VERSION,
        "whatsapp_number": WHATSAPP_NUMBER,
        "whatsapp_url": WHATSAPP_URL,
        "csrf_field": lambda: Markup(f'<input type="hidden" name="csrf_token" value="{token}">'),
    }


@app.template_filter("from_json")
def from_json_filter(value):
    if not value:
        return []
    try:
        parsed = json.loads(value)
        return parsed if isinstance(parsed, list) else []
    except (TypeError, ValueError):
        return []


@app.template_filter("format_dt")
def format_dt_filter(value):
    if not value:
        return ""
    text = str(value).strip()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(text[:19], fmt)
            return dt.strftime("%d %b %Y") if fmt == "%Y-%m-%d" else dt.strftime("%d %b %Y, %I:%M %p")
        except ValueError:
            continue
    return text


def is_safe_next(target):
    return bool(target and target.startswith("/") and not target.startswith("//"))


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


def issue_certificate_record(db, student_id, course_id):
    existing = db.execute(
        "SELECT * FROM certificates WHERE student_id=? AND course_id=?",
        (student_id, course_id),
    ).fetchone()
    if existing:
        return existing, False
    code = f"RSST-{datetime.now(timezone.utc).year}-{secrets.token_hex(3).upper()}"
    db.execute(
        "INSERT INTO certificates(student_id, course_id, certificate_code) VALUES (?, ?, ?)",
        (student_id, course_id, code),
    )
    created = db.execute(
        "SELECT * FROM certificates WHERE student_id=? AND course_id=?",
        (student_id, course_id),
    ).fetchone()
    course = db.execute("SELECT title FROM courses WHERE id=?", (course_id,)).fetchone()
    if course:
        notify(student_id, f"Certificate earned for {course['title']} ({code})!")
    return created, True


def maybe_auto_issue_certificate(db, student_id, course_id):
    if not has_course_access(student_id, course_id):
        return None
    total = db.execute("SELECT COUNT(*) FROM materials WHERE course_id=?", (course_id,)).fetchone()[0]
    if total == 0:
        return None
    completed = db.execute(
        """SELECT COUNT(*) FROM progress p
           JOIN materials m ON m.id = p.material_id
           WHERE p.student_id=? AND m.course_id=?""",
        (student_id, course_id),
    ).fetchone()[0]
    if completed >= total:
        cert, _created = issue_certificate_record(db, student_id, course_id)
        return cert
    return None


@app.get("/")
def home():
    db = get_db()
    courses = db.execute("SELECT * FROM courses ORDER BY id").fetchall()
    teacher_rows = db.execute(
        """SELECT tc.course_id, u.id AS teacher_id, u.name, u.qualification, u.bio
           FROM teacher_courses tc
           JOIN users u ON u.id = tc.teacher_id
           WHERE u.approved = 1
           ORDER BY u.name"""
    ).fetchall()
    course_teachers = {}
    for row in teacher_rows:
        course_teachers.setdefault(row["course_id"], []).append(row)

    teachers = db.execute(
        """SELECT u.id, u.name, u.qualification, u.bio,
                  GROUP_CONCAT(c.title, ' · ') AS assigned_courses
           FROM users u
           LEFT JOIN teacher_courses tc ON tc.teacher_id = u.id
           LEFT JOIN courses c ON c.id = tc.course_id
           WHERE u.role = 'teacher' AND u.approved = 1
           GROUP BY u.id
           ORDER BY u.id"""
    ).fetchall()
    student_enrollments = {}
    user = current_user()
    if user and user["role"] == "student":
        rows = db.execute(
            "SELECT course_id, status FROM enrollments WHERE student_id=?",
            (user["id"],),
        ).fetchall()
        student_enrollments = {r["course_id"]: r["status"] for r in rows}
    return render_template(
        "home.html",
        courses=courses,
        course_teachers=course_teachers,
        teachers=teachers,
        student_enrollments=student_enrollments,
    )


@app.get("/courses/<int:course_id>")
def course_detail(course_id):
    db = get_db()
    course = db.execute("SELECT * FROM courses WHERE id=?", (course_id,)).fetchone()
    if not course:
        abort(404)
    teachers = db.execute(
        """SELECT u.id, u.name, u.qualification, u.bio
           FROM teacher_courses tc
           JOIN users u ON u.id = tc.teacher_id
           WHERE tc.course_id=? AND u.approved=1
           ORDER BY u.name""",
        (course_id,),
    ).fetchall()
    stats = db.execute(
        """SELECT
               SUM(CASE WHEN kind='lecture' THEN 1 ELSE 0 END) AS lectures,
               SUM(CASE WHEN kind='notes' THEN 1 ELSE 0 END) AS notes,
               SUM(CASE WHEN kind='assignment' THEN 1 ELSE 0 END) AS assignments
           FROM materials WHERE course_id=?""",
        (course_id,),
    ).fetchone()
    live_count = db.execute("SELECT COUNT(*) FROM live_classes WHERE course_id=?", (course_id,)).fetchone()[0]
    enrollment = None
    user = current_user()
    if user and user["role"] == "student":
        enrollment = db.execute(
            "SELECT * FROM enrollments WHERE student_id=? AND course_id=?",
            (user["id"], course_id),
        ).fetchone()
    related_courses = db.execute(
        "SELECT * FROM courses WHERE id != ? ORDER BY (category = ?) DESC, id LIMIT 3",
        (course_id, course["category"]),
    ).fetchall()
    return render_template(
        "course_detail.html",
        course=course,
        teachers=teachers,
        stats=stats,
        live_count=live_count,
        enrollment=enrollment,
        related_courses=related_courses,
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 10:
            flash("Enter your name and email, and choose a password with at least 10 characters.", "error")
            return render_template("auth.html", mode="register")
        try:
            get_db().execute(
                "INSERT INTO users(name,email,password_hash,role,approved,phone) VALUES(?,?,?,'student',0,?)",
                (name, email, generate_password_hash(password), phone),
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
    next_url = request.args.get("next", "") or request.form.get("next", "")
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
            if is_safe_next(next_url):
                return redirect(next_url)
            return redirect(url_for("dashboard"))
    return render_template("auth.html", mode="login", next_url=next_url if is_safe_next(next_url) else "")


@app.post("/logout")
@login_required
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.get("/dashboard")
@login_required
def dashboard():
    db, user = get_db(), current_user()
    courses = db.execute("SELECT * FROM courses ORDER BY id").fetchall()
    if user["role"] == "admin":
        students = db.execute("SELECT * FROM users WHERE role='student' ORDER BY created_at DESC").fetchall()
        teachers = db.execute("SELECT * FROM users WHERE role='teacher' ORDER BY name").fetchall()
        assignments_map = db.execute(
            """SELECT tc.teacher_id, tc.course_id, u.name AS teacher_name, c.title AS course_title
               FROM teacher_courses tc
               JOIN users u ON u.id = tc.teacher_id
               JOIN courses c ON c.id = tc.course_id
               ORDER BY c.title, u.name"""
        ).fetchall()
        teacher_courses_map = {}
        for row in assignments_map:
            teacher_courses_map.setdefault(row["teacher_id"], []).append(row["course_title"])
        payments = db.execute(
            """SELECT p.*, u.name student_name, u.email student_email, c.title course_title
               FROM payments p JOIN enrollments e ON e.id=p.enrollment_id
               JOIN users u ON u.id=e.student_id JOIN courses c ON c.id=e.course_id
               ORDER BY p.created_at DESC"""
        ).fetchall()
        all_enrollments = db.execute(
            """SELECT e.id, e.student_id, e.course_id, e.status, e.created_at,
                      u.name AS student_name, u.email AS student_email, u.approved AS user_approved,
                      c.title AS course_title, c.fee AS course_fee,
                      (SELECT p.status FROM payments p WHERE p.enrollment_id = e.id ORDER BY p.created_at DESC LIMIT 1) AS latest_payment_status,
                      cert.id AS certificate_id, cert.certificate_code
               FROM enrollments e
               JOIN users u ON u.id = e.student_id
               JOIN courses c ON c.id = e.course_id
               LEFT JOIN certificates cert ON cert.student_id = e.student_id AND cert.course_id = e.course_id
               ORDER BY (e.status = 'pending') DESC, e.created_at DESC"""
        ).fetchall()
        active_enrollments = [e for e in all_enrollments if e["status"] == "active"]
        stats = {
            "students": len(students),
            "pending_users": sum(1 for s in students + teachers if not s["approved"]),
            "pending_payments": sum(1 for p in payments if p["status"] == "pending"),
            "active_enrollments": len(active_enrollments),
            "pending_admissions": sum(1 for e in all_enrollments if e["status"] == "pending"),
        }
        return render_template(
            "dashboard.html",
            view="admin",
            courses=courses,
            students=students,
            teachers=teachers,
            assignments_map=assignments_map,
            teacher_courses_map=teacher_courses_map,
            payments=payments,
            all_enrollments=all_enrollments,
            active_enrollments=active_enrollments,
            stats=stats,
        )

    if user["role"] == "teacher":
        assigned = db.execute(
            """SELECT c.* FROM courses c JOIN teacher_courses tc ON tc.course_id=c.id
               WHERE tc.teacher_id=? ORDER BY c.title""",
            (user["id"],),
        ).fetchall()
        ids = [course["id"] for course in assigned]
        classes, learners, materials, submissions = [], [], [], []
        if ids:
            marks = ",".join("?" for _ in ids)
            classes = db.execute(
                f"SELECT lc.*, c.title course_title FROM live_classes lc JOIN courses c ON c.id=lc.course_id WHERE lc.course_id IN ({marks}) ORDER BY lc.starts_at",
                ids,
            ).fetchall()
            learners = db.execute(
                f"""SELECT e.course_id, u.id, u.name, u.email, u.phone, c.title course_title,
                           cert.id AS certificate_id, cert.certificate_code,
                           (SELECT COUNT(*) FROM materials m WHERE m.course_id = e.course_id) AS total_materials,
                           (SELECT COUNT(*) FROM progress p JOIN materials m ON m.id = p.material_id
                            WHERE p.student_id = u.id AND m.course_id = e.course_id) AS completed_materials
                    FROM enrollments e
                    JOIN users u ON u.id=e.student_id
                    JOIN courses c ON c.id=e.course_id
                    LEFT JOIN certificates cert ON cert.student_id = u.id AND cert.course_id = e.course_id
                    WHERE e.status='active' AND e.course_id IN ({marks})
                    ORDER BY c.title, u.name""",
                ids,
            ).fetchall()
            materials = db.execute(
                f"SELECT m.*,c.title course_title FROM materials m JOIN courses c ON c.id=m.course_id WHERE m.course_id IN ({marks}) ORDER BY m.created_at DESC",
                ids,
            ).fetchall()
            submissions = db.execute(
                f"""SELECT s.*,m.title assignment_title,u.name student_name,c.title course_title
                    FROM submissions s JOIN materials m ON m.id=s.material_id JOIN users u ON u.id=s.student_id
                    JOIN courses c ON c.id=m.course_id WHERE m.course_id IN ({marks}) ORDER BY s.submitted_at DESC""",
                ids,
            ).fetchall()
        stats = {
            "courses": len(assigned),
            "learners": len({l["id"] for l in learners}),
            "materials": len(materials),
            "classes": len(classes),
            "pending_reviews": sum(1 for s in submissions if s["status"] == "submitted"),
        }
        return render_template(
            "dashboard.html",
            view="teacher",
            courses=assigned,
            classes=classes,
            learners=learners,
            materials=materials,
            submissions=submissions,
            stats=stats,
        )

    # Student dashboard
    enrolled_rows = db.execute(
        """SELECT c.*, e.status enrollment_status, e.id enrollment_id, e.created_at enrolled_at,
                  (SELECT GROUP_CONCAT(u.name, ', ')
                   FROM teacher_courses tc JOIN users u ON u.id = tc.teacher_id
                   WHERE tc.course_id = c.id AND u.approved = 1) AS teacher_names,
                  (SELECT COUNT(*) FROM materials m WHERE m.course_id = c.id) AS total_materials,
                  (SELECT COUNT(*) FROM progress p JOIN materials m ON m.id = p.material_id
                   WHERE p.student_id = e.student_id AND m.course_id = c.id) AS completed_materials,
                  cert.id AS certificate_id, cert.certificate_code, cert.issued_at AS certificate_issued_at
           FROM enrollments e
           JOIN courses c ON c.id=e.course_id
           LEFT JOIN certificates cert ON cert.student_id = e.student_id AND cert.course_id = e.course_id
           WHERE e.student_id=?
           ORDER BY c.title""",
        (user["id"],),
    ).fetchall()

    enrolled = []
    for row in enrolled_rows:
        item = dict(row)
        total = item["total_materials"] or 0
        done = item["completed_materials"] or 0
        item["progress_pct"] = int(round((done / total) * 100)) if total > 0 else 0
        enrolled.append(item)

    active_ids = [c["id"] for c in enrolled if c["enrollment_status"] == "active"]
    classes, materials, payments, attendance, notifications = [], [], [], [], []
    if active_ids:
        marks = ",".join("?" for _ in active_ids)
        classes = db.execute(
            f"""SELECT lc.*, c.title course_title, u.name AS teacher_name
                FROM live_classes lc
                JOIN courses c ON c.id=lc.course_id
                LEFT JOIN users u ON u.id=lc.teacher_id
                WHERE lc.course_id IN ({marks}) ORDER BY lc.starts_at""",
            active_ids,
        ).fetchall()
        materials = db.execute(
            f"""SELECT m.*, c.title course_title, p.completed_at,
                       s.id AS submission_id, s.status submission_status, s.feedback, s.submitted_at
                FROM materials m
                JOIN courses c ON c.id=m.course_id
                LEFT JOIN progress p ON p.material_id=m.id AND p.student_id=?
                LEFT JOIN submissions s ON s.material_id=m.id AND s.student_id=?
                WHERE m.course_id IN ({marks}) ORDER BY m.created_at DESC""",
            [user["id"], user["id"], *active_ids],
        ).fetchall()
        attendance = db.execute(
            f"""SELECT a.present,a.marked_at,lc.title,lc.starts_at,c.title course_title
                FROM attendance a JOIN live_classes lc ON lc.id=a.class_id JOIN courses c ON c.id=lc.course_id
                WHERE a.student_id=? AND lc.course_id IN ({marks}) ORDER BY lc.starts_at DESC""",
            [user["id"], *active_ids],
        ).fetchall()
    payments = db.execute(
        """SELECT p.*, c.title course_title
           FROM payments p JOIN enrollments e ON e.id=p.enrollment_id
           JOIN courses c ON c.id=e.course_id WHERE e.student_id=? ORDER BY p.created_at DESC""",
        (user["id"],),
    ).fetchall()
    notifications = db.execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 12",
        (user["id"],),
    ).fetchall()
    certificates = db.execute(
        """SELECT cert.*, c.title AS course_title, c.duration, c.category
           FROM certificates cert
           JOIN courses c ON c.id = cert.course_id
           WHERE cert.student_id = ?
           ORDER BY cert.issued_at DESC""",
        (user["id"],),
    ).fetchall()

    total_m = sum(c["total_materials"] for c in enrolled if c["enrollment_status"] == "active")
    done_m = sum(c["completed_materials"] for c in enrolled if c["enrollment_status"] == "active")
    stats = {
        "active_courses": len(active_ids),
        "pending_courses": sum(1 for c in enrolled if c["enrollment_status"] != "active"),
        "completed_materials": done_m,
        "total_materials": total_m,
        "overall_progress": int(round((done_m / total_m) * 100)) if total_m > 0 else 0,
        "certificates": len(certificates),
    }
    enrolled_map = {c["id"]: c["enrollment_status"] for c in enrolled}
    return render_template(
        "dashboard.html",
        view="student",
        courses=courses,
        enrolled=enrolled,
        enrolled_map=enrolled_map,
        classes=classes,
        materials=materials,
        payments=payments,
        attendance=attendance,
        notifications=notifications,
        certificates=certificates,
        stats=stats,
    )


@app.get("/classroom/<int:course_id>")
@roles_required("student", "teacher", "admin")
def classroom(course_id):
    db, user = get_db(), current_user()
    course = db.execute("SELECT * FROM courses WHERE id=?", (course_id,)).fetchone()
    if not course:
        abort(404)
    if user["role"] == "student" and not has_course_access(user["id"], course_id):
        abort(403)
    if user["role"] == "teacher" and not can_manage_course(user, course_id):
        abort(403)

    teachers = db.execute(
        """SELECT u.name, u.qualification, u.bio
           FROM teacher_courses tc JOIN users u ON u.id=tc.teacher_id
           WHERE tc.course_id=? AND u.approved=1 ORDER BY u.name""",
        (course_id,),
    ).fetchall()
    classes = db.execute(
        """SELECT lc.*, u.name AS teacher_name FROM live_classes lc
           LEFT JOIN users u ON u.id=lc.teacher_id
           WHERE lc.course_id=? ORDER BY lc.starts_at""",
        (course_id,),
    ).fetchall()
    if user["role"] == "student":
        materials = db.execute(
            """SELECT m.*, p.completed_at, s.id AS submission_id, s.status submission_status,
                      s.feedback, s.submitted_at
               FROM materials m
               LEFT JOIN progress p ON p.material_id=m.id AND p.student_id=?
               LEFT JOIN submissions s ON s.material_id=m.id AND s.student_id=?
               WHERE m.course_id=? ORDER BY m.created_at DESC""",
            (user["id"], user["id"], course_id),
        ).fetchall()
        certificate = db.execute(
            "SELECT * FROM certificates WHERE student_id=? AND course_id=?",
            (user["id"], course_id),
        ).fetchone()
    else:
        materials = db.execute(
            "SELECT m.*, NULL AS completed_at, NULL AS submission_id, NULL AS submission_status, '' AS feedback, NULL AS submitted_at FROM materials m WHERE m.course_id=? ORDER BY m.created_at DESC",
            (course_id,),
        ).fetchall()
        certificate = None

    lectures = [m for m in materials if m["kind"] == "lecture"]
    notes = [m for m in materials if m["kind"] == "notes"]
    assignments = [m for m in materials if m["kind"] == "assignment"]
    total_m = len(materials)
    done_m = sum(1 for m in materials if m["completed_at"])
    progress_pct = int(round((done_m / total_m) * 100)) if total_m > 0 else 0

    return render_template(
        "classroom.html",
        course=course,
        teachers=teachers,
        classes=classes,
        lectures=lectures,
        notes=notes,
        assignments=assignments,
        total_materials=total_m,
        completed_materials=done_m,
        progress_pct=progress_pct,
        certificate=certificate,
    )


@app.post("/profile")
@login_required
def update_profile():
    db, user = get_db(), current_user()
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    city = request.form.get("city", "").strip()
    bio = request.form.get("bio", "").strip()
    qualification = request.form.get("qualification", "").strip()

    if not name:
        flash("Your full name cannot be empty.", "error")
        return redirect(url_for("dashboard") + "#profile")

    current_pw = request.form.get("current_password", "")
    new_pw = request.form.get("new_password", "")
    if new_pw:
        if not current_pw or not check_password_hash(user["password_hash"], current_pw):
            flash("Current password is incorrect.", "error")
            return redirect(url_for("dashboard") + "#profile")
        if len(new_pw) < 10:
            flash("New password must be at least 10 characters.", "error")
            return redirect(url_for("dashboard") + "#profile")
        db.execute(
            "UPDATE users SET name=?, phone=?, city=?, bio=?, qualification=?, password_hash=? WHERE id=?",
            (name, phone, city, bio, qualification if user["role"] in ("teacher", "admin") else user["qualification"], generate_password_hash(new_pw), user["id"]),
        )
    else:
        db.execute(
            "UPDATE users SET name=?, phone=?, city=?, bio=?, qualification=? WHERE id=?",
            (name, phone, city, bio, qualification if user["role"] in ("teacher", "admin") else user["qualification"], user["id"]),
        )
    db.commit()
    flash("Your profile has been updated.", "success")
    return redirect(url_for("dashboard") + "#profile")


@app.post("/enroll/<int:course_id>")
@roles_required("student")
def enroll(course_id):
    db = get_db()
    course = db.execute("SELECT * FROM courses WHERE id=?", (course_id,)).fetchone()
    if not course:
        abort(404)
    existing = db.execute(
        "SELECT id, status FROM enrollments WHERE student_id=? AND course_id=?",
        (current_user()["id"], course_id),
    ).fetchone()
    if existing:
        flash(f"You already have an enrollment for {course['title']}.", "success")
        return redirect(url_for("dashboard"))
    db.execute("INSERT OR IGNORE INTO enrollments(student_id,course_id) VALUES(?,?)", (current_user()["id"], course_id))
    db.commit()
    flash(f"Enrollment request for {course['title']} created. Submit payment details to request access.", "success")
    return redirect(url_for("dashboard"))


@app.post("/payments/<int:enrollment_id>")
@roles_required("student")
def submit_payment(enrollment_id):
    db = get_db()
    enrollment = db.execute(
        """SELECT e.*,c.fee,c.title FROM enrollments e JOIN courses c ON c.id=e.course_id
           WHERE e.id=? AND e.student_id=?""",
        (enrollment_id, current_user()["id"]),
    ).fetchone()
    if not enrollment:
        abort(404)
    if enrollment["status"] == "active":
        flash("This course enrollment is already verified and active.", "success")
        return redirect(url_for("dashboard"))
    reference = request.form.get("reference", "").strip()
    method = request.form.get("method", "")
    if method not in {"Easypaisa", "JazzCash", "Bank Transfer"} or not reference:
        flash("Select a payment method and provide the transaction reference.", "error")
        return redirect(url_for("dashboard"))
    receipt = save_upload(request.files.get("receipt"), ALLOWED_RECEIPTS)
    if not receipt:
        flash("Upload a JPG, PNG or PDF payment receipt.", "error")
        return redirect(url_for("dashboard"))
    db.execute(
        "INSERT INTO payments(enrollment_id,amount,method,reference,receipt) VALUES(?,?,?,?,?)",
        (enrollment_id, enrollment["fee"], method, reference, receipt),
    )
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


@app.post("/admin/users/<int:user_id>/toggle")
@roles_required("admin")
def toggle_user_approval(user_id):
    db = get_db()
    person = db.execute("SELECT id, name, role, approved FROM users WHERE id=? AND role IN ('student','teacher')", (user_id,)).fetchone()
    if not person:
        abort(404)
    new_state = 0 if person["approved"] else 1
    db.execute("UPDATE users SET approved=? WHERE id=?", (new_state, user_id))
    notify(user_id, "Your account has been approved. You can now sign in." if new_state else "Your account access has been paused by an administrator.")
    db.commit()
    flash(f"{person['name']} {'approved' if new_state else 'suspended'}.", "success")
    return redirect(url_for("dashboard"))


@app.post("/admin/enrollments/<int:enrollment_id>/<decision>")
@roles_required("admin")
def manage_enrollment(enrollment_id, decision):
    if decision not in {"activate", "deactivate"}:
        abort(404)
    db = get_db()
    enrollment = db.execute(
        """SELECT e.*, c.title AS course_title FROM enrollments e
           JOIN courses c ON c.id = e.course_id
           WHERE e.id = ?""",
        (enrollment_id,),
    ).fetchone()
    if not enrollment:
        abort(404)
    new_status = "active" if decision == "activate" else "pending"
    db.execute("UPDATE enrollments SET status=? WHERE id=?", (new_status, enrollment_id))
    notify(
        enrollment["student_id"],
        f"Your admission for {enrollment['course_title']} is now {'active' if new_status == 'active' else 'pending verification'}.",
    )
    db.commit()
    flash(
        f"Admission for {enrollment['course_title']} {'approved & activated' if new_status == 'active' else 'set to pending'}.",
        "success",
    )
    return redirect(url_for("dashboard"))


@app.post("/admin/teachers")
@roles_required("admin")
def create_teacher():
    name, email, password = (request.form.get(k, "").strip() for k in ("name", "email", "password"))
    qualification = request.form.get("qualification", "").strip()
    bio = request.form.get("bio", "").strip()
    if not name or not email or len(password) < 10:
        flash("Teacher name, email and a password of at least 10 characters are required.", "error")
        return redirect(url_for("dashboard"))
    try:
        db = get_db()
        db.execute(
            "INSERT INTO users(name,email,password_hash,role,approved,qualification,bio) VALUES(?,?,?,'teacher',1,?,?)",
            (name, email.lower(), generate_password_hash(password), qualification, bio),
        )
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
    course = db.execute("SELECT duration, level FROM courses WHERE id=?", (course_id,)).fetchone()
    if not course:
        abort(404)
    duration = request.form.get("duration", "").strip() or course["duration"]
    level = request.form.get("level", "").strip() or course["level"]
    db.execute("UPDATE courses SET fee=?, duration=?, level=? WHERE id=?", (fee, duration, level, course_id))
    db.commit()
    flash("Course details updated.", "success")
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


@app.post("/admin/unassign")
@roles_required("admin")
def unassign_teacher():
    try:
        teacher_id, course_id = int(request.form["teacher_id"]), int(request.form["course_id"])
    except (KeyError, ValueError):
        abort(400)
    db = get_db()
    db.execute("DELETE FROM teacher_courses WHERE teacher_id=? AND course_id=?", (teacher_id, course_id))
    db.commit()
    flash("Teacher unassigned from course.", "success")
    return redirect(url_for("dashboard"))


@app.post("/admin/payments/<int:payment_id>/<decision>")
@roles_required("admin")
def review_payment(payment_id, decision):
    if decision not in {"verify", "reject"}:
        abort(404)
    db = get_db()
    payment = db.execute(
        """SELECT p.*,e.student_id,e.course_id,c.title FROM payments p
           JOIN enrollments e ON e.id=p.enrollment_id JOIN courses c ON c.id=e.course_id
           WHERE p.id=? AND p.status='pending'""",
        (payment_id,),
    ).fetchone()
    if not payment:
        abort(404)
    status = "verified" if decision == "verify" else "rejected"
    db.execute(
        "UPDATE payments SET status=?,reviewed_at=? WHERE id=?",
        (status, datetime.now(timezone.utc).isoformat(timespec="minutes"), payment_id),
    )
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
    description = request.form.get("description", "").strip()
    if not title or not starts_at or not meeting_url.startswith(("https://meet.google.com/", "https://zoom.us/")):
        flash("Enter a title, start time, and a valid Google Meet or Zoom URL.", "error")
        return redirect(url_for("dashboard"))
    if not can_manage_course(user, course_id):
        abort(403)
    db.execute(
        "INSERT INTO live_classes(course_id,teacher_id,title,starts_at,meeting_url,description) VALUES(?,?,?,?,?,?)",
        (course_id, user["id"], title, starts_at, meeting_url, description),
    )
    db.commit()
    flash("Live class scheduled.", "success")
    return redirect(url_for("dashboard"))


@app.post("/classes/<int:class_id>/delete")
@roles_required("teacher", "admin")
def delete_class(class_id):
    db, user = get_db(), current_user()
    live_class = db.execute("SELECT * FROM live_classes WHERE id=?", (class_id,)).fetchone()
    if not live_class:
        abort(404)
    if not can_manage_course(user, live_class["course_id"]):
        abort(403)
    db.execute("DELETE FROM live_classes WHERE id=?", (class_id,))
    db.commit()
    flash("Live class removed.", "success")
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
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    due_date = request.form.get("due_date", "").strip()
    video_url = request.form.get("video_url", "").strip()

    if not title:
        flash("A title is required.", "error")
        return redirect(url_for("dashboard"))

    file = request.files.get("file")
    has_file = bool(file and file.filename)
    filename = ""
    if has_file:
        filename = save_upload(file, ALLOWED_MATERIALS)
        if not filename:
            flash("Choose a supported file (PDF, office document, image, ZIP or MP4/WebM video).", "error")
            return redirect(url_for("dashboard"))
    elif kind == "lecture":
        if not video_url.startswith(("https://", "http://")):
            flash("Upload an MP4/WebM lecture video or provide a valid video URL.", "error")
            return redirect(url_for("dashboard"))
    elif kind == "notes":
        flash("Please choose a PDF or study document file to upload.", "error")
        return redirect(url_for("dashboard"))
    elif kind == "assignment" and not description:
        flash("Provide assignment instructions or attach an assignment file.", "error")
        return redirect(url_for("dashboard"))

    db.execute(
        "INSERT INTO materials(course_id,teacher_id,title,description,kind,filename,due_date,video_url) VALUES(?,?,?,?,?,?,?,?)",
        (course_id, user["id"], title, description, kind, filename, due_date, video_url),
    )
    db.commit()
    flash("Learning material saved.", "success")
    return redirect(url_for("dashboard"))


@app.post("/materials/<int:material_id>/edit")
@roles_required("teacher", "admin")
def edit_material(material_id):
    db, user = get_db(), current_user()
    material = db.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
    if not material:
        abort(404)
    if not can_manage_course(user, material["course_id"]):
        abort(403)
    title = request.form.get("title", "").strip()
    if not title:
        flash("Material title cannot be empty.", "error")
        return redirect(url_for("dashboard"))
    description = request.form.get("description", "").strip()
    due_date = request.form.get("due_date", "").strip()
    video_url = request.form.get("video_url", "").strip()
    if video_url and not video_url.startswith(("https://", "http://")):
        flash("Video URL must start with https:// or http://.", "error")
        return redirect(url_for("dashboard"))
    db.execute(
        "UPDATE materials SET title=?, description=?, due_date=?, video_url=? WHERE id=?",
        (title, description, due_date, video_url, material_id),
    )
    db.commit()
    flash("Course content updated.", "success")
    return redirect(url_for("dashboard"))


@app.post("/materials/<int:material_id>/delete")
@roles_required("teacher", "admin")
def delete_material(material_id):
    db, user = get_db(), current_user()
    material = db.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
    if not material:
        abort(404)
    if not can_manage_course(user, material["course_id"]):
        abort(403)
    if material["filename"]:
        (UPLOAD_DIR / material["filename"]).unlink(missing_ok=True)
    db.execute("DELETE FROM materials WHERE id=?", (material_id,))
    db.commit()
    flash("Course material deleted.", "success")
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
    if not material["filename"]:
        if material["video_url"] and material["video_url"].startswith(("https://", "http://")):
            return redirect(material["video_url"])
        abort(404)
    return send_from_directory(UPLOAD_DIR, material["filename"], as_attachment=material["kind"] != "lecture")


@app.post("/materials/<int:material_id>/complete")
@roles_required("student")
def complete_material(material_id):
    db = get_db()
    material = db.execute("SELECT * FROM materials WHERE id=?", (material_id,)).fetchone()
    if not material:
        abort(404)
    student_id = current_user()["id"]
    if not has_course_access(student_id, material["course_id"]):
        abort(403)
    db.execute(
        "INSERT OR IGNORE INTO progress(student_id,material_id) VALUES(?,?)",
        (student_id, material_id),
    )
    maybe_auto_issue_certificate(db, student_id, material["course_id"])
    db.commit()
    flash("Lesson marked complete.", "success")
    next_url = request.form.get("next", "")
    if is_safe_next(next_url):
        return redirect(next_url)
    return redirect(url_for("dashboard"))


@app.post("/assignments/<int:material_id>/submit")
@roles_required("student")
def submit_assignment(material_id):
    db = get_db()
    assignment = db.execute(
        "SELECT * FROM materials WHERE id=? AND kind='assignment'",
        (material_id,),
    ).fetchone()
    if not assignment:
        abort(404)
    student_id = current_user()["id"]
    if not has_course_access(student_id, assignment["course_id"]):
        abort(403)
    filename = save_upload(request.files.get("file"), ALLOWED_MATERIALS - {"mp4", "webm"})
    if not filename:
        flash("Choose a supported assignment file (PDF, office document, image, ZIP or text file).", "error")
        next_url = request.form.get("next", "")
        return redirect(next_url if is_safe_next(next_url) else url_for("dashboard"))
    db.execute(
        """INSERT INTO submissions(material_id,student_id,filename) VALUES(?,?,?)
           ON CONFLICT(material_id,student_id) DO UPDATE SET filename=excluded.filename,status='submitted',
           feedback='',submitted_at=CURRENT_TIMESTAMP,reviewed_at=NULL""",
        (material_id, student_id, filename),
    )
    db.execute(
        "INSERT OR IGNORE INTO progress(student_id,material_id) VALUES(?,?)",
        (student_id, material_id),
    )
    maybe_auto_issue_certificate(db, student_id, assignment["course_id"])
    db.commit()
    flash("Assignment submitted to your teacher.", "success")
    next_url = request.form.get("next", "")
    if is_safe_next(next_url):
        return redirect(next_url)
    return redirect(url_for("dashboard"))


@app.get("/submissions/<int:submission_id>/download")
@roles_required("student", "teacher", "admin")
def download_submission(submission_id):
    db, user = get_db(), current_user()
    submission = db.execute(
        """SELECT s.*,m.course_id FROM submissions s JOIN materials m ON m.id=s.material_id
           WHERE s.id=?""",
        (submission_id,),
    ).fetchone()
    if not submission:
        abort(404)
    if user["role"] == "student" and (submission["student_id"] != user["id"] or not has_course_access(user["id"], submission["course_id"])):
        abort(403)
    if user["role"] == "teacher" and not can_manage_course(user, submission["course_id"]):
        abort(403)
    return send_from_directory(UPLOAD_DIR, submission["filename"], as_attachment=True)


@app.post("/submissions/<int:submission_id>/review")
@roles_required("teacher", "admin")
def review_submission(submission_id):
    db, user = get_db(), current_user()
    submission = db.execute(
        """SELECT s.*,m.course_id FROM submissions s
           JOIN materials m ON m.id=s.material_id WHERE s.id=?""",
        (submission_id,),
    ).fetchone()
    if not submission:
        abort(404)
    if not can_manage_course(user, submission["course_id"]):
        abort(403)
    feedback = request.form.get("feedback", "").strip()
    db.execute(
        "UPDATE submissions SET status='reviewed',feedback=?,reviewed_at=CURRENT_TIMESTAMP WHERE id=?",
        (feedback, submission_id),
    )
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
    db.execute(
        """INSERT INTO attendance(class_id,student_id,present) VALUES(?,?,?)
           ON CONFLICT(class_id,student_id) DO UPDATE SET present=excluded.present,marked_at=CURRENT_TIMESTAMP""",
        (class_id, student_id, int(present)),
    )
    db.commit()
    flash("Attendance saved.", "success")
    return redirect(url_for("dashboard"))


@app.post("/courses/<int:course_id>/certificate")
@roles_required("teacher", "admin")
def issue_certificate(course_id):
    db, user = get_db(), current_user()
    if not can_manage_course(user, course_id):
        abort(403)
    student_id = request.form.get("student_id", type=int)
    if not student_id or not has_course_access(student_id, course_id):
        flash("Certificates can only be issued to active enrolled students.", "error")
        return redirect(url_for("dashboard"))
    _cert, created = issue_certificate_record(db, student_id, course_id)
    db.commit()
    flash("Certificate issued to student." if created else "Student already holds a certificate for this course.", "success")
    return redirect(url_for("dashboard"))


@app.post("/certificates/claim/<int:course_id>")
@roles_required("student")
def claim_certificate(course_id):
    db, user = get_db(), current_user()
    if not has_course_access(user["id"], course_id):
        abort(403)
    cert = maybe_auto_issue_certificate(db, user["id"], course_id)
    if not cert:
        flash("Complete all course materials to unlock your certificate.", "error")
        return redirect(url_for("dashboard"))
    db.commit()
    flash("Congratulations! Your certificate is ready.", "success")
    return redirect(url_for("view_certificate", cert_id=cert["id"]))


@app.get("/certificates/<int:cert_id>")
@roles_required("student", "teacher", "admin")
def view_certificate(cert_id):
    db, user = get_db(), current_user()
    cert = db.execute(
        """SELECT cert.*, u.name AS student_name, c.title AS course_title,
                  c.duration, c.category
           FROM certificates cert
           JOIN users u ON u.id = cert.student_id
           JOIN courses c ON c.id = cert.course_id
           WHERE cert.id = ?""",
        (cert_id,),
    ).fetchone()
    if not cert:
        abort(404)
    if user["role"] == "student" and cert["student_id"] != user["id"]:
        abort(403)
    if user["role"] == "teacher" and not can_manage_course(user, cert["course_id"]):
        abort(403)
    teachers = db.execute(
        """SELECT u.name FROM teacher_courses tc
           JOIN users u ON u.id = tc.teacher_id
           WHERE tc.course_id=? AND u.approved=1 ORDER BY u.name""",
        (cert["course_id"],),
    ).fetchall()
    return render_template("certificate.html", cert=cert, teachers=teachers)


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", code=403, message="You don't have permission to access this resource."), 403


@app.errorhandler(404)
def not_found(_error):
    return render_template("error.html", code=404, message="We couldn't find that page."), 404


@app.errorhandler(413)
def payload_too_large(_error):
    return render_template("error.html", code=413, message="Uploaded file is too large (maximum allowed size is 80 MB)."), 413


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
        db.execute(
            "INSERT INTO users(name,email,password_hash,role,approved) VALUES(?,?,?,'admin',1)",
            (name.strip(), email.strip().lower(), generate_password_hash(password)),
        )
        db.commit()
    except sqlite3.IntegrityError as exc:
        raise click.ClickException("That email address is already registered.") from exc
    click.echo("Administrator account created.")


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
