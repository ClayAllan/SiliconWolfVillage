import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from storage.save_package import (
    MAX_SAVE_PACKAGE_BYTES,
    SAVE_PACKAGE_API_VERSION,
    load_save_file,
    store_uploaded_save,
    validate_save_payload,
)


def valid_payload():
    roles = (
        ["狼人"] * 4
        + ["平民"] * 4
        + ["预言家", "女巫", "猎人", "守卫"]
    )
    players = {
        str(seat): {"role": role, "alive": True, "style": "冷静", "memory": ""}
        for seat, role in enumerate(roles, start=1)
    }
    agent_memory = {
        str(seat): {
            "system": {"role": "system", "content": f"你是{role}"},
            "role": role,
            "hard_facts": "",
            "summary": "",
            "recent": [],
            "public_evidence": ([{"id": 17, "seat": 4, "phase": "第1天", "text": "公开发言"}]
                                if seat == 1 else []),
            "public_cursor": 17 if seat == 1 else 0,
            "public_seen": [17] if seat == 1 else [],
            "decisions": ([{"kind": "vote", "action": {"vote_target": 4}, "basis": "公开证据"}]
                          if seat == 1 else []),
            "_action_context": {},
        }
        for seat, role in enumerate(roles, start=1)
    }
    engine = {
        "game_id": "game-0123456789ab",
        "started_at": "2026-12-02T09:00:00+08:00",
        "board_name": "",
        "human_seat": None,
        "human_private_messages": [],
        "archive_basename": None,
        "archive_complete": False,
        "random_seed": 42,
        "players": players,
        "public_log": [],
        "published_alive": {str(seat): True for seat in range(1, 13)},
        "war_board_recipients": [],
        "reasoning_log": {},
        "phase": "准备中",
        "day": 0,
        "winner": None,
        "sheriff": None,
        "wolves": [1, 2, 3, 4],
        "role_seats": {"平民": 8, "预言家": 9, "女巫": 10, "猎人": 11, "守卫": 12},
        "role_skills": {
            **{str(seat): {} for seat in range(1, 13)},
            "9": {"checks": [[4, "狼人"]]},
            "10": {"antidote": False, "poison": True, "history": [[1, "解药", 4]]},
            "12": {"last": None, "history": [[1, None]]},
        },
        "election_state": 0,
        "war_board": None,
        "election_speeches": [],
        "replay_logs": [],
        "objective_events": [],
        "public_claims": [],
        "confirmed_roles": {},
        "badge_history": [],
        "explosion_events": [],
        "last_exiled_seat": None,
        "last_exiled_camp": None,
        "charm_target": None,
        "charm_sprung": False,
        "lovers": None,
        "pending_night_deaths": {},
        "pending_wolf_night_seats": [],
        "pending_wolf_night_day": None,
    }
    manager = {
        "agent_memory": agent_memory,
        "truth": "",
        "api_stats": {
            "submitted": 0, "success": 0, "fallback": 0, "canceled": 0,
            "attempt_errors": 0, "timeouts": 0, "circuit_breaks": 0,
        },
        "token_usage": {
            "total_tokens": 0, "prompt_tokens": 0, "completion_tokens": 0,
            "cache_hit_tokens": 0, "cache_miss_tokens": 0, "reasoning_tokens": 0,
            "unmetered_returns": 0, "unknown_requests": 0,
            "summary_requests": 0, "summary_total_tokens": 0,
            "by_response_kind": {},
        },
        "consecutive_failures": 0,
        "last_diagnostic": None,
        "circuit_open": False,
        "diagnostics": [],
    }
    return {
        "version": "v6",
        "saved_at": "20261202_090000",
        "meta": {"day": 0, "phase": "准备中", "winner": None, "alive": 12},
        "engine": engine,
        "manager": manager,
    }


