"""Interface themes: mosaic's own, a dozen RStudio favourites, and a few originals.

A theme colours the interface only. The page stays white paper in every theme, so a figure's
colours always look as they'll print.

The themes are the suite's (the shared library's _labapp/themes.py: the same ids, names, groups
and colours in mosaic, prose and archive). mosaic uses their colours as they are and adds its
own slots for the canvas (EXTRAS: guides, the area round the page, the rulers, guide lines, the
page's edge). Each theme sets the interface's colour variables (see the top of ui/css/app.css).
The server writes the chosen theme into the page as it loads (no flash of another theme), and the
Settings gallery (the shared _labapp/web/themes.js) swaps it live. "Match the system" uses a day
theme and a night theme, switched by the system's light or dark mode. Every theme keeps text
readable: tests/test_themes.py checks each against the WCAG contrast ratios. The RStudio
favourites take their colours from the editor themes of the same names (credited in
THIRD_PARTY_NOTICES.md).
"""
from __future__ import annotations

from ._labapp import themes as shared

# Variable name -> CSS custom property (in this order in the page's style)
VARS = {"bg": "--bg", "panel": "--panel", "panel2": "--panel-2", "text": "--text", "muted": "--muted",
        "line": "--line", "accent": "--accent", "accent_text": "--accent-text", "focus": "--focus", "sel": "--sel",
        "guide": "--guide", "warn": "--warn", "ok": "--ok", "danger": "--danger", "stage": "--stage",
        "hover": "--hover", "pressed": "--pressed", "ruler_bg": "--ruler-bg", "ruler_page": "--ruler-page",
        "ruler_tick": "--ruler-tick", "guide_line": "--guide-line", "page_edge": "--page-edge",
        "muted_pressed": "--muted-pressed"}

