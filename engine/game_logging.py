"""Per-engine logging policy. Never reconfigure the application logger."""
import logging

from engine import config

# A detached logger. Never mutate the shared file logger or the root logging level.
_silent = logging.Logger("remote-game")
_silent.disabled = True


def game_logger(engine):
    return _silent if getattr(engine, "memory_only", False) is True else config.get_logger()
