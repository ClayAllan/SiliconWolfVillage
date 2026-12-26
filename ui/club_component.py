"""Compile a self-contained judge with no network dependencies or credentials."""

import json
from pathlib import Path
from functools import lru_cache

import streamlit.components.v2 as components

from service.club_reports import parse_report

ROOT = Path(__file__).parent


def judge_html(seed=None):
    template = (ROOT / "club_judge" / "index.html").read_text(encoding="utf-8")
    image = (ROOT / "assets" / "club_image.js").read_text(encoding="utf-8")
    payload = json.dumps(seed or {}, ensure_ascii=False).replace("<", r"\u003c").replace("&", r"\u0026")
    tag = '<script id="club-seed" type="application/json">'
    if tag + "{}</script>" not in template or "<!--CLUB_BRIDGE-->" not in template:
        raise RuntimeError("法官助手资源缺失，请检查版本。")
    return template.replace(tag + "{}</script>", tag + payload + "</script>").replace(
        "<!--CLUB_BRIDGE-->", "<script>" + image + "</script>"
    )


@lru_cache(maxsize=1)
def _declare():
    return components.component(
        "paper_judge",
        html='<iframe title="实体牌法官助手" allow="clipboard-write" '
        'sandbox="allow-scripts allow-same-origin allow-downloads allow-modals" '
        'style="display:block;border:0;width:100%;height:460px"></iframe>',
        js=(ROOT / "assets" / "club_frame.js").read_text(encoding="utf-8"),
    )


def judge_widget(seed, key):
    result = _declare()(data=judge_html(seed).encode("utf-8"), key=key, on_report_change=lambda: None)
    raw = result.report
    if isinstance(raw, str):
        return parse_report(raw.encode("utf-8"))
    return None
