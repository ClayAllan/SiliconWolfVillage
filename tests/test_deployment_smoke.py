"""Exercise the workflow's inline smoke check with synthetic browser responses."""
import io
import itertools
import os
import re
import sys
import textwrap
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch


WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/deployment-smoke.yml"
MARKER = "SWV-TEST-READY"


class DeploymentSmokeTests(unittest.TestCase):
    def run_smoke(self, statuses, *, visible=True, body=""):
        # Run the same Python block used by Actions without a checkout step in
        # the deployment job or a Playwright dependency in the unit-test job.
        source = WORKFLOW.read_text(encoding="utf-8")
        block = re.search(r"^ +python - <<'PY'\n(.*?)^ +PY$", source, re.MULTILINE | re.DOTALL)
        self.assertIsNotNone(block)
        script = textwrap.dedent(block.group(1))
        clock = Mock()
        clock.monotonic.side_effect = itertools.count(0, 10)
        api = MagicMock()
        browser = api.sync_playwright.return_value.__enter__.return_value.chromium.launch.return_value
        page = browser.new_page.return_value
        page.goto.side_effect = [None if s is None else Mock(status=s) for s in statuses]
        frame = Mock(url="https://example.invalid/frame")
        page.frames = [frame]
        frame.locator.return_value.inner_text.return_value = body
        match = frame.get_by_text.return_value
        match.count.return_value = 1
        match.first.is_visible.return_value = visible
        env = {"APP_URL": "https://example.invalid/", "EXPECTED_MARKER": MARKER}
        with (
            patch.dict(os.environ, env),
            patch.dict(sys.modules, {"time": clock, "playwright.sync_api": api}),
            redirect_stdout(io.StringIO()),
            self.assertRaises(SystemExit) as stopped,
        ):
            exec(compile(script, str(WORKFLOW), "exec"), {})
        return stopped.exception.code, page

    def test_waits_for_http_200_even_with_visible_ready_marker(self):
        code, page = self.run_smoke([503, None, 200])
        self.assertEqual(code, 0)
        self.assertEqual(page.goto.call_count, 3)
        page.frames[0].get_by_text.assert_called_with("部署验收标记：" + MARKER, exact=True)

    def test_http_200_without_visible_marker_times_out(self):
        code, _ = self.run_smoke([200] * 60, visible=False)
        self.assertIn("within 10 minutes", str(code))

    def test_non_200_with_ready_marker_times_out(self):
        code, _ = self.run_smoke([503] * 60)
        self.assertIn("within 10 minutes", str(code))
        self.assertIn("received HTTP 503", str(code))

    def test_startup_error_is_terminal(self):
        code, page = self.run_smoke([500], body="This app has encountered an error")
        self.assertIn("startup error", str(code))
        self.assertEqual(page.goto.call_count, 1)

    def test_degraded_mode_is_terminal(self):
        code, page = self.run_smoke([200], visible=False, body="SWV-20261202-PR48-SAVE-DEGRADED-V1")
        self.assertIn("not accepted in degraded mode", str(code))
        self.assertEqual(page.goto.call_count, 1)


class RemoteLobbySmokeTests(unittest.TestCase):
    def run_lobby(self, status, visible, configured):
        source = WORKFLOW.read_text(encoding="utf-8")
        blocks = re.findall(r"^ +python - <<'PY'\n(.*?)^ +PY$", source, re.MULTILINE | re.DOTALL)
        script = textwrap.dedent(blocks[1])
        clock = Mock()
        clock.monotonic.side_effect = itertools.count(0, 100)
        api = MagicMock()
        page = api.sync_playwright.return_value.__enter__.return_value.chromium.launch.return_value.new_page.return_value
        page.goto.return_value.status = status
        frame = Mock()
        page.frames = [frame]
        frame.get_by_role.side_effect = lambda role, **_: Mock(
            is_visible=Mock(return_value=visible if role == "heading" else configured))
        frame.get_by_text.return_value.is_visible.return_value = not configured
        with (patch.dict(sys.modules, {"time": clock, "playwright.sync_api": api}),
              redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as stopped):
            exec(compile(script, str(WORKFLOW), "exec"), {})
        self.assertEqual(page.goto.call_args.args[0], "https://siliconwolfvillage.streamlit.app/?play=remote")
        return stopped.exception.code

    def test_accepts_lobby_with_or_without_owner_configuration(self):
        for configured in (True, False):
            self.assertEqual(self.run_lobby(200, True, configured), 0)

    def test_http_and_lobby_required(self):
        self.assertNotEqual(self.run_lobby(503, True, True), 0)
        self.assertNotEqual(self.run_lobby(200, False, True), 0)
