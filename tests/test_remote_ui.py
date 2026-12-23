"""Real app routing with synthetic Secrets. Never emit rendered credentials on failure."""
from pathlib import Path
import secrets
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from service.remote_game import RemoteTables
from ui import remote_table


APP = Path(__file__).resolve().parents[1] / "app.py"


def visit(**params):
    page = AppTest.from_file(str(APP), default_timeout=12)
    page.query_params.update(play="remote", **params)
    return page.run()


def click(page, label):
    next(button for button in page.button if button.label == label).click().run()


class RemoteWebTests(unittest.TestCase):
    def setUp(self):
        self.key = secrets.token_urlsafe(32)
        self.tables = RemoteTables(lambda: self.key)
        tables = patch.object(remote_table, "_tables", self.tables)
        tables.start()
        self.addCleanup(tables.stop)

    def test_disabled_creation_has_no_local_storage_or_api(self):
        with patch("storage.session_storage.storage_paths") as storage, patch("agent.ai_agent.AgentManager") as ai:
            for self.key in (None, "short"):
                page = visit()
                self.assertFalse(bool(page.exception))
                self.assertTrue(any("暂未启用" in w.value for w in page.warning))
                self.assertFalse(bool(page.text_input))
                self.assertFalse(bool(page.sidebar.button))
                self.assertNotIn("game_service", page.session_state.filtered_state)
            self.assertFalse(storage.called or ai.called)

    def test_links_never_authorize_or_fall_back_to_owner_panels(self):
        locator = secrets.token_urlsafe(12)
        self.assertTrue(remote_table.room_link(locator) ==
                        "https://siliconwolfvillage.streamlit.app/?play=remote&table=" + locator)
        for bad in ("", "x" * 17, "https://invalid", "a" * 15 + "&"):
            with self.assertRaises(ValueError):
                remote_table.room_link(bad)
            self.assertTrue(bool(visit(table=bad).error))
        page = visit(table=locator)
        self.assertFalse(bool(page.exception))
        self.assertFalse(bool(page.code))
        self.assertFalse(any(b.label in {"提交行动", "创建远程房间", "开始对局"} for b in page.button))
        self.assertTrue(bool(visit(table=locator, room=locator).error))
        self.assertTrue(bool(visit(table=[locator, locator]).error))

    def test_credentials_never_reappear_as_form_defaults(self):
        page = visit()
        self.assertFalse(bool(page.exception))
        self.assertEqual(page.text_input[0].value, "")
        self.assertFalse(any(self.key in field.value for field in page.markdown))
        page.text_input[0].set_value("invalid")
        click(page, "创建远程房间")
        self.assertFalse(bool(page.exception))
        self.assertFalse(bool(page.text_input[0].value))
        self.assertFalse(bool(self.tables._rooms))
        self.assertTrue(any("密钥无效" in w.value for w in page.warning))
        page.text_input[0].set_value(self.key)
        click(page, "创建远程房间")
        self.assertFalse(bool(page.exception))
        self.assertTrue(len(self.tables._rooms) == 1)
        self.assertFalse(self.key in str(page.session_state.filtered_state))
        self.assertFalse(any(self.key in snippet.value for snippet in page.code))
        self.assertTrue(len(page.code) == 2)
        _, locator, owner = page.session_state["swv_remote_connection"]
        self.addCleanup(self.tables.close, locator, owner, 0)
        stranger = visit(table=locator)
        self.assertFalse(bool(stranger.code))
        self.assertFalse(owner in str(stranger.session_state.filtered_state))
        self.assertNotIn("swv_remote_connection", stranger.session_state.filtered_state)

    def test_exit_page_releases_the_observer_session(self):
        from engine import config

        locator, owner = self.tables.create(self.key, config.DEFAULT_BOARD, [1, 2])
        room = self.tables.room(locator)
        invitation = room.public_invite(owner, 0)
        self.addCleanup(self.tables.close, locator, owner, 1)
        page = visit(table=locator)
        page.radio[0].set_value("公开观战")
        page.text_input[0].set_value(invitation)
        click(page, "进入房间")
        self.assertFalse(page.exception)
        browser = page.session_state["swv_remote_browser"]
        _, _, token = page.session_state["swv_remote_connection"]
        room.replay(token, browser, observer=True)
        click(page, "退出页面")
        self.assertFalse(page.exception)
        self.assertNotIn("swv_remote_connection", page.session_state.filtered_state)
        with self.assertRaises(PermissionError):
            room.replay(token, browser, observer=True)

    def test_secrets_unavailable_does_not_expose_parser_details(self):
        with patch.object(remote_table.st, "secrets") as settings:
            settings.get.side_effect = FileNotFoundError("missing")
            self.assertIsNone(remote_table._read_key())
            settings.get.assert_called_once_with("SWV_REMOTE_HOST_KEY")
