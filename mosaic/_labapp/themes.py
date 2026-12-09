"""Interface themes shared by the apps: the same 22 themes, ids, names and groups in mosaic, prose
and archive (each app's own three, a dozen RStudio favourites, and a few originals).

A theme colours an app's interface only (never a figure's page, a manuscript's page or a PDF).

What is here, and what each app adds
------------------------------------
Each theme here has the suite's *base* colours (BASE): the window behind everything (bg), the
panels (panel, panel2), text and grey text (text, muted), rules (line), the main colour and the
text on it (accent, accent_text), the focus ring (focus), the selection (sel), warnings, success
and errors (warn, ok, danger), and a hovered and a pressed control (hover, pressed).

An app turns these into its own colour variables:

- mosaic uses the base colours as they are and keeps its own extra slots for its canvas (guide,
  stage, rulers, guide lines, the page's edge) as a table of its own per theme, merged in with
  ``themes(own_group="mosaic", extras=...)``. Its themes then come out exactly as before.
- archive maps the base colours to its own variables (archive/themes.py: the toolbar's tint, the
  left pane, tiles, cards...), and draws its own Light and Dark by hand.
- prose (later) maps them to its interface and keeps its page white.

Shared helpers: ``css`` (the page's style for a theme, or "system": a day and a night theme by the
system's light or dark mode), ``glass_amounts`` (how much of a theme's colour is painted over Liquid
Glass so its text stays readable: labapp glass.py), ``contrast`` and ``check`` (WCAG contrast rules,
for each app's own test of every theme), ``mix`` and ``readable`` (deriving colours that keep their
contrast), ``catalog`` (what the Settings gallery shows: labapp web/themes.js).

The RStudio favourites take their colours from the editor themes of the same names; CREDITS is the
section each app copies into its THIRD_PARTY_NOTICES.md.
"""
from __future__ import annotations

from .i18n import N_, _

# The suite's base colours, in this order in every theme
BASE = ("bg", "panel", "panel2", "text", "muted", "line", "accent", "accent_text", "focus", "sel",
        "warn", "ok", "danger", "hover", "pressed")

# The groups, in order; "own" is each app's own (Light, Dark, High contrast), shown under its name
GROUPS = ["own", "RStudio", "Crops", "Science"]
GROUP_TITLES = {"own": None, "RStudio": N_("RStudio favourites"), "Crops": N_("Crops"), "Science": N_("Science")}   # (shown through _())


def _t(id, name, group, dark, **c):
    assert tuple(c) == BASE, id
    return {"id": id, "name": name, "group": group, "dark": dark, "colors": c}