# mosaic's own slots, for each theme: a selection guide, the area round the page (stage), the
# rulers (their background, the page's span on them, their ticks), guide lines and the page's edge
EXTRAS = {
    "light": dict(guide="#d1007a", stage="#dcdcd7", ruler_bg="#ecece8", ruler_page="#ffffff", ruler_tick="#888881", guide_line="#0086b4", page_edge="#e53500"),
    "dark": dict(guide="#ef37a6", stage="#3a3b3e", ruler_bg="#202124", ruler_page="#34353a", ruler_tick="#7c7d83", guide_line="#1a92c2", page_edge="#ff4b15"),
    "contrast": dict(guide="#d4007f", stage="#000000", ruler_bg="#000000", ruler_page="#2a2a2a", ruler_tick="#ffffff", guide_line="#0a84c9", page_edge="#dd3400"),
    # RStudio favourites, light
    "textmate": dict(guide="#d1007a", stage="#e2e5e8", ruler_bg="#eceef0", ruler_page="#ffffff", ruler_tick="#838993", guide_line="#0089b8", page_edge="#f03800"),
    "tomorrow": dict(guide="#c82829", stage="#e0e0e0", ruler_bg="#ececec", ruler_page="#ffffff", ruler_tick="#868884", guide_line="#388b91", page_edge="#ea3700"),
    "solarized-light": dict(guide="#d33682", stage="#e3dcc7", ruler_bg="#f2ebd6", ruler_page="#fdf6e3", ruler_tick="#798a8a", guide_line="#248b83", page_edge="#e53600"),
    "dawn": dict(guide="#a71d5d", stage="#dfdddf", ruler_bg="#efedef", ruler_page="#f9f9f9", ruler_tick="#8e8694", guide_line="#691c97", page_edge="#e73600"),
    "xcode": dict(guide="#c800a4", stage="#dedede", ruler_bg="#eeeeee", ruler_page="#ffffff", ruler_tick="#898989", guide_line="#3a00dc", page_edge="#e73600"),
    # RStudio favourites, dark
    "tomorrow-night": dict(guide="#ce6868", stage="#3a3c3d", ruler_bg="#1a1b1d", ruler_page="#282a2e", ruler_tick="#808382", guide_line="#5f9e98", page_edge="#ff4c16"),
    "solarized-dark": dict(guide="#e74a93", stage="#293f46", ruler_bg="#00252f", ruler_page="#073642", ruler_tick="#658087", guide_line="#2a9d94", page_edge="#ff4c16"),
    "monokai": dict(guide="#f0407e", stage="#3a3c37", ruler_bg="#22231e", ruler_page="#3e3d32", ruler_tick="#8f8a73", guide_line="#3d9fb3", page_edge="#ff4b15"),
    "dracula": dict(guide="#e05aa8", stage="#393b42", ruler_bg="#242530", ruler_page="#343746", ruler_tick="#7d82a3", guide_line="#33a2b5", page_edge="#ff4b15"),
    "cobalt": dict(guide="#ff5885", stage="#2f3d4a", ruler_bg="#001e3a", ruler_page="#00305a", ruler_tick="#4a7aa6", guide_line="#1f8fe0", page_edge="#ff4b15"),
    "material": dict(guide="#e3537c", stage="#343d41", ruler_bg="#222c31", ruler_page="#2e3c43", ruler_tick="#6c8591", guide_line="#4f8fd6", page_edge="#ff4c16"),
    "twilight": dict(guide="#cf6a4c", stage="#3c3c3c", ruler_bg="#161616", ruler_page="#242424", ruler_tick="#7a747b", guide_line="#7688a7", page_edge="#ff4c16"),
    # Originals: your crops
    "pistachio": dict(guide="#8b4a6b", stage="#dce6c8", ruler_bg="#eef3e2", ruler_page="#fbfaf2", ruler_tick="#83906c", guide_line="#3f8e79", page_edge="#ec3700"),
    "walnut": dict(guide="#d85e72", stage="#453930", ruler_bg="#32241a", ruler_page="#46332a", ruler_tick="#9a8068", guide_line="#4b9e8c", page_edge="#ff4b15"),
    "alfalfa": dict(guide="#3f7f3a", stage="#e1d9ee", ruler_bg="#f0ebf8", ruler_page="#fbf9fd", ruler_tick="#9083a5", guide_line="#3f7f3a", page_edge="#e53600"),
    # Originals: science
    "lab-notebook": dict(guide="#c0392b", stage="#e4dece", ruler_bg="#f3f0e5", ruler_page="#fdfcf6", ruler_tick="#7b89b4", guide_line="#c0392b", page_edge="#008b78"),
    "blueprint": dict(guide="#e8590c", stage="#313c4a", ruler_bg="#14386a", ruler_page="#1b477f", ruler_tick="#9cc0ea", guide_line="#eb497d", page_edge="#009baa"),
    "chalkboard": dict(guide="#de7395", stage="#343e38", ruler_bg="#2a352f", ruler_page="#36443d", ruler_tick="#8a9a90", guide_line="#449dd0", page_edge="#ff4c16"),
    "terminal": dict(guide="#f33798", stage="#3c3c3c", ruler_bg="#050805", ruler_page="#101810", ruler_tick="#1f9e45", guide_line="#1f90c0", page_edge="#ff4c16"),
}



def _muted_pressed(c: dict) -> str:
    """Grey words on a selected row (--pressed: the Pages list's page numbers and sizes): the theme's
    own grey where it keeps 4.5:1 there, else taken towards its text colour, in steps of 5%, until
    it does (2026-12-09: Tomorrow, Tomorrow Night and Chalkboard had 4.4:1). Every other theme's is
    its grey, so it looks as it did."""
    def hex_of(rgb) -> str:
        return "#" + "".join(f"{round(v):02x}" for v in rgb)
    from ._labapp import glass
    for step in range(0, 101, 5):
        col = c["muted"] if not step else hex_of(glass.mix(c["text"], c["muted"], step / 100))
        if shared.contrast(col, c["pressed"]) >= 4.5:
            return col
    return c["text"]


