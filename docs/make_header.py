from pathlib import Path

OUT = Path(__file__).parent / "images"

LETTERS = {
    "w": (64, "M0-60V-16A16 16 0 0 0 32-16V-60M32-16A16 16 0 0 0 64-16V-60"),
    "o": (60, "M0-30A30 30 0 1 1 60-30A30 30 0 1 1 0-30"),
    "r": (28, "M0 0V-60M0-34A26 26 0 0 1 28-60"),
    "t": (36, "M10-84V-18A18 18 0 0 0 28 0H36M-6-60H34"),
    "h": (56, "M0-92V0M0-32A28 28 0 0 1 56-32V0"),
    "a": (60, "M0-30A30 30 0 1 1 60-30A30 30 0 1 1 0-30M60-60V0"),
    "p": (60, "M0-30A30 30 0 1 1 60-30A30 30 0 1 1 0-30"),
}
THEMES = {
    "dark": dict(ink="#f3e7cb", branch="#e0a94a", main="#6b5d3f", go="#a9c26a", back="#14110b"),
    "light": dict(ink="#33270d", branch="#b0750f", main="#b9a77f", go="#5c7421", back="#fbf6ea"),
}


def word(text, x, y, gap=27):
    parts = []
    for letter in text:
        width, path = LETTERS[letter]
        parts.append(f'<path transform="translate({x} {y})" d="{path}"/>')
        x += width + gap
    return "".join(parts), x - gap


def logo(theme, x=12, y=104):
    c = THEMES[theme]
    worth, end = word("worth", x, y)
    a, end = word("a", end + 56, y)
    stem = end + 56
    pr, end = word("pr", stem, y)
    low = y + 84
    merge = stem + 52
    commits = "".join(f'<circle cx="{cx}" cy="{low}" r="8"/>' for cx in (x, x + 185, x + 370))
    return f'''<g fill="none" stroke-width="13" stroke-linecap="round" stroke-linejoin="round">
<path stroke="{c['main']}" stroke-width="6" d="M{x} {low}H{end}"/>
<g fill="{c['main']}">{commits}<circle cx="{end}" cy="{low}" r="8"/></g>
<g stroke="{c['ink']}">{worth}{a}</g>
<g stroke="{c['branch']}">{pr}<path class="stem" pathLength="1" d="M{stem} {y - 60}V{low - 32}A32 32 0 0 0 {stem + 32} {low}H{merge}"/></g>
</g>
<circle class="go" cx="{merge}" cy="{low}" r="15" fill="{c['go']}"/>''', end + 14, low + 18


def header(theme):
    body, width, height = logo(theme)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="worthapr">
<style>.stem{{stroke-dasharray:1;animation:s 1.1s .3s ease-in-out backwards}}.go{{transform-box:fill-box;transform-origin:center;animation:g .35s 1.3s ease-out backwards}}
@keyframes s{{from{{stroke-dashoffset:.72}}}}@keyframes g{{from{{transform:scale(0)}}}}
@media (prefers-reduced-motion:reduce){{.stem,.go{{animation:none}}}}</style>
{body}
</svg>
'''


def social():
    body, width, _ = logo("dark")
    c = THEMES["dark"]
    scale = 1.5
    left = (1280 - width * scale) / 2
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 640" width="1280" height="640">
<rect width="1280" height="640" fill="{c['back']}"/>
<g transform="translate({left:.0f} 92) scale({scale})">{body}</g>
<g font-family="Menlo,Consolas,monospace" font-size="29" fill="{c['ink']}">
<text x="{left + 18:.0f}" y="500">Check if a GitHub issue is worth your time</text>
<text x="{left + 18:.0f}" y="542">before you write any code.</text></g>
</svg>
'''


if __name__ == "__main__":
    for name in THEMES:
        (OUT / f"header-{name}.svg").write_text(header(name))
    (OUT / "social.svg").write_text(social())