# (The colours are mosaic's, as it has had them since 11-2026: an app adopting this list looks as it did.)
THEMES = [
    # The app's own
    _t("light", N_("Light"), "own", False,
       bg="#f1f1ee", panel="#ffffff", panel2="#f7f7f5", text="#1b1b19", muted="#55554f", line="#d6d6d0",
       accent="#0b5fcc", accent_text="#ffffff", focus="#0b5fcc", sel="#0a63d6", warn="#8a4b00",
       ok="#1f6d2c", danger="#b3261e", hover="#ececea", pressed="#dbe7fa"),
    _t("dark", N_("Dark"), "own", True,
       bg="#1d1e20", panel="#26272a", panel2="#2d2e31", text="#ececea", muted="#b4b4ae", line="#43444a",
       accent="#5b9dff", accent_text="#0b0c0e", focus="#8fbaff", sel="#3d86e8", warn="#ffbf66",
       ok="#7fd18b", danger="#ff8a80", hover="#34353a", pressed="#23344f"),
    _t("contrast", N_("High contrast"), "own", True,
       bg="#000000", panel="#000000", panel2="#000000", text="#ffffff", muted="#ffffff", line="#ffffff",
       accent="#ffd400", accent_text="#000000", focus="#ffd400", sel="#d4007f", warn="#ffd400",
       ok="#7dff8a", danger="#ff7070", hover="#333333", pressed="#4a4100"),

    # RStudio favourites, light
    _t("textmate", "Textmate", "RStudio", False,
       bg="#eef0f2", panel="#ffffff", panel2="#f5f6f7", text="#000000", muted="#4c5a66", line="#d3d7db",
       accent="#0000cd", accent_text="#ffffff", focus="#0000cd", sel="#0a63d6", warn="#8a4b00",
       ok="#036a07", danger="#b3261e", hover="#eceef0", pressed="#dde3fb"),
    _t("tomorrow", "Tomorrow", "RStudio", False,
       bg="#efefef", panel="#ffffff", panel2="#f6f6f6", text="#4d4d4c", muted="#686a66", line="#d6d6d6",
       accent="#4271ae", accent_text="#ffffff", focus="#8959a8", sel="#4271ae", warn="#9a5a00",
       ok="#5a7000", danger="#c82829", hover="#efefef", pressed="#dfe7f2"),
    _t("solarized-light", "Solarized Light", "RStudio", False,   # i18n-ignore (the editor theme\'s own name)
       bg="#eee8d5", panel="#fdf6e3", panel2="#f6f0dc", text="#073642", muted="#4f646b", line="#ddd6c1",
       accent="#1f6fae", accent_text="#fdf6e3", focus="#6c71c4", sel="#2482c5", warn="#7e5f00",
       ok="#5c6a00", danger="#c42b28", hover="#f2ebd6", pressed="#e4e4d9"),
    _t("dawn", "Dawn", "RStudio", False,
       bg="#ebe9eb", panel="#f9f9f9", panel2="#f2f1f2", text="#080808", muted="#5a525f", line="#d9d6d9",
       accent="#794938", accent_text="#ffffff", focus="#691c97", sel="#794938", warn="#8a4b00",
       ok="#0b6125", danger="#811f24", hover="#efedef", pressed="#eddfd9"),
    _t("xcode", "Xcode", "RStudio", False,
       bg="#ececec", panel="#ffffff", panel2="#f5f5f5", text="#000000", muted="#5c5c5c", line="#d5d5d5",
       accent="#c800a4", accent_text="#ffffff", focus="#3a00dc", sel="#3a00dc", warn="#8a4b00",
       ok="#007a00", danger="#d00002", hover="#eeeeee", pressed="#f3dcef"),

    # RStudio favourites, dark
    _t("tomorrow-night", "Tomorrow Night", "RStudio", True,   # i18n-ignore (the editor theme\'s own name)
       bg="#17181a", panel="#1d1f21", panel2="#282a2e", text="#c5c8c6", muted="#a0a3a1", line="#373b41",
       accent="#81a2be", accent_text="#1d1f21", focus="#b294bb", sel="#628ab3", warn="#f0c674",
       ok="#b5bd68", danger="#d97a7a", hover="#282a2e", pressed="#2f3b48"),
    _t("solarized-dark", "Solarized Dark", "RStudio", True,   # i18n-ignore (the editor theme\'s own name)
       bg="#00212b", panel="#002b36", panel2="#073642", text="#d5d9d4", muted="#9fadad", line="#164552",
       accent="#268bd2", accent_text="#001b23", focus="#6c71c4", sel="#368ccd", warn="#c9a227",
       ok="#a3b200", danger="#ec6a67", hover="#073642", pressed="#0b4256"),
    _t("monokai", "Monokai", "RStudio", True,
       bg="#1e1f1c", panel="#272822", panel2="#3e3d32", text="#f8f8f2", muted="#b4ae94", line="#49483e",
       accent="#f92672", accent_text="#000000", focus="#66d9ef", sel="#f0407e", warn="#e6db74",
       ok="#a6e22e", danger="#ff6b9d", hover="#3e3d32", pressed="#4a3340"),
    _t("dracula", "Dracula", "RStudio", True,
       bg="#21222c", panel="#282a36", panel2="#343746", text="#f8f8f2", muted="#b4bad8", line="#44475a",
       accent="#bd93f9", accent_text="#21222c", focus="#ff79c6", sel="#9d6ce8", warn="#ffb86c",
       ok="#50fa7b", danger="#ff6e6e", hover="#343746", pressed="#44406a"),
    _t("cobalt", "Cobalt", "RStudio", True,
       bg="#001a33", panel="#002240", panel2="#00305a", text="#ffffff", muted="#a8c5e0", line="#0b3e6b",
       accent="#ff9d00", accent_text="#002240", focus="#ffdd00", sel="#dc7d00", warn="#ffdd00",
       ok="#3ad900", danger="#ff7d9d", hover="#00305a", pressed="#003f75"),
    _t("material", "Material", "RStudio", True,
       bg="#1e272c", panel="#263238", panel2="#2e3c43", text="#eeffff", muted="#b0bec5", line="#37474f",
       accent="#80cbc4", accent_text="#1e272c", focus="#c792ea", sel="#3f9a92", warn="#ffcb6b",
       ok="#c3e88d", danger="#ff6f87", hover="#2e3c43", pressed="#30474d"),
    _t("twilight", "Twilight", "RStudio", True,
       bg="#121212", panel="#1a1a1a", panel2="#242424", text="#f8f8f8", muted="#b0aab1", line="#363636",
       accent="#cda869", accent_text="#141414", focus="#7587a6", sel="#a8814a", warn="#cda869",
       ok="#a2b06e", danger="#e0805f", hover="#242424", pressed="#3a3226"),

    # Originals: crops
    _t("pistachio", N_("Pistachio"), "Crops", False,
       bg="#e8eed8", panel="#fbfaf2", panel2="#f2f5e6", text="#25331b", muted="#4f5f3c", line="#cfdbb6",
       accent="#4f7a2e", accent_text="#ffffff", focus="#8b4a6b", sel="#4f7a2e", warn="#855700",
       ok="#33702a", danger="#a3343b", hover="#eef3e2", pressed="#dcebc9"),
    _t("walnut", N_("Walnut"), "Crops", True,
       bg="#2a1d14", panel="#3a2a1e", panel2="#46332a", text="#f3e6d3", muted="#cdb89e", line="#5a4231",
       accent="#d9a066", accent_text="#2a1d14", focus="#e8c39e", sel="#b5793f", warn="#e8b04b",
       ok="#b1cc85", danger="#f08a72", hover="#46332a", pressed="#5a4231"),
    _t("alfalfa", N_("Alfalfa"), "Crops", False,
       bg="#ebe5f4", panel="#fbf9fd", panel2="#f3eff9", text="#2b2140", muted="#584c70", line="#d8cee8",
       accent="#6b3fa0", accent_text="#ffffff", focus="#3f7f3a", sel="#6b3fa0", warn="#855700",
       ok="#3a7535", danger="#a3343b", hover="#f0ebf8", pressed="#e4d8f5"),

    # Originals: science
    _t("lab-notebook", N_("Lab notebook"), "Science", False,
       bg="#efeadb", panel="#fdfcf6", panel2="#f7f4ea", text="#14235a", muted="#435189", line="#c9d3ea",
       accent="#1b3fa0", accent_text="#ffffff", focus="#c0392b", sel="#1b3fa0", warn="#855700",
       ok="#2e6b30", danger="#b03224", hover="#f3f0e5", pressed="#dfe6f7"),
    _t("blueprint", N_("Blueprint"), "Science", True,
       bg="#12335f", panel="#163c6f", panel2="#1b477f", text="#ffffff", muted="#d5e4f7", line="#5c8fd0",
       accent="#ffffff", accent_text="#1d4f91", focus="#ffe066", sel="#e8590c", warn="#ffe066",
       ok="#c3f7d3", danger="#ffc9c9", hover="#22528f", pressed="#2a5c9c"),
    _t("chalkboard", N_("Chalkboard"), "Science", True,
       bg="#26302b", panel="#2f3b35", panel2="#36443d", text="#f2f2ea", muted="#c3cbc0", line="#4a5a51",
       accent="#f7e27c", accent_text="#26302b", focus="#9fd6f5", sel="#b39023", warn="#f7e27c",
       ok="#b5e3a1", danger="#f4a3a3", hover="#36443d", pressed="#4a5a51"),
    _t("terminal", N_("Terminal"), "Science", True,
       bg="#000000", panel="#0b0f0b", panel2="#101810", text="#33ff66", muted="#2fd65a", line="#145c2a",
       accent="#33ff66", accent_text="#000000", focus="#ffcc00", sel="#22a03a", warn="#ffcc00",
       ok="#33ff66", danger="#ff5c5c", hover="#0d1f12", pressed="#0f3d1c"),
]
BY_ID = {t["id"]: t for t in THEMES}
IDS = [t["id"] for t in THEMES]


