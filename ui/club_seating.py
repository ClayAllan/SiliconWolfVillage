"""Meeting projections. Keep queue rank, seat number and live table access separate."""
from dataclasses import dataclass
from html import escape

from service.club_series import reseat
from ui import club_personal as personal


def seats_for(event, size):
    """Keep in-range seats first, then fill from displaced and available players."""
    seats = reseat(event.get("proposed", []), size, event["queue"] + event["maybe"])
    extras = iter(name for name in event["queue"] if name not in seats)
    return [name or next(extras, None) for name in seats]


def next_step(active, can_start, organizer, count, size, confirming):
    """Choose emphasis only. The caller must still authorize each control."""
    if active:
        return "desk"
    if confirming:
        return "signup"
    if count < size and (can_start or organizer):
        return "share"
    return "desk" if can_start else "signup"


def rows(size):
    """Zero-based indices in visual order, like the in-person hand."""
    for left in range((size + 1) // 2):
        right = size - 1 - left
        yield (left, right) if left < right else (left,)


@dataclass(frozen=True)
class Seating:
    places: tuple
    kind: str
    confirmed: tuple = ()
    waiting: tuple = ()
    tentative: tuple = ()

    @classmethod
    def from_event(cls, event):
        if event["status"] == "进行中":
            # Neither electronic swaps nor local paper-judge swaps update the lock roster.
            kind = "attendance" if event.get("mode", "paper") != "paper" else "paper"
            return cls(tuple(event["roster"]), kind)
        size = event.get("size", 12)
        queue = event["queue"]
        return cls(tuple(seats_for(event, size)), "plan" if "proposed" in event else "queue",
                   tuple(queue[:size]), tuple(queue[size:]), tuple(event["maybe"]))

    @property
    def count(self):
        return len(self.confirmed) if self.kind in ("plan", "queue") else len(self.places)

    def personal_status(self, name, status):
        if self.kind == "queue" and name in self.confirmed:
            return ("已递补" if status.startswith("已递补") else "已报名") + " · 等待排座"
        if self.kind != "plan":
            return status
        if name in self.confirmed:
            status = "已递补 · 正选" if status.startswith("已递补") else "已报名 · 正选"
            if name not in self.places:
                return status + " · 待排座"
        if name in self.places:
            return f"{status} · 建议座位 {self.places.index(name) + 1:02} 号"
        return status

    def _tile(self, i, current, cards):
        name = self.places[i]
        numbered = self.kind == "plan"
        number = f'<small>{i+1:02}</small>' if numbered else ""
        if name is None:
            if not numbered:
                return ""
            empty = "空位"
            return f'<div class="free" role="listitem">{number}<span>{empty}</span></div>'
        card = cards[name] if cards is not None else {"nickname": name}
        badge = ""
        if name in self.waiting:
            badge = f"候补第 {self.waiting.index(name)+1} 位"
        elif name in self.tentative:
            badge = "待定"
        me = name == current
        note = " · ".join(v for v in ("我" if me and card["nickname"] != "我" else "", badge) if v)
        label = f"<em>{note}</em>" if note else ""
        return (
            f'<div class="{"self" if me else "taken"}" role="listitem">{number}'
            f'{personal.face(card, 32)}<div class="place-name"><b>{escape(card["nickname"])}</b>'
            f'{label}{personal.recent_badge(card)}</div></div>'
        )

    def html(self, current, cards):
        title, hint = {
            "queue": ("报名名单", "按报名顺序"),
            "plan": ("本局建议座次", "以锁定时的到场名单为准"),
            "paper": ("到场名单", "实际座位以现场法官安排为准"),
            "attendance": ("到场名单", "实际座位以电子牌桌为准"),
        }[self.kind]
        order = range(len(self.places))
        if self.kind == "plan":
            order = (i for row in rows(len(self.places)) for i in row)
        tiles = "".join(self._tile(i, current, cards) for i in order)
        return (
            f'<section class="meet-seating" data-layout="{self.kind}">'
            f'<div class="c-meta"><b>{title}</b><span>{hint}</span></div>'
            f'<div class="c-roster meet-places" role="list" aria-label="{title}">{tiles}</div></section>'
        )

    def overflow(self, data):
        """Every applicant appears once. Planned substitutes keep their original rank."""
        def outside(names):
            return [name for name in names if name not in self.places]

        html = personal.member_line(data, "正选待排座", outside(self.confirmed))
        if any(name in self.places for name in self.waiting):
            for i, name in enumerate(self.waiting, 1):
                if name not in self.places:
                    html += personal.member_line(data, f"候补第 {i} 位", [name])
        else:
            html += personal.member_line(data, "候补", self.waiting)
        return html + personal.member_line(data, "待定", outside(self.tentative))
