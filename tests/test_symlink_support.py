import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from .symlink_support import create_test_symlink
else:
    from symlink_support import create_test_symlink


class SymlinkSupportTests(unittest.TestCase):
    def test_missing_windows_privilege_skips_link_creation(self):
        for directory in (False, True):
            error = OSError("privilege not held")
            error.winerror = 1314
            with self.subTest(directory=directory), patch.object(Path, "symlink_to", side_effect=error):
                with self.assertRaisesRegex(unittest.SkipTest, "WinError 1314"):
                    create_test_symlink(Path("alias"), Path("target"), target_is_directory=directory)

    def test_other_creation_errors_propagate(self):
        denied = PermissionError("access denied")
        denied.winerror = 5
        for error in (denied, FileExistsError(), OSError(1314, "errno is not winerror"), NotImplementedError()):
            with self.subTest(error=error), patch.object(Path, "symlink_to", side_effect=error):
                with self.assertRaises(type(error)) as raised:
                    create_test_symlink(Path("alias"), Path("target"))
                self.assertIs(raised.exception, error)
