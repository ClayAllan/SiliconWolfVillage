"""Fail-closed round-budget checks. No credentials, sockets or live ledger."""

import os
import socket
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import MagicMock, Mock, patch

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

    def test_403_stops_shared_budget_even_when_error_body_is_unreadable(self):
        response = Mock(status=403)
        response.read.side_effect = TimeoutError("synthetic detail")
        self._check_refusal(response, None)

    def test_403_records_only_a_sanitized_hint_and_stops_batch(self):
        response = Mock(status=403)
        response.read.return_value = b"permission denied: synthetic detail"
        self._check_refusal(response, "auth")

    def _check_refusal(self, response, hint):
        body = dict(model=meter.buaa.MODELS[0], max_tokens=256, messages=[])
        with patch("network.connected", return_value=True), patch.object(meter, "Direct") as direct:
            direct.return_value.getresponse.return_value = response
            row, result = meter.send((0, "127.0.0.1"), "offline", "test", body)
            direct.return_value.request.assert_called_once()
            direct.return_value.close.assert_called_once()
        self.assertEqual(result, {})
        self.assertEqual(row["status"], 403)
        self.assertEqual(row.get("hint"), hint)
        self.assertGreater(row["charged"], body["max_tokens"])
        self.assertNotIn("synthetic detail", str(meter.rows()))
        with self.assertRaisesRegex(RuntimeError, "Round stopped"):
            meter.reserve("another game", 1)

    def test_redirect_is_terminal(self):
        meter.finish(meter.reserve("sample", 1), dict(status=307))
        with self.assertRaises(RuntimeError):
            meter.reserve("sample", 1)

    def test_total_timeout_interrupts_incomplete_headers(self):
        self._check_deadline("headers")

    def test_round_deadline_interrupts_nonstreaming_body(self):
        self._check_deadline("body")

    def test_total_timeout_interrupts_partial_stream_line(self):
        self._check_deadline("stream")

    def _check_deadline(self, phase):
        body = dict(model=meter.buaa.MODELS[0], max_tokens=256, messages=[], stream=phase == "stream")
        connection = Mock()
        sock = connection.sock
        response = MagicMock(status=200)
        alarm = Mock()
        now = time.time()
        with meter.ledger() as db:
            db.execute("update budget set deadline=?", (now + 11,))

        def stalled_read():
            # Trigger the watchdog while the reader is still waiting for data.
            alarm.fire()
            raise TimeoutError()

        def headers():
            if phase == "headers":
                stalled_read()
            # HTTPConnection relinquishes the socket on Connection: close.
            connection.sock = None
            return response

        def timer(interval, callback):
            self.assertEqual(interval, 10 if phase == "body" else 5)
            alarm.fire = callback
            return alarm

        connection.getresponse.side_effect = headers
        response.read.side_effect = response.__iter__.side_effect = stalled_read
        with (
            patch("network.connected", return_value=True),
            patch.object(meter, "Direct", return_value=connection),
            patch("threading.Timer", side_effect=timer),
            patch.object(meter, "clock", return_value=1.0),
            patch("time.time", return_value=now),
        ):
            row, result = meter.send((0, "127.0.0.1"), "offline", "test", body,
                                     timeout=60 if phase == "body" else 5)
        alarm.start.assert_called_once()
        alarm.cancel.assert_called_once()
        sock.shutdown.assert_called_once_with(socket.SHUT_RDWR)
        connection.close.assert_called_once()
        self.assertEqual(result, {})
        self.assertEqual(row["status"], 0)
        self.assertEqual(row["error"], "TimeoutError")
        self.assertEqual(meter.rows()[0]["charged"], row["bytes"] + 4096 + 256)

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
