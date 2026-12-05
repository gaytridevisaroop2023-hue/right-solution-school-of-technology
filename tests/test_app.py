import io
import re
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
                "INSERT INTO users(name,email,password_hash,role,approved) VALUES(?,?,?,?,1)",
                ("Teacher User", "teacher@example.test", generate_password_hash("test-password-123"), "teacher"),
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

    def sign_in(self, client, email):
        token = self.csrf(client)
        return client.post("/login", data={
            "csrf_token": token,
            "email": email,
            "password": "test-password-123",
        })

    def test_homepage_lists_seeded_courses(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Learn Computer Skills Online", response.data)
        self.assertIn(b"Python Programming", response.data)

    def test_post_requests_require_csrf_token(self):
        response = self.client.post("/login", data={"email": "student@example.test", "password": "wrong"})
        self.assertEqual(response.status_code, 400)

    def test_student_cannot_join_before_payment_verification(self):
        self.sign_in(self.client, "student@example.test")
        response = self.client.get(f"/classes/{self.class_id}/join")
        self.assertEqual(response.status_code, 403)
        response = self.client.get(f"/materials/{self.material_id}/download")
        self.assertEqual(response.status_code, 403)

    def test_role_dashboards_render(self):
        self.sign_in(self.client, "teacher@example.test")
        self.assertEqual(self.client.get("/dashboard").status_code, 200)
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
        receipt_response = self.client.get(f"/admin/payments/{payment_id}/receipt")
        self.assertEqual(receipt_response.status_code, 403)
        receipt_response.close()
        admin_receipt = admin.get(f"/admin/payments/{payment_id}/receipt")
        self.assertEqual(admin_receipt.status_code, 200)
        admin_receipt.close()


if __name__ == "__main__":
    unittest.main()
