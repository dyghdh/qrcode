import os
import tempfile
import unittest
from urllib.parse import parse_qs, urlparse

from app import create_app


class AttendanceAppTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_attendance.db")
        self.app = create_app(
            {
                "TESTING": True,
                "DB_PATH": self.db_path,
                "SECRET_KEY": "test-secret",
                "BASE_URL": "https://example.org",
            }
        )
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_generate_qr_uses_configured_base_url_and_signature(self):
        resp = self.client.post(
            "/generate_qr", json={"event_id": "meetup-1", "ttl_minutes": 10}
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.mimetype, "image/png")
        checkin_url = resp.headers["X-Checkin-Url"]
        parsed = urlparse(checkin_url)
        self.assertEqual(parsed.netloc, "example.org")
        qs = parse_qs(parsed.query)
        self.assertEqual(qs["event_id"], ["meetup-1"])
        self.assertIn("exp", qs)
        self.assertIn("sig", qs)

    def test_generate_qr_rejects_empty_event_id(self):
        resp = self.client.post("/generate_qr", json={"event_id": "   "})
        self.assertEqual(resp.status_code, 400)

    def test_checkin_prevents_duplicates_and_lists_records(self):
        res1 = self.client.post(
            "/checkin", json={"event_id": "ev-1", "attendee": "김철수"}
        )
        self.assertEqual(res1.status_code, 201)
        record_id = res1.get_json()["record"]["id"]

        res2 = self.client.post(
            "/checkin", json={"event_id": "ev-1", "attendee": "김철수"}
        )
        self.assertEqual(res2.status_code, 409)

        list_res = self.client.get("/attendance?event_id=ev-1")
        data = list_res.get_json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["records"][0]["attendee"], "김철수")

        events_res = self.client.get("/events")
        self.assertEqual(events_res.get_json()[0]["count"], 1)

        csv_res = self.client.get("/attendance/export?event_id=ev-1")
        self.assertEqual(csv_res.status_code, 200)
        text = csv_res.data.decode("utf-8-sig")
        self.assertIn("event_id,attendee,checked_in_at", text)
        self.assertIn("김철수", text)

        del_res = self.client.delete(f"/attendance/{record_id}")
        self.assertEqual(del_res.status_code, 200)
        self.assertEqual(self.client.get("/attendance?event_id=ev-1").get_json()["count"], 0)

    def test_checkin_rejects_tampered_signature(self):
        resp = self.client.get(
            "/checkin?event_id=ev-1&exp=9999999999&sig=bad&attendee=alice&format=json"
        )
        self.assertEqual(resp.status_code, 403)

    def test_checkin_html_form_page(self):
        resp = self.client.get("/checkin?event_id=ev-1")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("출석 체크 완료", resp.data.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