def themes(own_group: str = "own", extras: dict | None = None, colors=None) -> list[dict]:
    """The themes as an app has them: the "own" group named after the app (own_group), each
    theme's colours the base ones plus the app's extra slots (extras: {theme id: {slot: colour}},
    every theme with the same slots), or the app's own colours (colors(theme) -> dict, given the
    shared theme, for an app that maps the base colours to its own variables). New dicts each time."""
    out = []
    for t in THEMES:
        c = dict(colors(t)) if colors else dict(t["colors"])
        if extras is not None:
            c.update(extras[t["id"]])
        out.append({"id": t["id"], "name": t["name"], "group": own_group if t["group"] == "own" else t["group"],
                    "dark": t["dark"], "colors": c})
    return out


def groups(own_group: str = "own") -> list[str]:
    return [own_group if g == "own" else g for g in GROUPS]


def catalog(app_themes: list[dict], keys=None) -> list[dict]:
    """The themes for the Settings gallery (labapp web/themes.js): id, name (in the language in use:
    the names of the editor themes they follow stay as they are), group, dark, colours (all of them,
    or only keys)."""
    return [{"id": t["id"], "name": _(t["name"]), "group": t["group"], "dark": t["dark"],
             "colors": dict(t["colors"]) if keys is None else {k: t["colors"][k] for k in keys}} for t in app_themes]


