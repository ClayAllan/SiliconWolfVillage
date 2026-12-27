"""Build the paper judge download and the private, embedded judge components."""

import json
from pathlib import Path
from functools import lru_cache

import streamlit.components.v2 as components

from service.club_reports import parse_report
from ui.club_portraits import portrait_css

ROOT = Path(__file__).parent


def judge_html(seed=None):
    if seed and ("roles" in seed or "round_id" in seed):
        raise ValueError("电子牌仅可在本场法官台使用。")
    return _judge_source(seed)


def _judge_source(seed):
    template = (ROOT / "club_judge" / "index.html").read_text(encoding="utf-8")
    image = (ROOT / "assets" / "club_image.js").read_text(encoding="utf-8")
    payload = json.dumps(seed or {}, ensure_ascii=False).replace("<", r"\u003c").replace("&", r"\u0026")
    tag = '<script id="club-seed" type="application/json">'
    if tag + "{}</script>" not in template or "<!--CLUB_BRIDGE-->" not in template:
        raise RuntimeError("法官助手资源缺失，请检查版本。")
    template = template.replace("/*CLUB_PORTRAITS*/", portrait_css())
    return template.replace(tag + "{}</script>", tag + payload + "</script>").replace(
        "<!--CLUB_BRIDGE-->", "<script>" + image + "</script>"
    )


@lru_cache(maxsize=2)
def _declare(digital):
    title = "电子牌法官助手" if digital else "实体牌法官助手"
    return components.component(
        "digital_judge" if digital else "paper_judge",
        html=f'<iframe title="{title}" allow="clipboard-write" '
        'sandbox="allow-scripts allow-same-origin allow-downloads allow-modals" '
        'style="display:block;border:0;width:100%;height:460px"></iframe>',
        js=(ROOT / "assets" / "club_frame.js").read_text(encoding="utf-8"),
    )


def judge_widget(seed, key, *, draft=None, on_draft=None):
    digital = "roles" in seed or "round_id" in seed
    if digital and not callable(on_draft):
        raise ValueError("电子牌法官台需要本场草稿服务。")
    data = {"source": _judge_source(seed)}
    if digital:
        data["draft"] = draft
    result = _declare(digital)(
        data=json.dumps(data, ensure_ascii=False).encode("utf-8"), key=key,
        on_report_change=lambda: None, on_draft_change=lambda: None,
    )
    if digital and result.draft is not None:
        try:
            snapshot = json.loads(result.draft)
        except (ValueError, TypeError, RecursionError):
            raise ValueError("无法读取法官草稿。") from None
        if not isinstance(snapshot, dict) or snapshot.get("round_id") != seed["round_id"]:
            raise ValueError("草稿与当前场次不符。")
        on_draft(snapshot)
    raw = result.report
    if isinstance(raw, str):
        return parse_report(raw.encode("utf-8"))
    return None
