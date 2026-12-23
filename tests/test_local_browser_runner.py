"""Runner regression tests without browsers, network access or a Playwright dependency."""
import os
import unittest
from unittest.mock import Mock, patch

import run_local_browser as runner


class BrowserConfigurationTests(unittest.TestCase):
    def test_channels_default_and_override(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(runner.browser_channels(), [None] * 4)
            os.environ["SWV_BROWSER_CHANNELS"] = "chrome, chrome,msedge,msedge"
            self.assertEqual(runner.browser_channels(), ["chrome", "chrome", "msedge", "msedge"])
            os.environ["SWV_BROWSER_CHANNELS"] = "chromium,chrome,chromium,msedge"
            self.assertEqual(runner.browser_channels(), [None, "chrome", None, "msedge"])

    def test_reject_invalid_channels(self):
        for raw in ("chrome", "chrome,,chrome,chrome", "chrome,chrome,msedge,unknown"):
            with patch.dict(os.environ, SWV_BROWSER_CHANNELS=raw), self.assertRaises(ValueError):
                runner.browser_channels()

    @patch.object(runner.time, "sleep")
    @patch.object(runner, "HTTPConnection")
    def test_direct_loopback_retries_until_healthy(self, connect, sleep):
        process = Mock()
        process.poll.return_value = None
        connection = connect.return_value
        connection.getresponse.side_effect = [OSError(), Mock(status=503), Mock(status=200)]
        with patch.dict(os.environ, HTTP_PROXY="http://proxy.invalid"):
            runner.wait_for_server(process, 8502)
        connect.assert_called_with("127.0.0.1", 8502, timeout=1)
        connection.request.assert_called_with("GET", "/_stcore/health")
        self.assertEqual(connection.close.call_count, 3)
        self.assertEqual(sleep.call_count, 2)

    def test_server_exit_and_deadline_fail(self):
        process = Mock()
        process.poll.return_value = 1
        with self.assertRaises(RuntimeError):
            runner.wait_for_server(process, 8502)
        with patch.object(runner.time, "monotonic", side_effect=[0, 31]), self.assertRaises(TimeoutError):
            runner.wait_for_server(process, 8502)


class HostButtonTests(unittest.TestCase):
    def test_no_host_mutation_if_fragment_stalls(self):
        host = Mock()
        host.locator.return_value.evaluate.return_value = False
        with self.assertRaises(TimeoutError):
            runner.click_host_control(host, "邀请 1 号")
        host.get_by_role.assert_not_called()

    def test_host_click_stays_scoped_to_idle_app_and_current_button(self):
        host = Mock()
        runner.host_button(host, "撤销 1 号").click()
        host.locator.assert_called_once_with('[data-testid="stApp"][data-test-script-state="notRunning"]')
        idle = host.locator.return_value
        idle.locator.assert_called_once_with('button:not([data-stale="true"] *)')
        host.get_by_role.assert_called_once_with("button", name="撤销 1 号", exact=True)
        role = host.get_by_role.return_value
        role.and_.assert_called_once_with(idle.locator.return_value)
        role.and_.return_value.click.assert_called_once()
        role.click.assert_not_called()


class SubmitTests(unittest.TestCase):
    def setUp(self):
        self.page = Mock()
        self.retired = set()
        self.errors = Mock()
        self.errors.filter.return_value.count.return_value = 0
        self.controls = Mock()
        self.controls.evaluate_all.return_value = ["st-key-send_first"]
        self.control = Mock()
        self.idle = Mock()
        self.ready = self.idle.locator.return_value
        self.click = self.ready.get_by_role.return_value.click
        self.page.locator.side_effect = lambda selector: {
            '[data-testid="stApp"][data-test-script-state="notRunning"]': self.idle,
            '[class*="st-key-send_"]': self.controls,
            '[class~="st-key-send_first"]': self.control,
        }.get(selector, self.errors)

    def submit(self):
        runner.submit_action(self.page, self.retired, TimeoutError)

    def test_waits_for_exact_control_and_rejects_return(self):
        self.submit()
        form = self.page.get_by_test_id.return_value.filter
        form.assert_called_once_with(has=self.control)
        form.return_value.get_by_label.return_value.fill.assert_called_once()
        self.idle.wait_for.assert_called_once_with(state="attached")
        self.idle.locator.assert_called_once_with('[class~="st-key-send_first"]:not([data-stale="true"])')
        self.ready.get_by_role.assert_called_once_with("button", name="提交行动", exact=True)
        self.control.wait_for.assert_called_once_with(state="detached", timeout=30000)
        with self.assertRaises(AssertionError):
            self.submit()
        self.click.assert_called_once()

    def test_refresh_during_click_requires_control_to_be_gone(self):
        self.click.side_effect = TimeoutError
        self.control.count.return_value = 1
        with self.assertRaises(TimeoutError):
            self.submit()
        self.assertFalse(self.retired)
        self.control.count.side_effect = [1, 0]
        self.submit()
        self.control.wait_for.assert_called_once_with(state="detached", timeout=30000)
        self.assertTrue(self.retired)

    def test_stalled_fragment_cannot_submit(self):
        self.idle.evaluate.return_value = False
        with self.assertRaises(TimeoutError):
            self.submit()
        self.assertFalse(self.retired)
        self.click.assert_not_called()

    def test_changed_action_during_refresh_never_clicks_replacement(self):
        self.control.count.return_value = 0
        self.submit()
        self.assertTrue(self.retired)
        self.click.assert_not_called()

    def test_stuck_form_fails_after_click(self):
        self.control.wait_for.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.submit()
        self.assertFalse(self.retired)

    def test_page_and_driver_errors_propagate(self):
        self.click.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            self.submit()
        self.click.side_effect = TimeoutError
        self.control.count.side_effect = [1, 0]
        self.errors.filter.return_value.count.side_effect = [0, 0, 1]
        with self.assertRaises(AssertionError):
            self.submit()
        self.assertFalse(self.retired)

    def test_persistent_missing_submit_alert_fails_before_click(self):
        self.errors.filter.return_value.wait_for.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.submit()
        self.errors.filter.assert_called_with(has_text="Missing Submit Button")
        self.click.assert_not_called()

    def test_never_clicks_ambiguous_or_missing_controls(self):
        self.controls.evaluate_all.return_value = []
        self.submit()
        for keys in (["st-key-send_first", "st-key-send_second"], [None], ["st-key-send_!"]):
            self.controls.evaluate_all.return_value = keys
            with self.assertRaises(AssertionError):
                self.submit()
        self.click.assert_not_called()
