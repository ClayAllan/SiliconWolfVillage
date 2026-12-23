"""Fail-closed round-budget checks. No credentials, sockets or live ledger."""

import json
import os
import socket
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import MagicMock, Mock, patch

import campus
import meter


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(socket.socket, "connect", side_effect=AssertionError("offline")))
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

    def test_refusal_blocks_other_games_before_error_body_arrives(self):
        response = Mock(status=403)
        admitted = []

        def read(size):
            try:
                admitted.append(meter.reserve("peer", 1))
            except RuntimeError:
                pass
            return b"permission denied"

        response.read.side_effect = read
        self._check_refusal(response, "auth")
        response.read.assert_called_once()
        self.assertEqual(admitted, [])

    def test_stop_during_connect_prevents_reserved_post(self):
        body = dict(model=meter.buaa.MODELS[0], max_tokens=256, messages=[])
        peer = meter.reserve("peer", 1)
        with patch("network.connected", return_value=True), patch.object(meter, "Direct") as direct:
            conn = direct.return_value
            conn.getresponse.return_value.status = 200
            conn.connect.side_effect = lambda: meter.finish(peer, dict(status=403))
            row, result = meter.send((0, "127.0.0.1"), "offline", "test", body)
            conn.request.assert_not_called()
            conn.close.assert_called_once()
        self.assertEqual((row["status"], result), (0, {}))
        self.assertGreater(row["charged"], 256)

    def test_preflight_refusal_stops_shared_round_without_reading_body(self):
        with (
            patch.object(meter, "preflight", campus.preflight),
            patch.object(campus, "wifi", return_value=(0, "127.0.0.1")),
            patch.object(campus, "_credential", return_value="offline"),
            patch.object(campus, "Direct") as direct,
        ):
            conn = direct.return_value
            response = conn.getresponse.return_value
            response.status = 403
            with self.assertRaises(RuntimeError):
                meter.setup()
            conn.request.assert_called_once()
            response.read.assert_not_called()
            conn.close.assert_called_once()
        with self.assertRaisesRegex(RuntimeError, "Round stopped"):
            meter.reserve("peer", 1)

    def test_preflight_checks_both_routes_without_recording_credentials(self):
        with (
            patch.object(meter, "preflight", campus.preflight),
            patch.object(campus, "OUT", meter.DB.parent),
            patch.object(campus, "wifi", return_value=(0, "127.0.0.1")),
            patch.object(campus, "_credential", return_value="offline-secret"),
            patch.object(campus, "Direct") as direct,
        ):
            response = direct.return_value.getresponse.return_value
            response.status = 200
            response.read.side_effect = [
                json.dumps({"data": [{"id": m} for m in campus.buaa.MODELS]}).encode(),
                b'{"data":{"object":"token_usage","total_available":1}}',
            ]
            self.assertEqual(meter.setup(), ((0, "127.0.0.1"), "offline-secret"))
            report = (campus.OUT / "preflight.json").read_text("utf8")
            self.assertTrue(json.loads(report)["quota_ok"])
            self.assertNotIn("offline-secret", report)
            self.assertEqual(direct.return_value.request.call_count, 2)
            self.assertEqual(meter.rows(), [])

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

    def test_sdk_uses_metered_transport_and_does_not_retry_refusal(self):
        from openai import OpenAI, PermissionDeniedError
        import transport

        key = "synthetic-test-session"
        model = campus.buaa.MODELS[0]
        with (
            patch.object(campus.buaa, "enabled", False),
            patch.object(campus.buaa, "client_options", campus.buaa.client_options),
            patch.object(transport, "setup", return_value=((0, "127.0.0.1"), "offline")),
            patch("network.connected", return_value=True),
            patch.object(meter, "Direct") as direct,
        ):
            response = direct.return_value.getresponse.return_value
            response.status = 403
            response.read.return_value = b"permission denied"
            transport.install("sdk")
            options = campus.buaa.client_options(key, model, model)
            with OpenAI(api_key=key, base_url=campus.URL, **options) as client:
                with self.assertRaises(PermissionDeniedError):
                    client.chat.completions.create(model=model, messages=[], max_tokens=256)
            direct.return_value.request.assert_called_once()
            self.assertEqual([row["status"] for row in meter.rows()], [403])
            with self.assertRaisesRegex(RuntimeError, "Round stopped"):
                meter.check()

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