def encoded(payload):
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def valid_payload_at_size_limit():
    """Return normalized v6 state and its exact 16 MiB compact UTF-8 encoding."""
    payload = validate_save_payload(encoded(valid_payload()))

    def compact():
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    # Spread the padding over all seats to respect the per-string limit.
    # Each 局 uses three UTF-8 bytes. ASCII fills the remaining bytes.
    memories = payload["manager"]["agent_memory"]
    size, extra = divmod(MAX_SAVE_PACKAGE_BYTES - len(compact()), len(memories))
    for index, memory in enumerate(memories.values()):
        memory["summary"] = "局" * (size // 3) + "x" * (size % 3 + (index < extra))
    return payload, compact()

if __package__:
    from .symlink_support import create_test_symlink
else:
    from symlink_support import create_test_symlink


class PortableSaveTests(unittest.TestCase):
    def test_save_package_exposes_explicit_runtime_api_version(self):
        self.assertEqual(SAVE_PACKAGE_API_VERSION, 1)
        self.assertEqual(MAX_SAVE_PACKAGE_BYTES, 16 * 1024 * 1024)
        self.assertTrue(callable(load_save_file))
        self.assertTrue(callable(store_uploaded_save))
        self.assertTrue(callable(validate_save_payload))

    def test_save_package_load_ignores_stale_replay_recorder_cache(self):
        stale = types.ModuleType("storage.replay_recorder")
        module_path = (
            Path(__file__).resolve().parents[1]
            / "storage"
            / "save_package.py"
        )
        spec = importlib.util.spec_from_file_location(
            "storage.save_package_stale_cache_test", module_path
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)

        with patch.dict(sys.modules, {"storage.replay_recorder": stale}):
            spec.loader.exec_module(module)

        self.assertEqual(module.SAVE_PACKAGE_API_VERSION, 1)
        self.assertTrue(callable(module.validate_save_payload))
        self.assertTrue(callable(module.store_uploaded_save))
        from storage.path_validation import validate_archive_basename, validate_game_id
        self.assertIs(module.validate_archive_basename, validate_archive_basename)
        self.assertIs(module.validate_game_id, validate_game_id)

    def test_real_engine_and_agent_manager_export_restore_round_trip(self):
        from agent.ai_agent import AgentManager
        from engine import config
        from engine.game_engine import GameEngine

        manager = AgentManager(
            api_key="offline-test-key",
            base_url="https://api.deepseek.com",
            good_model="offline-test",
            wolf_model="offline-test",
            fallback_model="",
        )
        restored_manager = None
        try:
            engine = GameEngine(manager)
            engine.setup(config.GAME_BOARDS[config.DEFAULT_BOARD])
            payload = {
                "version": "v6",
                "saved_at": "20261202_090000",
                "meta": {"day": engine.day, "phase": engine.phase, "winner": engine.winner,
                         "alive": len(engine.alive_seats())},
                "engine": engine.export_state(),
                "manager": manager.export_state(),
            }
            normalized = validate_save_payload(encoded(payload))
            restored_manager = AgentManager(
                api_key="offline-test-key",
                base_url="https://api.deepseek.com",
                good_model="offline-test",
                wolf_model="offline-test",
                fallback_model="",
            )
            restored_manager.load_state(normalized["manager"])
            restored_engine = GameEngine(restored_manager)
            restored_engine.load_state(normalized["engine"])
            self.assertEqual(restored_engine.wolves, engine.wolves)
            self.assertEqual(
                {seat: role.role_name for seat, role in restored_engine.roles.items()},
                {seat: role.role_name for seat, role in engine.roles.items()},
            )
            self.assertEqual(restored_manager.agent_memory[1]["role"], engine.players[1]["role"])
        finally:
            manager.shutdown()
            if restored_manager is not None:
                restored_manager.shutdown()

    def test_valid_v6_save_is_stored_with_server_generated_name(self):
        raw = encoded(valid_payload())
        with tempfile.TemporaryDirectory() as directory:
            name = store_uploaded_save(raw, directory)
            self.assertTrue(name.startswith("portable_D0_"))
            self.assertTrue(name.endswith(".json"))
            self.assertNotIn("/", name)
            saved = json.loads((Path(directory) / name).read_text(encoding="utf-8"))
            self.assertEqual(saved["version"], "v6")
            self.assertEqual(saved["engine"]["wolves"], [1, 2, 3, 4])
            self.assertEqual(saved["engine"]["role_seats"]["守卫"], 12)

    def test_rejects_invalid_json_wrong_version_and_missing_state(self):
        cases = [
            (b"{bad", "JSON"),
            (encoded({**valid_payload(), "version": "v5"}), "版本"),
            (encoded({"version": "v6", "engine": [], "manager": {}}), "engine"),
            (encoded({"version": "v6", "engine": {}, "manager": {}}), "players"),
            (encoded({"version": "v6", "engine": valid_payload()["engine"], "manager": []}), "manager"),
        ]
        for raw, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                validate_save_payload(raw)

    def test_rejects_invalid_player_roster_and_derived_role_mismatch(self):
        mutations = []
        missing_seat = valid_payload()
        del missing_seat["engine"]["players"]["12"]
        mutations.append((missing_seat, "完整包含"))
        unknown_role = valid_payload()
        unknown_role["engine"]["players"]["12"]["role"] = "未知身份"
        mutations.append((unknown_role, "已注册角色"))
        invalid_alive = valid_payload()
        invalid_alive["engine"]["players"]["1"]["alive"] = "true"
        mutations.append((invalid_alive, "布尔"))
        wrong_wolves = valid_payload()
        wrong_wolves["engine"]["wolves"] = [1, 2, 3]
        mutations.append((wrong_wolves, "真实角色"))
        wrong_role_seat = valid_payload()
        wrong_role_seat["engine"]["role_seats"]["守卫"] = 11
        mutations.append((wrong_role_seat, "真实身份分布"))
        for payload, message in mutations:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                validate_save_payload(encoded(payload))

    def test_rejects_skill_memory_and_private_identity_corruption(self):
        bad_skill = valid_payload()
        bad_skill["engine"]["role_skills"]["10"] = {"antidote": "false"}
        bad_memory = valid_payload()
        bad_memory["manager"]["agent_memory"]["1"]["recent"] = ["not-a-message"]
        wrong_identity = valid_payload()
        wrong_identity["manager"]["agent_memory"]["1"]["role"] = "平民"
        for payload, message in (
            (bad_skill, "布尔"),
            (bad_memory, "必须是对象"),
            (wrong_identity, "真实身份不一致"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                validate_save_payload(encoded(payload))

    def test_rejects_missing_private_memory_and_malformed_role_histories(self):
        missing_memory = valid_payload()
        missing_memory["manager"].pop("agent_memory")
        with self.assertRaisesRegex(ValueError, "私有记忆"):
            validate_save_payload(encoded(missing_memory))

        missing_system = valid_payload()
        missing_system["manager"]["agent_memory"]["1"]["system"] = None
        with self.assertRaisesRegex(ValueError, "system 缺失"):
            validate_save_payload(encoded(missing_system))

        bad_seer_history = valid_payload()
        bad_seer_history["engine"]["role_skills"]["9"]["checks"] = [[4]]
        with self.assertRaisesRegex(ValueError, "字段数量"):
            validate_save_payload(encoded(bad_seer_history))

        bad_witch_history = valid_payload()
        bad_witch_history["engine"]["role_skills"]["10"]["history"] = [[1, "解药+毒药", 4]]
        with self.assertRaisesRegex(ValueError, "药剂类型"):
            validate_save_payload(encoded(bad_witch_history))

    def test_rejects_malformed_public_evidence_and_known_board_mismatch(self):
        bad_evidence = valid_payload()
        bad_evidence["manager"]["agent_memory"]["1"]["public_evidence"] = [
            {"id": 17, "seat": 4, "phase": "第1天"}
        ]
        with self.assertRaisesRegex(ValueError, "text 缺失"):
            validate_save_payload(encoded(bad_evidence))

        bad_board = valid_payload()
        bad_board["engine"]["board_name"] = "12人标准预女猎守"
        bad_board["engine"]["players"]["12"]["role"] = "骑士"
        bad_board["engine"]["role_seats"] = {
            "平民": 8, "预言家": 9, "女巫": 10, "猎人": 11, "骑士": 12
        }
        with self.assertRaisesRegex(ValueError, "板子角色分布"):
            validate_save_payload(encoded(bad_board))

    def test_public_seen_uses_event_ids_not_player_seats(self):
        payload = valid_payload()
        payload["manager"]["agent_memory"]["1"]["public_seen"] = [17, 1024, 2048]
        normalized = validate_save_payload(encoded(payload))
        self.assertEqual(
            normalized["manager"]["agent_memory"]["1"]["public_seen"],
            [17, 1024, 2048],
        )
        payload["manager"]["agent_memory"]["1"]["public_seen"] = [17, "bad"]
        with self.assertRaisesRegex(ValueError, "整数"):
            validate_save_payload(encoded(payload))

    def test_rejects_credentials_oversized_upload_duplicate_keys_and_nonfinite_numbers(self):
        payload = valid_payload()
        payload["manager"]["api_key"] = "must-not-import"
        with self.assertRaisesRegex(ValueError, "凭证"):
            validate_save_payload(encoded(payload))
        with self.assertRaisesRegex(ValueError, "16 MiB"):
            validate_save_payload(b"x" * (MAX_SAVE_PACKAGE_BYTES + 1))
        with self.assertRaisesRegex(ValueError, "重复 JSON 字段"):
            validate_save_payload(b'{"version":"v6","version":"v6"}')
        with self.assertRaisesRegex(ValueError, "非有限数值"):
            validate_save_payload(b'{"version":"v6","value":NaN}')

    def test_rejects_path_metadata_in_uploaded_save(self):
        for field, value in (
            ("archive_basename", "../outside"),
            ("archive_basename", r"..\\outside"),
            ("game_id", "../outside"),
        ):
            payload = valid_payload()
            payload["engine"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                validate_save_payload(encoded(payload))

    def test_legacy_v6_defaults_are_migrated_without_losing_real_roles(self):
        payload = valid_payload()
        engine = payload["engine"]
        for field in ("wolves", "role_seats", "published_alive", "war_board_recipients",
                      "public_log", "reasoning_log", "role_skills"):
            engine.pop(field, None)
        normalized = validate_save_payload(encoded(payload))
        self.assertEqual(normalized["engine"]["wolves"], [1, 2, 3, 4])
        self.assertEqual(normalized["engine"]["role_seats"]["守卫"], 12)
        self.assertTrue(normalized["engine"]["published_alive"]["12"])
        self.assertEqual(len(normalized["manager"]["agent_memory"]), 12)

    def test_load_save_file_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save_D0_20261202_090000_abcd1234.json"
            path.write_bytes(encoded(valid_payload()))
            self.assertEqual(load_save_file(path.name, directory)["version"], "v6")
            with self.assertRaisesRegex(ValueError, "文件名无效"):
                load_save_file("../outside.json", directory)
            with self.assertRaisesRegex(ValueError, "文件名无效"):
                load_save_file(r"..\\outside.json", directory)

    def test_load_save_file_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as workspace:
            directory = Path(workspace) / "saves"
            directory.mkdir()
            outside = Path(workspace) / "outside.json"
            outside.write_bytes(encoded(valid_payload()))
            link = directory / "save_D0_20261202_090001_deadbeef.json"
            create_test_symlink(link, outside)
            with self.assertRaisesRegex(ValueError, "符号链接"):
                load_save_file(link.name, directory)

    def test_normalized_import_size_is_checked_before_creating_a_file(self):
        payload = valid_payload()
        for field in ("wolves", "role_seats", "published_alive", "role_skills"):
            payload["engine"].pop(field, None)
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        normalized = validate_save_payload(raw)
        normalized_size = len(
            json.dumps(normalized, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
        self.assertGreater(normalized_size, len(raw))

        with tempfile.TemporaryDirectory() as directory:
            with patch("storage.save_package.MAX_SAVE_PACKAGE_BYTES", len(raw) + 1):
                with self.assertRaisesRegex(ValueError, "规范化后的存档超过 16 MiB"):
                    store_uploaded_save(raw, directory)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_failed_import_does_not_create_partial_file(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                store_uploaded_save(b'{"version":"v1"}', directory)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_legacy_null_collections_and_event_cursors_are_normalized(self):
        payload = valid_payload()
        payload["engine"]["public_log"] = None
        payload["engine"]["reasoning_log"] = None
        payload["engine"]["published_alive"] = {"1": True}
        payload["engine"]["pending_night_deaths"] = None
        payload["manager"]["agent_memory"]["1"]["recent"] = None
        payload["manager"]["agent_memory"]["1"]["public_seen"] = None
        payload["manager"]["agent_memory"]["1"]["public_cursor"] = None
        payload["manager"]["truth"] = None
        normalized = validate_save_payload(encoded(payload))
        self.assertEqual(normalized["engine"]["public_log"], [])
        self.assertEqual(normalized["engine"]["reasoning_log"], {})
        self.assertEqual(len(normalized["engine"]["published_alive"]), 12)
        self.assertEqual(normalized["engine"]["pending_night_deaths"], {})
        self.assertEqual(normalized["manager"]["agent_memory"]["1"]["recent"], [])
        self.assertEqual(normalized["manager"]["agent_memory"]["1"]["public_seen"], [])
        self.assertEqual(normalized["manager"]["agent_memory"]["1"]["public_cursor"], 0)
        self.assertEqual(normalized["manager"]["truth"], "")


if __name__ == "__main__":
    unittest.main()
