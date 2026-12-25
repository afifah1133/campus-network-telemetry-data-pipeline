import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "dashboard"))

try:
    from app import app as dashboard_app
except ModuleNotFoundError as error:
    if error.name not in {"flask", "pymongo", "psycopg2", "mysql"}:
        raise
    dashboard_app = None


@unittest.skipIf(dashboard_app is None, "Install dashboard requirements to run API tests")
class DashboardApiTests(unittest.TestCase):
    def test_stream_alert_endpoint_requires_warehouse_fields(self):
        response = dashboard_app.test_client().post(
            "/api/stream/alerts",
            json={"building_id": "B-01", "message": "test"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("alert_code", response.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
