"""Campus profile for the dedicated loopback launcher. No browser or save opt-in."""

BASE_URL = "http://10.212.82.50:3000/v1"
MODELS = (
    "GLM-5.3-Flash-hangzhou",
    "Qwen3.8-27B-W4A8",
    "Qwen3.8-Flash-Next",
    "qwen3.5-122b-a10b",
    "deepseek-v4-flash-0731",
)
enabled = False
disable_ds_thinking = False


def compact_vote(messages):
    """Omit only an adjacent, verbatim copy of this night's discussion on the wire."""
    import re

    if len(messages) < 2:
        return messages
    memo, prompt = messages[-2:]
    if memo.get("role") != "user" or prompt.get("role") != "user":
        return messages
    match = re.fullmatch(r"【狼队第([0-9]+)夜讨论纪要】(.+)", memo["content"], re.S)
    if match:
        day, text = match.groups()
        if (prompt["content"].startswith(f"【第{day}夜·狼人落刀·盲投】")
                and f"\n狼队讨论：\n{text}\n" in prompt["content"]):
            return messages[:-2] + [prompt]
    return messages


def client_options(api_key, good_model, wolf_model):
    if not api_key or not api_key.strip():
        raise ValueError("请填写本次会话的北航 API Key")
    if good_model not in MODELS or wolf_model not in MODELS:
        raise ValueError("请从北航模型列表中选择双方模型")
    # A gateway redirect must never forward a game prompt to another endpoint.
    try:
        from openai import DefaultHttpxClient as Client
    except ImportError:  # Older OpenAI 1.x
        from httpx import Client
    return {"http_client": Client(follow_redirects=False, trust_env=False)}
