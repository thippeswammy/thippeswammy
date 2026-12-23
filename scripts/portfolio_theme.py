"""Shared design system & 4 theme presets mirrored from thippeswammy.github.io.

Exact token parity with:
  - thippeswammy.github.io/assets/css/tokens.css
  - thippeswammy.github.io/assets/js/fx.js
  - thippeswammy.github.io/data/portfolio.json (appearance.defaultTheme)

Themes supported: amber (default), rose, emerald, indigo.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORTFOLIO_JSON = ROOT.parent / "thippeswammy.github.io" / "data" / "portfolio.json"

# Exact 4 portfolio theme variations from thippeswammy.github.io/assets/js/fx.js
ACCENT_PRESETS: dict[str, dict[str, object]] = {
    "amber": {
        "primary": "#f59e0b",
        "secondary": "#fb7185",
        "tertiary": "#f97316",
        "primary_light": "#d97706",
        "secondary_light": "#e11d48",
        "tertiary_light": "#ea580c",
        "rgb1": (245, 158, 11),
        "rgb2": (251, 113, 133),
        "rgb3": (249, 115, 22),
        "pill_hi": "#fcd34d",
        "pill_hi_rgb": (252, 211, 77),
        "cta_hi_rgb": (253, 186, 116),
    },
    "rose": {
        "primary": "#f43f5e",
        "secondary": "#a78bfa",
        "tertiary": "#fb923c",
        "primary_light": "#e11d48",
        "secondary_light": "#7c3aed",
        "tertiary_light": "#ea580c",
        "rgb1": (244, 63, 94),
        "rgb2": (167, 139, 250),
        "rgb3": (251, 146, 60),
        "pill_hi": "#fda4af",
        "pill_hi_rgb": (253, 164, 175),
        "cta_hi_rgb": (196, 181, 253),
    },
    "emerald": {
        "primary": "#10b981",
        "secondary": "#22d3ee",
        "tertiary": "#84cc16",
        "primary_light": "#059669",
        "secondary_light": "#0891b2",
        "tertiary_light": "#65a30d",
        "rgb1": (16, 185, 129),
        "rgb2": (34, 211, 238),
        "rgb3": (132, 204, 22),
        "pill_hi": "#6ee7b7",
        "pill_hi_rgb": (110, 231, 183),
        "cta_hi_rgb": (103, 232, 249),
    },
    "indigo": {
        "primary": "#6366f1",
        "secondary": "#06b6d4",
        "tertiary": "#a855f7",
        "primary_light": "#4f46e5",
        "secondary_light": "#0891b2",
        "tertiary_light": "#9333ea",
        "rgb1": (99, 102, 241),
        "rgb2": (6, 182, 212),
        "rgb3": (168, 85, 247),
        "pill_hi": "#a5b4fc",
        "pill_hi_rgb": (165, 180, 252),
        "cta_hi_rgb": (103, 232, 249),
    },
}

THEME_ORDER = ("amber", "rose", "emerald", "indigo")


def resolve_default_theme(override: str | None = None) -> str:
    if override and override in ACCENT_PRESETS:
        return override
    if PORTFOLIO_JSON.exists():
        try:
            data = json.loads(PORTFOLIO_JSON.read_text(encoding="utf-8"))
            cand = (data.get("appearance") or {}).get("defaultTheme", "amber")
            if cand in ACCENT_PRESETS:
                return cand
        except Exception:
            pass
    return "amber"


def get_svg_palette(theme_name: str, mode: str) -> dict[str, str]:
    """Return exact dark/light SVG tokens combining tokens.css surfaces + active theme accents."""
    p = ACCENT_PRESETS[theme_name]
    if mode == "dark":
        return {
            "bg": "#06060f",          # --bg from tokens.css
            "bg2": "#0a0c1a",         # --bg-light from tokens.css
            "card": "#0b0e1e",        # --bg-card from tokens.css
            "border_hex": "#1a2038",  # ~rgba(255,255,255,0.085) on #0b0e1e
            "border_hi": "#2d3756",   # ~rgba(255,255,255,0.17) on #0b0e1e
            "text": "#f1f5f9",        # --text from tokens.css
            "text2": "#cbd5e1",
            "muted": "#94a3b8",       # --muted from tokens.css
            "dim": "#64748b",         # --dim from tokens.css
            "accent": str(p["primary"]),
            "accent2": str(p["secondary"]),
            "accent3": str(p["tertiary"]),
            "pill_bg": "#11162b",
            "pill_border": "#242e4d",
            "pill_text": "#e2e8f0",
            "tag_text": str(p["pill_hi"]),
            "dot": "#334155",
            "radius": "22",           # --r: 22px from tokens.css
        }
    return {
        "bg": "#fafbfd",
        "bg2": "#f1f4fa",
        "card": "#ffffff",
        "border_hex": "#e2e8f0",
        "border_hi": "#cbd5e1",
        "text": "#0f172a",
        "text2": "#334155",
        "muted": "#475569",
        "dim": "#64748b",
        "accent": str(p["primary_light"]),
        "accent2": str(p["secondary_light"]),
        "accent3": str(p["tertiary_light"]),
        "pill_bg": "#f8fafc",
        "pill_border": "#cbd5e1",
        "pill_text": "#1e293b",
        "tag_text": str(p["primary_light"]),
        "dot": "#cbd5e1",
        "radius": "22",
    }
