import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from compare_v6_saves import main
from test_save_package import encoded, valid_payload


class SaveComparisonTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.files = [Path(folder.name) / f"save_{index}.json" for index in (1, 2)]
        self.data = valid_payload()
        self.data["engine"]["human_seat"] = 12
        self.data["engine"]["human_private_messages"] = ["private-example"]
        self.files[0].write_bytes(encoded(self.data))

    def compare(self, code):
        self.files[1].write_bytes(encoded(self.data))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(self.files), code)
        result = output.getvalue()
        for hidden in ("private-example", str(self.files[0].parent), "狼人", "synthetic-secret"):
            self.assertNotIn(hidden, result)
        return result

    def test_fresh_export_and_transient_context(self):
        self.compare(2)
        self.data["saved_at"] = "20261202_090002"
        self.data["manager"]["agent_memory"]["1"].pop("_action_context")
        self.compare(0)

    def test_changes_only_report_categories(self):
        self.data["manager"]["agent_memory"]["3"]["summary"] = "synthetic-secret"
        self.data["engine"]["human_private_messages"] = []
        self.data["engine"]["role_skills"]["12"]["last"] = 5
        output = self.compare(1)
        for category in ("玩家记忆", "私密技能结果", "技能状态"):
            self.assertIn(category, output)

    def test_validator_errors_do_not_disclose_paths_or_input(self):
        self.data["synthetic-secret"] = {"api_key": "private-example"}
        self.compare(2)
