"""Bounded public evidence selection tests."""
import unittest

from agent.public_memory import select_evidence


class PublicMemoryTests(unittest.TestCase):
    def test_seen_cursor_uses_set_semantics_and_omitted_ids_are_bounded(self):
        entries = [
            {"id": index, "seat": index % 12 + 1, "phase": "第1天", "text": f"公开发言{index}"}
            for index in range(1, 1201)
        ]
        evidence, selected, omitted = select_evidence(
            entries, cursor=list(range(1, 1201)), max_chars=1200, max_omitted_ids=32
        )
        self.assertTrue(evidence)
        self.assertLessEqual(len(omitted), 32)
        self.assertLess(len(omitted), len(entries) - len(selected))
        self.assertTrue(set(selected).isdisjoint(omitted))

    def test_numeric_cursor_still_selects_newer_events(self):
        entries = [
            {"id": index, "seat": 1, "phase": "第1天", "text": f"事件{index}"}
            for index in range(1, 8)
        ]
        _, selected, _ = select_evidence(entries, cursor=4, max_chars=10000)
        self.assertEqual(selected, list(range(1, 8)))


if __name__ == "__main__":
    unittest.main()
