"""Display only known zero-vote reasons. Never echo arbitrary archive fields."""
_REASONS = {
    "human": "真人玩家主动弃票", "model": "主动弃票", "technical_fallback": "技术性未提交",
    "manual_skip": "人工跳过", "invalid_target": "无效目标",
}


def zero_reason(source):
    return _REASONS.get(source, "来源未标注") if isinstance(source, str) else "来源未标注"


def zero_votes(row):
    sources = row.get("decision_sources")
    if not isinstance(sources, dict):
        sources = {}
    return {str(seat): zero_reason(sources.get(str(seat), sources.get(seat)))
            for seat, target in row.get("votes", {}).items() if target == 0}
