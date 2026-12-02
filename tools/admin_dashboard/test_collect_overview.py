"""collect_overview.py의 판정 규칙 시험. 네트워크·모델을 부르지 않는다.

    python -m unittest tools/admin_dashboard/test_collect_overview.py
"""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect_overview as co

NOW = dt.datetime(2026, 11, 9, 3, 0, tzinfo=dt.timezone.utc)


def commit(files, ticket="S15P31E109-1"):
    return {"files": files, "ticket": ticket}


class Classify(unittest.TestCase):
    def test_path_decides_area(self):
        self.assertEqual(co.area_of_files(["experiments/boundary_detection/x/a.py"]), "s1")
        self.assertEqual(co.area_of_files(["tools/admin_dashboard/app.js"]), "dash")
        self.assertEqual(co.area_of_files(["tools/job_monitor/monitor.py"]), "tools")

    def test_claimed_folder_without_slash(self):
        self.assertEqual(co.area_of_files(["tools/admin_dashboard"]), "dash")

    def test_shared_files_do_not_vote(self):
        self.assertEqual(co.area_of_files(["experiments/index.csv", "tools/code_reader/lessons/x.json", "apps/cooking_app/a.ts"]), "app")
        self.assertIsNone(co.area_of_files(["experiments/index.csv"]))

    def test_shared_only_commit_inherits_ticket_area(self):
        a, b = commit(["experiments/frame_sampling/x.py"]), commit(["experiments/index.csv"])
        co.classify([a, b])
        self.assertEqual(b["area"], "s2")

    def test_no_evidence_stays_unclassified(self):
        c = commit(["README.md"], ticket=None)
        co.classify([c])
        self.assertEqual(c["area"], "other")


class Claims(unittest.TestCase):
    def test_only_unexpired_are_active(self):
        live = {"since": "2026-11-09T02:30:00Z", "ttlMs": 45 * 60000, "paths": ["apps/a"], "agent": "x"}
        dead = {"since": "2026-11-09T01:00:00Z", "ttlMs": 45 * 60000, "paths": ["apps/b"], "agent": "y"}
        got = co.active_claims([live, dead], NOW)
        self.assertEqual([c["agent"] for c in got], ["x"])
        self.assertEqual(got[0]["left_s"], 15 * 60)

    def test_unknown_format_is_not_active(self):
        self.assertEqual(co.active_claims([{"agent": "z"}], NOW), [])


class LedgerBoard(unittest.TestCase):
    def test_expired_goes_to_stale_not_active(self):
        old = {"since": "2026-10-22T00:06:53.622Z", "ttlMs": 2700000, "paths": ["experiments/x"], "agent": "a"}
        self.assertEqual(co.active_claims([old], NOW), [])
        got = co.stale_claims([old], NOW)
        self.assertEqual([c["agent"] for c in got], ["a"])
        self.assertGreater(got[0]["overdue_s"], 0)

    def test_unknown_format_is_neither(self):
        self.assertEqual(co.stale_claims([{"agent": "z"}], NOW), [])
        self.assertIsNone(co.claim_end({"since": "모름", "ttlMs": 1}))

    def test_parse_subjects(self):
        text = "2026-11-09T11:00:00+09:00\x1fclaim(a): apps/x tools/admin_dashboard\n2026-11-09T11:01:00+09:00\x1frelease(a): all\n2026-11-09T11:02:00+09:00\x1frenew(a)\n2026-10-01T00:00:00+09:00\x1faxmap: ledger init\n2026-11-09T11:03:00+09:00\x1f이상한 제목"
        events, unparsed = co.parse_ledger_log(text)
        self.assertEqual([e["kind"] for e in events], ["claim", "release", "renew"])
        self.assertEqual(events[0]["paths"], ["apps/x", "tools/admin_dashboard"])
        self.assertTrue(events[1]["all"])
        self.assertEqual(unparsed, 1)

    def test_activity_counts_recent_claims_only(self):
        ev = [
            {"kind": "claim", "who": "a", "at": "2026-11-09T01:00:00Z", "paths": ["apps/x"], "all": False},
            {"kind": "release", "who": "a", "at": "2026-11-09T02:00:00Z", "paths": [], "all": True},
            {"kind": "claim", "who": "b", "at": "2026-10-01T01:00:00Z", "paths": ["apps/y"], "all": False},
        ]
        got = co.area_activity(ev, NOW)
        self.assertEqual([(x["id"], x["claims_7d"], x["people"]) for x in got], [("app", 1, ["a"])])


class Pods(unittest.TestCase):
    def test_only_billing_states_counted(self):
        raw = [
            {"id": "a", "status": "RUNNING", "cost": 2.0, "startedAt": "2026-11-09T02:00:00Z", "gpu": {"id": "L40S", "count": 1}},
            {"id": "b", "status": "EXITED", "cost": 5.0},
        ]
        got = co.summarize_pods(raw, NOW)
        self.assertEqual([p["id"] for p in got["pods"]], ["a"])
        self.assertEqual(got["pods"][0]["usd_so_far"], 2.0)
        self.assertFalse(got["cost_unknown"])

    def test_missing_cost_is_reported_not_zeroed(self):
        got = co.summarize_pods([{"id": "a", "status": "RUNNING", "startedAt": None}], NOW)
        self.assertIsNone(got["pods"][0]["usd_so_far"])
        self.assertTrue(got["cost_unknown"])


class SummaryGate(unittest.TestCase):
    def test_first_time_is_due(self):
        self.assertTrue(co.summary_due(None, "h1", NOW))

    def test_no_new_commit_is_not_due(self):
        self.assertFalse(co.summary_due({"head": "h1", "at": "2026-11-08T00:00:00Z"}, "h1", NOW))

    def test_new_commit_waits_an_hour(self):
        self.assertFalse(co.summary_due({"head": "h1", "at": "2026-11-09T02:30:00Z"}, "h2", NOW))
        self.assertTrue(co.summary_due({"head": "h1", "at": "2026-11-09T01:59:00Z"}, "h2", NOW))

    def test_failed_call_waits_an_hour(self):
        self.assertFalse(co.summary_due({"failed_at": "2026-11-09T02:59:00Z"}, "h1", NOW))
        self.assertTrue(co.summary_due({"failed_at": "2026-11-09T01:59:00Z"}, "h1", NOW))

    def test_empty_card_never_calls(self):
        self.assertFalse(co.summary_due(None, None, NOW))


if __name__ == "__main__":
    unittest.main()
