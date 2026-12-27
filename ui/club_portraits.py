"""Original, offline seat emblems. A seat always looks the same across deals."""

from base64 import b64encode
from functools import lru_cache


# Sky, coat, markings. Only the public seat number selects a portrait.
_PALETTE = (
    ("28626c", "f4bf77", "ad5d3e"), ("665688", "bcc3e0", "53557b"),
    ("935341", "f4e3c4", "ae6841"), ("376381", "8997b9", "313b59"),
    ("685579", "ffa982", "bd5b59"), ("386962", "eee3d5", "82726b"),
    ("996334", "b4b4c8", "4c475d"), ("46598b", "ffd8a4", "c97940"),
    ("8f596c", "c4d9db", "5b7888"), ("226075", "f1e7c9", "68504c"),
    ("566e4a", "e8a27d", "86463d"), ("814f47", "c8b4db", "69537e"),
)


def _portrait(index, sky, coat, mark):
    pattern = (
        'M24 15l5 10 3-11 4 11 5-10',
        'M13 15Q30 8 37 17Q26 37 10 34Z',
        'M50 14Q35 7 29 17Q39 36 54 34Z',
        'M9 33Q24 34 32 19Q40 34 55 33L50 10H13Z',
    )[index % 4]
    eyes = (
        '<path d="M18 34q4-6 8 0m12 0q4-6 8 0" fill="none" stroke="#242030" stroke-width="3" stroke-linecap="round"/>'
        if index % 3 == 1 else
        '<path d="M22 31v4m20-4v4" stroke="#242030" stroke-width="5" stroke-linecap="round"/>'
    )
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
    <rect width="64" height="64" fill="#{sky}"/>
    <path fill="#fff5d8" d="M31 2l1 4 4 1-4 1-1 4-1-4-4-1 4-1zM3 24l2 2-2 2-2-2zm56 20 2 2-2 2-2-2z"/>
    <path fill="#{mark}" d="M10 64q21-32 44 0"/>
    <path fill="#{coat}" d="M10 26L11 7Q13 4 24 15Q32 13 40 15Q52 4 53 7L54 26Q66 54 32 54T10 26"/>
    <path fill="#{mark}" d="{pattern}"/>
    <path fill="#f49586" d="M14 13l6 5-6 4zm36 0-6 5 6 4z"/>
    <ellipse cx="32" cy="43" rx="13" ry="9" fill="#fff2d8"/>
    {eyes}
    <path d="M29 38h6l-3 4z" fill="#743e40"/>
    <path d="M26 43q3 4 6-1 3 5 6 1" fill="none" stroke="#553238" stroke-width="1.6"/>
    <path d="M10 38l7 1m30 0 7-1" stroke="#f78b76" stroke-width="3" stroke-linecap="round"/>
    </svg>"""
    return "data:image/svg+xml;base64," + b64encode(svg.encode()).decode()


@lru_cache(maxsize=1)
def portrait_css():
    return "".join(
        f'.ct-avatar[data-n="{index + 1}"]{{background-image:url("{_portrait(index, *palette)}")}}'
        for index, palette in enumerate(_PALETTE)
    )
