"""Real symlink fixtures for offline filesystem tests."""
import unittest
from pathlib import Path


def create_test_symlink(link: Path, target: Path, *, target_is_directory=False):
    try:
        link.symlink_to(target, target_is_directory=target_is_directory)
    except OSError as error:
        # ERROR_PRIVILEGE_NOT_HELD is specific to Windows. A generic permission
        # error can mean a broken fixture and should still fail the test.
        if getattr(error, "winerror", None) != 1314:
            raise
        raise unittest.SkipTest("WinError 1314: missing symlink creation privilege") from error
