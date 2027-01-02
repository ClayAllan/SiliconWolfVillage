"""Build the paper judge download and the private, embedded judge components."""

from base64 import b64encode
from collections import Counter
import json
from pathlib import Path
from functools import lru_cache

import streamlit.components.v2 as components

from engine.club_boards import PRESETS, board_name, rules_for
from service.club_reports import parse_report
from ui.club_portraits import portrait_css
from ui.club_voice import _bank, _mechanical_bank, sound_bank

NEUTRAL_AVATAR_READER = 1
ROOT = Path(__file__).parent


def judge_html(seed=None):
    if seed and ("roles" in seed or "round_id" in seed):
        raise ValueError("电子牌仅可在本场法官台使用。")
    return _judge_source(seed)


@lru_cache(maxsize=2)
def _judge_audio(offline):
    folder = ROOT / "club_table_widgets"
    style = "\n".join((folder / f"{name}.css").read_text(encoding="utf-8")
                      for name in ("widgets", "voice"))
    widget = (folder / "voice.js").read_text(encoding="utf-8")
    player = widget[widget.index("function mount(root)"):]
    bridge = (folder / "judge_voice.js").read_text(encoding="utf-8")
    config = {}
    if offline:
        audio, clips = _bank()
        config = {"url": "data:audio/mpeg;base64," + b64encode(audio).decode("ascii"), "clips": clips}
        extra, offsets = _mechanical_bank()
        config.update(extraUrl="data:audio/mpeg;base64," + b64encode(extra).decode("ascii"),
                      extraClips=offsets)
    return (f"<style>{style}</style><script>(() => {{\n{player}\n{bridge}\n"
            f"window.clubSound({json.dumps(config)});\n}})();</script>")


@lru_cache(maxsize=1)
def _judge_presets():
    """Only public rules go into the standalone and embedded judge tools."""
    entries = []
    for size, board in PRESETS:
        rules = rules_for(size, board)
        preset = dict(size=size, board=board_name(size, board), deck=Counter(rules.roles),
                      night=rules.night_order, explosions=rules.badge_explosions, dualGuard=rules.dual_guard)
        if rules.dual_role and not rules.dual_guard:
            preset["dualRole"] = rules.dual_role
        entries.append(json.dumps(preset, ensure_ascii=False, separators=(",", ":")))
    return ("[\n" + ",\n".join(entries) + "\n]").replace("<", r"\u003c").replace("&", r"\u0026")


def _judge_art(seed, offline):
    """Never put a whole sheet or an external dependency in a portable file."""
    if not seed or not seed.get("avatars"):
        return ""
    from service.club_avatar_ids import valid_snapshot_avatar
    from ui.club_avatars import sheets, thumbnail
    ids = sorted({value for name in [*seed["players"], seed.get("judge")]
                  if valid_snapshot_avatar(value := seed["avatars"].get(name))})
    if not ids:
        return ""
    config = {"tiles": {key: thumbnail(key) for key in ids}} if offline else {"sheets": sheets()}
    artwork = json.dumps(config, separators=(",", ":")).replace("<", r"\u003c").replace("&", r"\u0026")
    source = (ROOT / "club_table_widgets" / "avatars.js").read_text(encoding="utf-8")
    return '<script>' + source + '\nwindow.clubAvatars = avatarBook(' + artwork + ');</script>'


def _judge_source(seed, *, offline=True):
    template = (ROOT / "club_judge" / "index.html").read_text(encoding="utf-8")
    image = (ROOT / "assets" / "club_image.js").read_text(encoding="utf-8")
    payload = json.dumps(seed or {}, ensure_ascii=False).replace("<", r"\u003c").replace("&", r"\u0026")
    tag = '<script id="club-seed" type="application/json">'
    if tag + "{}</script>" not in template or "<!--CLUB_BRIDGE-->" not in template:
        raise RuntimeError("法官助手资源缺失，请检查版本。")
    # The HTML also runs directly from disk. Its bundled catalog is checked
    # against this generator in the offline browser suite.
    prefix, marker, tail = template.partition('<script id="club-presets" type="application/json">')
    if not marker or "</script>" not in tail:
        raise RuntimeError("法官助手缺少板子配置。")
    template = prefix + marker + _judge_presets() + tail[tail.index("</script>"):]
    template = template.replace("/*CLUB_PORTRAITS*/", portrait_css())
    template = template.replace("<!--CLUB_AUDIO-->", _judge_audio(offline))
    return template.replace(tag + "{}</script>", tag + payload + "</script>").replace(
        "<!--CLUB_BRIDGE-->", _judge_art(seed, offline) + "<script>" + image + "</script>"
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


def judge_widget(seed, key, *, draft=None, on_draft=None, paused=False, overdue=False, requested=False,
                 resuming=False):
    digital = "roles" in seed or "round_id" in seed
    if digital and not callable(on_draft):
        raise ValueError("电子牌法官台需要本场草稿服务。")
    data = {"source": _judge_source(seed, offline=False), "audio": sound_bank(include_mechanical=True)}
    if digital:
        data["draft"] = draft
        data["paused"] = paused
        data["resuming"] = resuming
        data["audio"].update(breakDue=overdue, requested=requested)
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
