"""Shared constants: palette, sizes and formatting tables."""
import re

PRESETS = [
    ("Yellow", "#EAB308"),
    ("Green", "#7FB539"),
    ("Pink", "#EF7FB0"),
    ("Purple", "#A58BD4"),
    ("Blue", "#57B6D9"),
]
DEFAULT_COLOR = PRESETS[0][1]
DEFAULT_CUSTOM = "#F97316"  # first colour offered by the free colour picker

BODY_BG = "#3C3C3C"    # the note body is always dark grey
BODY_FG = "#F2F2F2"
BAR_BG = "#333333"     # formatting bar, one shade below the body
MENU_BG = "#3C3C3C"
LIST_BG = "#2E2E2E"
PANE_BG = "#303030"
HOVER_BG = "#4A4A4A"
LINK_FG = "#7DC4FF"

HEADER_H = 46
THIN_H = 8
DEFAULT_W, DEFAULT_H = 330, 420
MIN_W, MIN_H = 240, 280
CORNER = 16     # rounded-corner diameter in pixels (Windows)
EDGE_PX = 10    # width of the resize hot-zone along the window borders

# Tk button look: flat, no focus ring (the ring shows as a thin border on Linux)
FLAT_BUTTON = {"relief": "flat", "bd": 0, "highlightthickness": 0, "takefocus": 0}

IMG_ICON_W, IMG_ICON_H = 16, 12
IMG_BUTTON_W, IMG_BUTTON_H = 34, 25
FORMAT_BTN_PADY = 5
IMAGE_MAX_SIZE = (280, 400)

PALETTE = [
    "#F8F9FA", "#E9ECEF", "#DEE2E6", "#ADB5BD", "#6C757D", "#343A40", "#212529", "#000000",
    "#FECACA", "#FCA5A5", "#F87171", "#EF4444", "#DC2626", "#B91C1C", "#991B1B", "#7F1D1D",
    "#FED7AA", "#FDBA74", "#FB923C", "#F97316", "#EA580C", "#C2410C", "#9A3412", "#7C2D12",
    "#FEF08A", "#FDE047", "#FACC15", "#EAB308", "#CA8A04", "#A16207", "#854D0E", "#713F12",
    "#BBF7D0", "#86EFAC", "#4ADE80", "#22C55E", "#16A34A", "#15803D", "#166534", "#14532D",
    "#BFDBFE", "#93C5FD", "#60A5FA", "#3B82F6", "#2563EB", "#1D4ED8", "#1E40AF", "#1E3A8A",
    "#DDD6FE", "#C4B5FD", "#A78BFA", "#8B5CF6", "#7C3AED", "#6D28D9", "#5B21B6", "#4C1D95",
    "#FBCFE8", "#F9A8D4", "#F472B6", "#EC4899", "#DB2777", "#BE185D", "#9D174D", "#831843",
    "#A5F3FC", "#67E8F9", "#22D3EE", "#06B6D4", "#0891B2", "#0E7490", "#155E75", "#164E63",
]
RAINBOW = ["#EF4444", "#F97316", "#EAB308", "#22C55E", "#3B82F6", "#8B5CF6"]

URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"']+")

# Bold / italic / underline are combined into one font per bit mask (1..7):
# separate Tk tags would override each other instead of stacking.
FORMAT_BITS = {"b": 1, "i": 2, "u": 4}
FMT_TAGS = tuple("fmt%d" % m for m in range(1, 8))
FORMAT_TAGS = ("s",) + FMT_TAGS  # tags serialised in the JSON file

# (label, key, font styles) of the bottom formatting bar.
FORMAT_TOOL_DEFS = [
    ("B", "b", ("bold",)),
    ("I", "i", ("italic",)),
    ("U", "u", ("underline",)),
    ("ab", "s", ("overstrike",)),
    ("☰", "list", ()),
    ("img", "img", ()),
]
