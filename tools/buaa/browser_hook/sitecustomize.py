"""Opt-in instrumentation for the isolated Streamlit child only."""

import os
import sys

if os.environ.pop("SWV_BROWSER_METER", "") == "yes":
    try:
        from transport import install
        from campus import OUT

        install(os.environ["SWV_WEB_TAG"], inject=True)
        from agent.ai_agent import AgentManager
        from engine.game_engine import GameEngine
        import time
        import json

        old = AgentManager._record_api

        def record(self, **payload):
            if payload.get("record_type") == "completed":
                with (OUT / (os.environ["SWV_WEB_TAG"] + "-events.jsonl")).open("a", encoding="utf8") as f:
                    f.write(
                        json.dumps(
                            [
                                payload.get("response_kind"),
                                payload.get("status"),
                                payload.get("duration_ms"),
                            ]
                        )
                        + "\n"
                    )
            return old(self, **payload)

        AgentManager._record_api = record
        # Independent synthetic sessions; same deal for repeated tests.
        init = GameEngine.__init__

        def seeded(self, manager):
            init(self, manager)
            self.random_seed = 9612
            self.rng.seed(self.random_seed)

        GameEngine.__init__ = seeded
        (OUT / (os.environ["SWV_WEB_TAG"] + ".ready")).touch()
    except BaseException:
        os._exit(71)
