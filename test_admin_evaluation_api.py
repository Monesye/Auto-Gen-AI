import os
import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient


PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ["ADMIN_PASSWORD"] = "test-admin-key"

import main


class AdminEvaluationApiTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)

    def test_evaluation_status_requires_admin_key(self):
        unauthorized = self.client.get("/api/admin/evaluations/status")
        authorized = self.client.get(
            "/api/admin/evaluations/status",
            headers={"X-Admin-Key": "test-admin-key"},
        )

        self.assertEqual(unauthorized.status_code, 401)
        self.assertEqual(authorized.status_code, 200)
        self.assertEqual(authorized.json()["status"], "success")


if __name__ == "__main__":
    unittest.main()
