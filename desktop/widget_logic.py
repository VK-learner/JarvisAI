"""Geometry and saved position for the JARVIS floating widget (no GTK here, so it is easy to test)."""
import json
from pathlib import Path

ICON = 64          # floating icon size (px)
BOX_W, BOX_H = 420, 600
DRAG_PX = 4        # move further than this while pressed = drag, not click
MARGIN = 24        # default gap from the screen edge
GAP = 12           # gap between icon and box


def default_icon_pos(screen_w: int, screen_h: int) -> tuple[int, int]:
    return screen_w - ICON - MARGIN, screen_h - ICON - MARGIN


def clamp(x: int, y: int, w: int, h: int, screen_w: int, screen_h: int) -> tuple[int, int]:
    return max(0, min(x, screen_w - w)), max(0, min(y, screen_h - h))


def box_pos(icon_x: int, icon_y: int, screen_w: int, screen_h: int) -> tuple[int, int]:
    """Place the chat box beside the icon: right of it if it fits, else left; bottoms aligned."""
    x = icon_x + ICON + GAP
    if x + BOX_W > screen_w:
        x = icon_x - GAP - BOX_W
    y = icon_y + ICON - BOX_H
    return clamp(x, y, BOX_W, BOX_H, screen_w, screen_h)


def is_drag(dx: float, dy: float) -> bool:
    return dx * dx + dy * dy > DRAG_PX * DRAG_PX


def load_pos(path: Path, screen_w: int, screen_h: int) -> tuple[int, int]:
    try:
        data = json.loads(Path(path).read_text())
        x, y = int(data["x"]), int(data["y"])
    except (OSError, ValueError, TypeError, KeyError):
        return default_icon_pos(screen_w, screen_h)
    return clamp(x, y, ICON, ICON, screen_w, screen_h)


def save_pos(path: Path, x: int, y: int) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"x": int(x), "y": int(y)}))
