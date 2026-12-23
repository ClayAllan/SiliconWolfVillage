"""Fail-closed round-budget checks. No credentials, sockets or live ledger."""

import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import meter


class BudgetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(meter, "DB", Path(tmp.name) / "local.sqlite"))
        self.enterContext(
            patch.dict(os.environ, {"SWV_CONFIRMED_FREE_BUAA": "yes", "SWV_ROUND_START": str(time.time())})
        )
        self.enterContext(patch.object(meter, "preflight", return_value=None))
        meter.setup()

    def test_limit_and_unsettled_usage(self):
        call = meter.reserve("sample", meter.LIMIT)
        meter.finish(call, dict(status=0, error="TimeoutError"))
        with self.assertRaises(RuntimeError):
            meter.reserve("sample", 1)
        self.assertEqual(meter.rows()[0]["charged"], meter.LIMIT)

    def test_receipt_releases_unused_reservation(self):
        i = meter.reserve("sample", meter.LIMIT)
        meter.finish(i, dict(status=200, tokens=43))
        meter.reserve("sample", meter.LIMIT - 43)
        with self.assertRaises(RuntimeError):
            meter.reserve("sample", 1)

    def test_parallel_slots_survive_restart(self):
        for _ in range(4):
            meter.reserve("sample", 1)
        meter.setup()
        with self.assertRaises(RuntimeError):
            meter.reserve("sample", 1)

    def test_explicit_round_limit_includes_all_previous_charges(self):
        with meter.ledger() as db:
            db.execute("create table round_limit(tokens integer)")
            db.execute("insert into round_limit values(?)", (meter.LIMIT + 83,))
            db.execute("create table settled as select * from calls where 0")
            db.execute("insert into settled values(0,'old',80,'{}')")
        meter.reserve("next", meter.LIMIT + 3)
        self.assertEqual(sum(r["charged"] for r in meter.rows()), meter.LIMIT + 83)
        with self.assertRaises(RuntimeError):
            meter.reserve("next", 1)

    def test_expiry_cannot_be_reset(self):
        with meter.ledger() as db:
            db.execute("update budget set deadline=0")
        with self.assertRaises(RuntimeError):
            meter.setup()

    def test_limit_or_server_failure_trips_stop(self):
        for status in (429, 500, 429):
            meter.finish(meter.reserve("sample", 1), dict(status=status))
        with self.assertRaises(RuntimeError):
            meter.check()

    def test_redirect_is_terminal(self):
        meter.finish(meter.reserve("sample", 1), dict(status=307))
        with self.assertRaises(RuntimeError):
            meter.reserve("sample", 1)

    def test_incomplete_game_stops_batch(self):
        import runpy
        import sys

        folder = meter.DB.parent
        (folder / "game1.json").write_text('{"ended": false}', encoding="utf8")
        with (
            patch("campus.OUT", folder),
            patch("probe.ranking", return_value=list(meter.buaa.MODELS)),
            patch("transport.install", return_value={}),
            patch.object(sys, "argv", ["games.py"]),
            self.assertRaisesRegex(SystemExit, "Game incomplete"),
        ):
            runpy.run_path(str(Path(__file__).with_name("games.py")), run_name="__main__")

    def test_no_authorization_no_request(self):
        with patch.dict(os.environ, {"SWV_CONFIRMED_FREE_BUAA": ""}):
            with self.assertRaises(RuntimeError):
                meter.setup()


if __name__ == "__main__":
    unittest.main()