THEMES = shared.themes("mosaic", extras=EXTRAS)
for _t in THEMES:   # (each theme's colours in VARS' order, as the page's style lists them)
    _t["colors"]["muted_pressed"] = _muted_pressed(_t["colors"])
    _t["colors"] = {k: _t["colors"][k] for k in VARS}
BY_ID = {t["id"]: t for t in THEMES}
GROUPS = shared.groups("mosaic")


# Liquid Glass (View > Glass; ui/css/glass.css): how much of a theme's own colour is painted over
# the glass at each level (0-1), light and dark themes; a theme whose text needs more to stay
# readable over anything behind the window gets more (glass_amounts). Dark themes' panels are a
# shade darker on glass (GLASS_SHADE), as the Mac's dark glass is.
GLASS_LEVELS = shared.GLASS_LEVELS
GLASS_SHADE = shared.GLASS_SHADE
GLASS_MUTED = shared.GLASS_MUTED   # (grey text on glass: this much of it, the rest the theme's text colour)


def glass_inks(theme: dict) -> list:
    """The text colours on glass: the text, and the grey text taken part of the way to it."""
    c = theme["colors"]
    return shared.glass_inks(c["text"], c["muted"])


def glass_panels(theme: dict) -> list:
    """The chrome's colours as they are on glass (a shade darker in a dark theme)."""
    return shared.glass_panels([theme["colors"][k] for k in ("panel", "panel2", "hover")], theme["dark"])


def glass_amounts(theme: dict) -> dict:
    """{level: amount (0-1)} for a theme: the level's own, or more where the theme's text needs it
    to keep 4.5:1 over the worst the glass shows (_labapp/glass.py WORST); pop-ups ("pop") also
    over a white or black page. High contrast stays solid."""
    return shared.glass_amounts(theme["dark"], glass_inks(theme), glass_panels(theme), [theme["colors"]["panel"]],
                                solid=theme["id"] == "contrast")


def _block(theme_id: str) -> str:
    t = BY_ID[theme_id]
    return shared.block(t["colors"], VARS, t["dark"], glass_amounts(t))


def css(theme: str = "system", day: str = "light", night: str = "dark") -> str:
    """The interface's colours for a theme id, or "system" (day and night themes by the system's mode)."""
    # (Asked for more contrast in the system settings: hints as strong as the text)
    return shared.css(theme, day, night, _block, more_contrast="--muted: var(--text); --muted-pressed: var(--text);")


def catalog() -> list[dict]:
    """The themes for the Settings gallery: id, name, group, dark, colours."""
    return shared.catalog(THEMES)


# Contrast (WCAG 2) ---------------------------------------------------------------------------

_luminance = shared.luminance
contrast = shared.contrast


# (foreground, background, minimum ratio): text 4.5:1; marks on the page and the stage 3:1
RULES = [(f, b, 4.5) for f in ("text", "muted") for b in ("panel", "panel2", "hover")] + [
    ("text", "pressed", 4.5), ("muted_pressed", "pressed", 4.5), ("text", "bg", 4.5), ("muted", "ruler_bg", 4.5), ("muted", "ruler_page", 4.5),
    ("accent_text", "accent", 4.5), ("warn", "panel", 4.5), ("ok", "panel", 4.5), ("danger", "panel", 4.5),
    ("focus", "panel", 3), ("sel", "panel", 3), ("ruler_tick", "ruler_bg", 3),
    ("sel", "#ffffff", 3), ("sel", "stage", 3), ("guide", "#ffffff", 3), ("guide", "stage", 3),
    ("guide_line", "#ffffff", 3), ("guide_line", "stage", 3), ("page_edge", "#ffffff", 3), ("page_edge", "stage", 3)]


def check(theme: dict) -> list[str]:
    """The contrast rules a theme breaks, as readable lines (empty if none)."""
    return shared.check(theme, RULES)
