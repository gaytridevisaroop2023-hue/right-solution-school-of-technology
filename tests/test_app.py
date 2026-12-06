import io
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

from werkzeug.security import generate_password_hash

import app as school


class SchoolAppTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        school.DATABASE = root / "test.sqlite3"
        school.UPLOAD_DIR = root / "uploads"
        school.app.config.update(TESTING=True, SECRET_KEY="test-secret")
        with school.app.app_context():
            school.init_db()
            school.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            (school.UPLOAD_DIR / "lesson.pdf").write_bytes(b"course lesson")
            db = school.get_db()
            db.execute(
                "INSERT INTO users(name,email,password_hash,role,approved) VALUES(?,?,?,?,1)",
                ("Admin User", "admin@example.test", generate_password_hash("test-password-123"), "admin"),
            )
            db.execute(
                "INSERT INTO users(name,email,password_hash,role,approved) VALUES(?,?,?,?,1)",
                ("Student User", "student@example.test", generate_password_hash("test-password-123"), "student"),
            )
            db.execute(
                "INSERT INTO users(name,email,password_hash,role,approved,qualification,bio) VALUES(?,?,?,?,1,?,?)",
                ("Teacher User", "teacher@example.test", generate_password_hash("test-password-123"), "teacher", "BS Computer Science", "10 years teaching experience"),
            )
            self.course_id = db.execute("SELECT id FROM courses ORDER BY id LIMIT 1").fetchone()["id"]
            self.student_id = db.execute("SELECT id FROM users WHERE role='student'").fetchone()["id"]
            self.teacher_id = db.execute("SELECT id FROM users WHERE role='teacher'").fetchone()["id"]
            self.admin_id = db.execute("SELECT id FROM users WHERE role='admin'").fetchone()["id"]
            db.execute("INSERT INTO teacher_courses(teacher_id,course_id) VALUES(?,?)", (self.teacher_id, self.course_id))
            db.execute("INSERT INTO enrollments(student_id,course_id) VALUES(?,?)", (self.student_id, self.course_id))
            self.class_id = db.execute(
                "INSERT INTO live_classes(course_id,teacher_id,title,starts_at,meeting_url) VALUES(?,?,?,?,?)",
                (self.course_id, self.teacher_id, "Intro class", "2030-01-01T10:00", "https://meet.google.com/example"),
            ).lastrowid
            self.material_id = db.execute(
                "INSERT INTO materials(course_id,teacher_id,title,kind,filename) VALUES(?,?,?,?,?)",
                (self.course_id, self.teacher_id, "Lesson notes", "notes", "lesson.pdf"),
            ).lastrowid
            db.commit()
        self.client = school.app.test_client()

    def tearDown(self):
        self.temp_dir.cleanup()

    def csrf(self, client, path="/login"):
        response = client.get(path)
        token = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(token)
        return token.group(1).decode()

    def sign_in(self, client, email, password="test-password-123"):
        token = self.csrf(client)
        return client.post("/login", data={
            "csrf_token": token,
            "email": email,
            "password": password,
        })

    def test_homepage_lists_seeded_courses(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Learn Computer Skills Online", response.data)
        self.assertIn(b"Python Programming", response.data)
        self.assertIn(b"Basic Computer Skills", response.data)
        self.assertIn(b"Web Development (HTML, CSS, JavaScript)", response.data)
        self.assertIn(b"PKR 10,000", response.data)
        self.assertIn(b"Student Login", response.data)
        self.assertIn(b"Explore Courses", response.data)
        self.assertIn(b"Why Choose Us", response.data)
        self.assertIn(b"Meet Our Dedicated Teachers", response.data)
        self.assertIn(b"What Our Students Say", response.data)
        self.assertIn(b"Got Questions? We Have Answers", response.data)
        self.assertIn(b"https://wa.me/", response.data)

    def test_post_requests_require_csrf_token(self):
        response = self.client.post("/login", data={"email": "student@example.test", "password": "wrong"})
        self.assertEqual(response.status_code, 400)

    def test_student_cannot_join_before_payment_verification(self):
        self.sign_in(self.client, "student@example.test")
        response = self.client.get(f"/classes/{self.class_id}/join")
        self.assertEqual(response.status_code, 403)
        response = self.client.get(f"/materials/{self.material_id}/download")
        self.assertEqual(response.status_code, 403)
        response = self.client.get(f"/classroom/{self.course_id}")
        self.assertEqual(response.status_code, 403)

    def test_role_dashboards_render(self):
        self.sign_in(self.client, "teacher@example.test")
        teacher_dash = self.client.get("/dashboard")
        self.assertEqual(teacher_dash.status_code, 200)
        self.assertIn(b"Upload Recorded Video Lecture", teacher_dash.data)
        self.assertIn(b"Upload PDF Study Materials", teacher_dash.data)
        self.assertIn(b"Create New Assignment", teacher_dash.data)

        admin = school.app.test_client()
        self.sign_in(admin, "admin@example.test")
        self.assertEqual(admin.get("/dashboard").status_code, 200)

    def test_verified_payment_activates_course_access(self):
        self.sign_in(self.client, "student@example.test")
        with school.app.app_context():
            enrollment_id = school.get_db().execute(
                "SELECT id FROM enrollments WHERE student_id=?", (self.student_id,)
            ).fetchone()["id"]
        token = self.csrf(self.client, "/dashboard")
        response = self.client.post(
            f"/payments/{enrollment_id}",
            data={
                "csrf_token": token,
                "method": "Easypaisa",
                "reference": "TX-123",
                "receipt": (io.BytesIO(b"receipt image"), "receipt.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)
        with school.app.app_context():
            payment_id = school.get_db().execute("SELECT id FROM payments").fetchone()["id"]

        admin = school.app.test_client()
        self.sign_in(admin, "admin@example.test")
        token = self.csrf(admin, "/dashboard")
        response = admin.post(
            f"/admin/payments/{payment_id}/verify",
            data={"csrf_token": token},
        )
        self.assertEqual(response.status_code, 302)
        response = self.client.get(f"/classes/{self.class_id}/join")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "https://meet.google.com/example")
        material_response = self.client.get(f"/materials/{self.material_id}/download")
        self.assertEqual(material_response.status_code, 200)
        material_response.close()
        classroom_response = self.client.get(f"/classroom/{self.course_id}")
        self.assertEqual(classroom_response.status_code, 200)
        self.assertIn(b"Lesson notes", classroom_response.data)

        receipt_response = self.client.get(f"/admin/payments/{payment_id}/receipt")
        self.assertEqual(receipt_response.status_code, 403)
        receipt_response.close()
        admin_receipt = admin.get(f"/admin/payments/{payment_id}/receipt")
        self.assertEqual(admin_receipt.status_code, 200)
        admin_receipt.close()

    def test_course_detail_page_renders_syllabus_and_outcomes(self):
        response = self.client.get(f"/courses/{self.course_id}")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Basic Computer Skills", response.data)
        self.assertIn(b"Complete Course Syllabus", response.data)
        self.assertIn(b"Learning Outcomes", response.data)
        self.assertIn(b"Teacher User", response.data)
        self.assertEqual(self.client.get("/courses/9999").status_code, 404)

    def test_student_completing_materials_earns_certificate_and_updates_profile(self):
        with school.app.app_context():
            db = school.get_db()
            db.execute("UPDATE enrollments SET status='active' WHERE student_id=? AND course_id=?", (self.student_id, self.course_id))
            db.execute(
                "INSERT INTO users(name,email,password_hash,role,approved) VALUES(?,?,?,?,1)",
                ("Other Student", "other@example.test", generate_password_hash("test-password-123"), "student"),
            )
            db.commit()

        self.sign_in(self.client, "student@example.test")
        token = self.csrf(self.client, "/dashboard")
        complete_resp = self.client.post(
            f"/materials/{self.material_id}/complete",
            data={"csrf_token": token},
        )
        self.assertEqual(complete_resp.status_code, 302)

        with school.app.app_context():
            cert = school.get_db().execute(
                "SELECT * FROM certificates WHERE student_id=? AND course_id=?",
                (self.student_id, self.course_id),
            ).fetchone()
            self.assertIsNotNone(cert)
            cert_id = cert["id"]

        cert_page = self.client.get(f"/certificates/{cert_id}")
        self.assertEqual(cert_page.status_code, 200)
        self.assertIn(b"CERTIFICATE OF COMPLETION", cert_page.data)
        self.assertIn(b"Student User", cert_page.data)

        other_client = school.app.test_client()
        self.sign_in(other_client, "other@example.test")
        self.assertEqual(other_client.get(f"/certificates/{cert_id}").status_code, 403)

        # Profile update
        prof_resp = self.client.post(
            "/profile",
            data={
                "csrf_token": token,
                "name": "Student Updated",
                "phone": "0300-1112233",
                "city": "Lahore",
                "bio": "Learning Python",
            },
        )
        self.assertEqual(prof_resp.status_code, 302)
        with school.app.app_context():
            updated = school.get_db().execute("SELECT name, phone, city, bio FROM users WHERE id=?", (self.student_id,)).fetchone()
            self.assertEqual(updated["name"], "Student Updated")
            self.assertEqual(updated["city"], "Lahore")

    def test_teacher_content_management_and_assignment_creation(self):
        self.sign_in(self.client, "teacher@example.test")
        token = self.csrf(self.client, "/dashboard")

        # Create assignment without attachment file
        resp = self.client.post(
            "/materials",
            data={
                "csrf_token": token,
                "course_id": str(self.course_id),
                "title": "Week 1 Homework",
                "kind": "assignment",
                "description": "Write a 1-page summary.",
                "due_date": "2030-05-01",
            },
        )
        self.assertEqual(resp.status_code, 302)

        # Upload video lecture via URL
        resp_lec = self.client.post(
            "/materials",
            data={
                "csrf_token": token,
                "course_id": str(self.course_id),
                "title": "Recorded Intro Lecture",
                "kind": "lecture",
                "description": "Walkthrough video",
                "video_url": "https://example.com/video",
            },
        )
        self.assertEqual(resp_lec.status_code, 302)

        with school.app.app_context():
            hw = school.get_db().execute("SELECT id FROM materials WHERE title='Week 1 Homework'").fetchone()
            self.assertIsNotNone(hw)
            hw_id = hw["id"]

        # Edit assignment
        edit_resp = self.client.post(
            f"/materials/{hw_id}/edit",
            data={
                "csrf_token": token,
                "title": "Week 1 Homework Revised",
                "description": "Updated instructions",
                "due_date": "2030-05-10",
            },
        )
        self.assertEqual(edit_resp.status_code, 302)

        with school.app.app_context():
            hw_updated = school.get_db().execute("SELECT title FROM materials WHERE id=?", (hw_id,)).fetchone()
            self.assertEqual(hw_updated["title"], "Week 1 Homework Revised")

        # Delete assignment & live class
        del_mat = self.client.post(f"/materials/{hw_id}/delete", data={"csrf_token": token})
        self.assertEqual(del_mat.status_code, 302)
        del_cls = self.client.post(f"/classes/{self.class_id}/delete", data={"csrf_token": token})
        self.assertEqual(del_cls.status_code, 302)

    def test_non_destructive_database_migration_preserves_existing_data(self):
        with tempfile.TemporaryDirectory() as mig_dir:
            legacy_db = Path(mig_dir) / "legacy.sqlite3"
            conn = sqlite3.connect(legacy_db)
            conn.executescript(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    approved INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE courses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL,
                    duration TEXT NOT NULL,
                    fee INTEGER NOT NULL DEFAULT 0,
                    category TEXT NOT NULL
                );
                INSERT INTO users(name, email, password_hash, role, approved)
                VALUES ('Legacy Student', 'legacy@example.test', 'hash', 'student', 1);
                INSERT INTO courses(title, description, duration, fee, category)
                VALUES ('Python Programming', 'Legacy desc', '10 weeks', 9999, 'Programming');
                """
            )
            conn.commit()
            conn.close()

            orig_db = school.DATABASE
            try:
                school.DATABASE = legacy_db
                with school.app.app_context():
                    school.init_db()
                    db = school.get_db()
                    user = db.execute("SELECT name, phone FROM users WHERE email='legacy@example.test'").fetchone()
                    self.assertEqual(user["name"], "Legacy Student")
                    self.assertEqual(user["phone"], "")
                    course = db.execute("SELECT fee, syllabus_json FROM courses WHERE title='Python Programming'").fetchone()
                    self.assertEqual(course["fee"], 9999)
                    self.assertNotEqual(course["syllabus_json"], "[]")
                    cert_table = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='certificates'").fetchone()
                    self.assertIsNotNone(cert_table)
            finally:
                school.DATABASE = orig_db

    def test_admin_admission_and_user_toggle_controls(self):
        with school.app.app_context():
            enrollment_id = school.get_db().execute(
                "SELECT id FROM enrollments WHERE student_id=? AND course_id=?",
                (self.student_id, self.course_id),
            ).fetchone()["id"]

        admin = school.app.test_client()
        self.sign_in(admin, "admin@example.test")
        token = self.csrf(admin, "/dashboard")

        # Approve admission directly
        act_resp = admin.post(f"/admin/enrollments/{enrollment_id}/activate", data={"csrf_token": token})
        self.assertEqual(act_resp.status_code, 302)

        self.sign_in(self.client, "student@example.test")
        self.assertEqual(self.client.get(f"/classroom/{self.course_id}").status_code, 200)

        # Deactivate admission -> student loses classroom access immediately
        deact_resp = admin.post(f"/admin/enrollments/{enrollment_id}/deactivate", data={"csrf_token": token})
        self.assertEqual(deact_resp.status_code, 302)
        self.assertEqual(self.client.get(f"/classroom/{self.course_id}").status_code, 403)

        # Suspend student account -> student cannot access dashboard
        toggle_resp = admin.post(f"/admin/users/{self.student_id}/toggle", data={"csrf_token": token})
        self.assertEqual(toggle_resp.status_code, 302)
        dash_resp = self.client.get("/dashboard")
        self.assertEqual(dash_resp.status_code, 302)

    def test_accessibility_and_asset_cache_busting(self):
        home_resp = self.client.get("/")
        self.assertEqual(home_resp.status_code, 200)
        self.assertIn(b'class="skip-link"', home_resp.data)
        self.assertIn(b'id="main-content"', home_resp.data)
        self.assertIn(b"style.css?v=", home_resp.data)
        self.assertIn(b"app.js?v=", home_resp.data)

    def test_whatsapp_links_use_official_number_and_prefilled_message(self):
        expected_url = b"https://wa.me/923313886544?text=Hello%20Right%20Solution%20School%2C%20I%20want%20to%20know%20more%20about%20your%20computer%20courses."
        for path in ("/", f"/courses/{self.course_id}"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200)
            self.assertIn(expected_url, resp.data)
            self.assertIn(b"+923313886544", resp.data)
            self.assertNotIn(b"923000000000", resp.data)


if __name__ == "__main__":
    unittest.main()
