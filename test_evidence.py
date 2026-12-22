import json
import unittest

from verify import HERE, audit, read, recorded, retry


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.batch = json.loads(read(HERE / "episode.json"))

    def test_baseline(self):
        recorded()
        rows, bad = audit(self.batch)
        self.assertEqual(len(rows), 69)
        self.assertEqual(bad[2, "local", False], 13)

    def test_detects_misattributed_ticket(self):
        self.batch[0]["tickets"][0][1] = "Unknown"
        with self.assertRaisesRegex(ValueError, "differs"):
            audit(self.batch)

    def test_missing_run(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            audit(self.batch[:-1])

    def test_mislabeled_worker(self):
        self.batch[-1]["results"][0]["pid"] = -1
        with self.assertRaisesRegex(ValueError, "PID|process"):
            audit(self.batch)

    def test_wrong_replay_key(self):
        items = json.loads(read(HERE / "retries.json"))
        items[1]["state"]["results"][1]["op"] = "changed"
        with self.assertRaisesRegex(ValueError, "Replay mismatch"):
            retry(items)

    def test_fresh_results_need_not_have_thirteen_duplicates(self):
        row = next(r for r in self.batch if not r["before"] and len(r["tickets"]) == 2)
        ticket = row["tickets"].pop()[0]
        call = next(c for c in row["results"] if c["ticket"] == ticket)
        call.update(status=409, ticket=None)
        row["created"] -= 1
        row["conflicts"] += 1
        self.assertEqual(audit(self.batch)[1][2, "local", False], 12)


class ScreenCaptureTests(unittest.TestCase):
    def test_changed_strategy(self):
        from verify import check_capture

        for src, wrong_mode in [("double", "unique"), ("fixed", "local")]:
            with self.subTest(src=src):
                row = json.loads(read(HERE / (src + ".json")))
                row["mode"] = wrong_mode
                with self.assertRaisesRegex(ValueError, "Wrong recorded setup"):
                    check_capture(src, row, row["tickets"])

    def test_changed_worker_count(self):
        from verify import check_capture

        row = json.loads(read(HERE / "fixed.json"))
        row["count"] = 1
        with self.assertRaisesRegex(ValueError, "Wrong recorded setup"):
            check_capture("fixed", row, row["tickets"])