# Liquid Glass ---------------------------------------------------------------------------------
# How much of a theme's own colour is painted over the glass at each level (0-1), light and dark
# themes; a theme whose text needs more to stay readable over anything behind the window gets more
# (glass_amounts). Dark themes' chrome is a shade darker on glass (GLASS_SHADE), as the Mac's dark
# glass is; grey text on glass is taken part of the way to the text colour (GLASS_MUTED).
GLASS_LEVELS = {False: {"subtle": 0.85, "standard": 0.62, "clear": 0.40, "pop": 0.88},
                True: {"subtle": 0.88, "standard": 0.70, "clear": 0.56, "pop": 0.88}}
GLASS_SHADE = 0.7
GLASS_MUTED = 0.45


def glass_shade(dark: bool) -> float:
    return GLASS_SHADE if dark else 1.0


def glass_inks(text: str, muted: str) -> list:
    """The text colours on glass: the text, and the grey text taken part of the way to it."""
    from . import glass
    return [text, glass.mix(muted, text, GLASS_MUTED)]


def glass_panels(colours: list[str], dark: bool) -> list:
    """Chrome colours as they are on glass (a shade darker in a dark theme)."""
    from . import glass
    return [glass.mix(c, "#000000", glass_shade(dark)) for c in colours]


def glass_amounts(dark: bool, inks: list, chrome: list, pop: list, solid: bool = False, levels: dict | None = None) -> dict:
    """{level: amount (0-1)}: the level's own, or more where the text (inks: glass_inks) needs it to
    keep 4.5:1 over the worst the glass shows (glass.py WORST) on the chrome (chrome: glass_panels);
    pop-ups ("pop") on their own colours (pop) also over a white or black page. solid: always 1
    (High contrast). levels: an app's own amounts for this theme's lightness in place of
    GLASS_LEVELS' ({name: amount}; a name starting "pop" is a pop-up's, e.g. prose's "pop-clear")."""
    from . import glass
    own = GLASS_LEVELS[dark] if levels is None else levels
    if solid:
        return {k: 1.0 for k in own}
    look = "dark" if dark else "light"
    backs = [glass.WORST[(m, look)] for m in ("glass", "vibrancy")]

    def least(panels, backdrops):
        for i in range(101):
            a = i / 100
            if all(glass.contrast(ink, glass.mix(p, (b,) * 3, a)) >= 4.5 for ink in inks for p in panels for b in backdrops):
                return a
        return 1.0
    on_chrome = least(chrome, backs)
    on_pop = least(pop, backs + [0, 255])
    return {k: max(v, on_pop if k.startswith("pop") else on_chrome) for k, v in own.items()}


def glass_css(dark: bool, amounts: dict) -> str:
    """The --glass-* variables for a theme's block: amounts per level, the shade and the grey text's share."""
    out = "; ".join(f"--glass-{k}: {round(v * 100)}%" for k, v in amounts.items())
    return f"{out}; --glass-shade: {round(glass_shade(dark) * 100)}%; --glass-muted: {round(GLASS_MUTED * 100)}%"


# The page's style -----------------------------------------------------------------------------

def block(colors: dict, varmap: dict, dark: bool, glass: dict | None = None) -> str:
    """One theme's declarations: each colour as its CSS variable (varmap: slot -> "--name"), the
    form controls' colour scheme, and the glass amounts."""
    body = "; ".join(f"{varmap[k]}: {v}" for k, v in colors.items() if k in varmap)
    out = f"{body}; color-scheme: {'dark' if dark else 'light'}"
    return f"{out}; {glass_css(dark, glass)}" if glass is not None else out


