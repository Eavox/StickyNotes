"""Window placement and hit-testing maths (pure functions, no Tk dependency)."""
from .constants import DEFAULT_H, DEFAULT_W, EDGE_PX, MIN_H, MIN_W


def _parse_pos(pos):
    """[x, y, w, h] (or legacy [x, y]) -> (x, y, w, h), or None if unusable."""
    try:
        if isinstance(pos, (list, tuple)) and len(pos) == 4:
            x, y, w, h = (int(v) for v in pos)
            return x, y, max(w, MIN_W), max(h, MIN_H)
        if isinstance(pos, (list, tuple)) and len(pos) == 2:
            return int(pos[0]), int(pos[1]), DEFAULT_W, DEFAULT_H
    except (TypeError, ValueError):
        pass
    return None


def restored_geometry(pos, vroot, n=0):
    """(width, height, x, y) to restore; cascades if the saved box is off-screen."""
    vx, vy, vw, vh = vroot
    cascade = (DEFAULT_W, DEFAULT_H, vx + 150 + 36 * n, vy + 100 + 36 * n)
    parsed = _parse_pos(pos)
    if parsed is None:
        return cascade
    x, y, w, h = parsed
    if x + w <= vx or y + h <= vy or x >= vx + vw or y >= vy + vh:
        return cascade
    return (w, h, x, y)


def pos_on_any_monitor(pos, monitors):
    """True if the saved rectangle overlaps at least one current monitor."""
    parsed = _parse_pos(pos)
    if parsed is None:
        return False
    x, y, w, h = parsed
    return any(x < m[0] + m[2] and y < m[1] + m[3] and x + w > m[0] and y + h > m[1]
               for m in monitors)


def placement_near(parent_rect, monitors, n=0, size=(DEFAULT_W, DEFAULT_H)):
    """(w, h, x, y) for a new note: same monitor as the source window, right next
    to it (bottom-right preferred, then the other corners, else clamped on screen)."""
    if not monitors:
        monitors = [(0, 0, 1920, 1080)]
    px, py, pw, ph = (int(v) for v in parent_rect)
    w, h = size
    cx, cy = px + pw // 2, py + ph // 2
    mon = next((m for m in monitors
                if m[0] <= cx < m[0] + m[2] and m[1] <= cy < m[1] + m[3]), None)
    if mon is None:
        def dist(m):
            dx = max(m[0] - cx, 0, cx - (m[0] + m[2]))
            dy = max(m[1] - cy, 0, cy - (m[1] + m[3]))
            return dx * dx + dy * dy
        mon = min(monitors, key=dist)
    mx, my, mw, mh = mon
    off = 32 + 24 * int(n)
    candidates = [(px + off, py + off), (px - w - off, py + off),
                  (px + off, py - h - off), (px - w - off, py - h - off)]
    for x, y in candidates:
        if mx <= x and my <= y and x + w <= mx + mw and y + h <= my + mh:
            return (w, h, x, y)
    x, y = candidates[0]
    x = min(max(x, mx), max(mx, mx + mw - w))
    y = min(max(y, my), max(my, my + mh - h))
    return (w, h, x, y)


def edge_flags_at(relx, rely, width, height):
    """Borders touched ('left', 'right', 'top', 'bottom') at a window-relative point."""
    if not (0 <= relx < width and 0 <= rely < height):
        return ()
    flags = []
    if relx < EDGE_PX:
        flags.append("left")
    if relx >= width - EDGE_PX:
        flags.append("right")
    if rely < EDGE_PX:
        flags.append("top")
    if rely >= height - EDGE_PX:
        flags.append("bottom")
    return tuple(flags)


def resized_geometry(flags, dx, dy, x, y, w, h):
    """New (w, h, x, y) after dragging the given borders by (dx, dy)."""
    nw, nh, nx, ny = w, h, x, y
    if "right" in flags:
        nw = max(w + dx, MIN_W)
    if "left" in flags:
        nw = max(w - dx, MIN_W)
        nx = x + (w - nw)
    if "bottom" in flags:
        nh = max(h + dy, MIN_H)
    if "top" in flags:
        nh = max(h - dy, MIN_H)
        ny = y + (h - nh)
    return nw, nh, nx, ny
