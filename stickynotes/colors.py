"""Pure colour helpers (no Tk dependency)."""


def normalize_hex(value):
    """'#f90', 'f90', '#FF9900' -> '#FF9900'. Raises ValueError if invalid."""
    v = str(value).strip().lstrip("#")
    if len(v) == 3:
        v = "".join(c * 2 for c in v)
    if len(v) != 6 or any(c not in "0123456789abcdefABCDEF" for c in v):
        raise ValueError("Invalid colour: %r" % (value,))
    return "#" + v.upper()


def hex_to_rgb(hex_color):
    h = normalize_hex(hex_color)
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def rgb_to_hex(r, g, b):
    return "#%02X%02X%02X" % (int(r), int(g), int(b))


def luminance(hex_color):
    """WCAG relative luminance, 0..1."""
    r, g, b = (c / 255.0 for c in hex_to_rgb(hex_color))

    def lin(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def text_on(hex_color):
    """Readable text colour (dark or white) for a given background."""
    return "#FFFFFF" if luminance(hex_color) < 0.35 else "#202020"


def shade(hex_color, factor):
    """Lighten (factor > 0, towards white) or darken (factor < 0, towards black)."""
    r, g, b = hex_to_rgb(hex_color)
    f = max(-1.0, min(1.0, factor))
    if f >= 0:
        def mix(c):
            return round(c + (255 - c) * f)
    else:
        def mix(c):
            return round(c * (1 + f))
    return rgb_to_hex(mix(r), mix(g), mix(b))
