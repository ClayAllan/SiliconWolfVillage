"""Restrict SDK requests to the budgeted campus path. One local diagnostic fault on demand."""

import json
import threading
from campus import URL, buaa, sdk_httpx
from meter import send, setup


def install(tag, *, inject=False):
    httpx = sdk_httpx()
    route, key = setup()
    original = buaa.client_options
    gate = threading.Lock()
    state = {"fault": inject, "count": 0}

    class Measured(httpx.BaseTransport):
        def handle_request(self, request):
            if request.method != "POST" or str(request.url) != URL + "/chat/completions":
                raise RuntimeError("Rejected route")
            body = json.loads(request.content)
            with gate:
                if state["fault"] and body["max_tokens"] == 256:
                    state["fault"] = False
                    return httpx.Response(503, json={"error": {"message": "synthetic fault"}})
                state["count"] += 1
                if tag.startswith("web") and state["count"] > 45:
                    raise RuntimeError("Web sample complete")
            row, result = send(route, key, state["tag"], body, request.extensions["timeout"]["read"])
            if not row["status"]:
                raise httpx.ReadTimeout("No response", request=request)
            return httpx.Response(row["status"], json=result)

    def options(api_key, good_model, wolf_model):
        if api_key != "synthetic-test-session":
            raise ValueError("Only the synthetic test session is accepted")
        original(api_key, good_model, wolf_model)["http_client"].close()
        return {"http_client": httpx.Client(transport=Measured(), trust_env=False, follow_redirects=False)}

    buaa.client_options = options
    buaa.enabled = True
    state["tag"] = tag
    return state