def css(theme: str, day: str, night: str, block_of, fallback: str = "light", more_contrast: str = "") -> str:
    """The page's style for a theme id, or "system" (day by day, night in the system's dark mode).
    block_of(id) gives a theme's declarations (block()); an unknown id is the fallback theme.
    more_contrast: declarations for the system's Increase Contrast (prefers-contrast: more)."""
    def one(i, default):
        return block_of(i if i in BY_ID else default)
    if theme == "system":
        out = f":root {{ {one(day, fallback)} }}\n@media (prefers-color-scheme: dark) {{ :root {{ {one(night, 'dark')} }} }}"
    else:
        out = f":root {{ {one(theme, fallback)} }}"
    if more_contrast:
        out += f"\n@media (prefers-contrast: more) {{ :root {{ {more_contrast} }} }}"
    return out


def resolved(theme: str, day: str, night: str, system_dark: bool) -> str:
    """The theme id in use: the chosen one, or the day or night theme under Match the system."""
    if theme == "system":
        t = night if system_dark else day
        return t if t in BY_ID else ("dark" if system_dark else "light")
    return theme if theme in BY_ID else "light"


# Contrast (WCAG 2) ------------------------------------------------------------------------------

def _rgb(colour) -> tuple:
    if isinstance(colour, str):
        h = colour.lstrip("#")
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(colour[:3])


def luminance(colour) -> float:
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(c) for c in _rgb(colour))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def check(theme: dict, rules) -> list[str]:
    """The contrast rules a theme breaks, as readable lines (empty if none). rules: (foreground,
    background, minimum ratio), each a slot of the theme's colours or a colour ("#ffffff")."""
    c = theme["colors"]
    bad = []
    for fg, bg, need in rules:
        a, b = c.get(fg, fg), c.get(bg, bg)
        r = contrast(a, b)
        if r < need:
            bad.append(f"{theme['id']}: {fg} {a} on {bg} {b} is {r:.2f}:1, needs {need}:1")
    return bad


# Deriving colours -------------------------------------------------------------------------------

def hex_of(rgb) -> str:
    return "#" + "".join(f"{max(0, min(255, round(v))):02x}" for v in rgb[:3])


def mix(a: str, b: str, amount: float) -> str:
    """a with this much (0-1) of b, as a #rrggbb colour (CSS color-mix(in srgb, b amount, a))."""
    x, y = _rgb(a), _rgb(b)
    return hex_of(tuple(p + (q - p) * amount for p, q in zip(x, y)))


def ink(colour: str, light: str = "#ffffff", dark: str = "#000000", need: float = 4.5) -> str:
    """The text (or mark) colour on a colour: light where it reads at need:1, else dark where that
    does, else whichever of black and white reads best (one of them always reaches 4.5:1)."""
    lc, dc = contrast(light, colour), contrast(dark, colour)
    if lc >= need:
        return light
    if dc >= need:
        return dark
    return "#ffffff" if contrast("#ffffff", colour) >= contrast("#000000", colour) else "#000000"


def readable(fg: str, backs, need: float = 4.5, toward: str | None = None) -> str:
    """fg as it is if it reads at need:1 on every one of backs, else taken step by step toward
    toward (by default black or white, whichever reads better) until it does."""
    backs = [backs] if isinstance(backs, str) else list(backs)
    if toward is None:
        toward = "#000000" if sum(luminance(b) for b in backs) / len(backs) > 0.18 else "#ffffff"
    for i in range(21):
        c = mix(fg, toward, i / 20)
        if all(contrast(c, b) >= need for b in backs):
            return c
    return toward


CREDITS = """## Interface themes after code-editor themes

Twelve of the interface themes ("RStudio favourites") take their colours, and their names, from
code-editor themes of the same names, as RStudio ships them. Only colour values were taken, applied
to the app's own interface; no theme files are included. Thanks to their authors:

- **Textmate** and **Dawn:** themes of the TextMate editor
- **Tomorrow** and **Tomorrow Night:** Chris Kempson
- **Solarized Light** and **Solarized Dark:** Ethan Schoonover
- **Xcode:** Apple's Xcode editor
- **Monokai:** Wimer Hazenberg
- **Dracula:** Zeno Rocha and the Dracula Theme contributors
- **Cobalt:** Jacob Rus
- **Material:** Mattia Astorino
- **Twilight:** Michael Sheets
"""
