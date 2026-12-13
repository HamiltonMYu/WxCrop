"""Date range and job cap of the compute endpoint, and the interactive API pages are off."""
import datetime as dt
import os
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import api

_LEDGER_DIR = tempfile.TemporaryDirectory()   # the middleware of api.py writes a cost ledger: keep it away from runtime/


def setUpModule():
    os.environ["PIPELINE_COST_LEDGER_PATH"] = os.path.join(_LEDGER_DIR.name, "cost.sqlite3")


def tearDownModule():
    os.environ.pop("PIPELINE_COST_LEDGER_PATH", None)
    _LEDGER_DIR.cleanup()


class ComputeRequestTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(api.app)

    def test_dates_outside_the_research_period_are_refused(self):
        far = (dt.date.today() + dt.timedelta(days=30)).isoformat()
        for date in ("2003-12-31", far, "1999-01-01"):
            self.assertEqual(self.client.post("/v1/crop/storm-index/compute", params={"date": date}).status_code, 400, date)
        self.assertEqual(self.client.post("/v1/crop/storm-index/compute", params={"date": "2024-02-30"}).status_code, 400)

    def test_a_running_computation_of_the_same_date_is_reported_and_a_fifth_one_is_refused(self):
        from Agents import County_Daily_Index as cdi
        jobs = {f"2022-09-{d:02d}": {"status": "running", "done": 0, "total": 30} for d in range(1, 5)}
        with mock.patch.dict(cdi.JOBS, jobs, clear=False), mock.patch.object(cdi, "start_job", return_value={"date": "x"}) as start, \
                mock.patch.object(cdi, "job_status", return_value={"status": "running"}):
            refused = self.client.post("/v1/crop/storm-index/compute", params={"date": "2022-10-10"})
            same = self.client.post("/v1/crop/storm-index/compute", params={"date": "2022-09-02"})
        self.assertEqual(refused.status_code, 429)
        self.assertEqual(same.status_code, 200)
        start.assert_called_once()

    def test_the_interactive_api_pages_are_off(self):
        for path in ("/docs", "/redoc", "/openapi.json"):
            self.assertEqual(self.client.get(path).status_code, 404, path)


if __name__ == "__main__":
    unittest.main()
