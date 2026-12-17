import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "desktop"))
import widget_logic as w  # noqa: E402

SW, SH = 1920, 1080


def test_default_icon_pos_is_bottom_right():
    assert w.default_icon_pos(SW, SH) == (SW - 64 - 24, SH - 64 - 24)


def test_clamp_keeps_window_on_screen():
    assert w.clamp(5000, 5000, 64, 64, SW, SH) == (1856, 1016)
    assert w.clamp(-50, -50, 64, 64, SW, SH) == (0, 0)
    assert w.clamp(100, 200, 64, 64, SW, SH) == (100, 200)


def test_box_opens_left_of_icon_near_right_edge():
    ix, iy = w.default_icon_pos(SW, SH)
    x, y = w.box_pos(ix, iy, SW, SH)
    assert x + w.BOX_W <= SW and y + w.BOX_H <= SH
    assert x + w.BOX_W <= ix  # beside the icon, not on top of it


def test_box_opens_right_of_icon_near_left_edge_and_stays_below_top():
    x, y = w.box_pos(10, 10, SW, SH)
    assert x >= 10 + w.ICON
    assert y >= 0


def test_box_fits_small_screen():
    x, y = w.box_pos(300, 300, 800, 480)
    assert x >= 0 and y >= 0


def test_is_drag_threshold():
    assert not w.is_drag(3, 0)
    assert w.is_drag(3, 3)
    assert w.is_drag(-5, 0)


def test_load_pos_missing_or_corrupt_file_gives_default(tmp_path):
    assert w.load_pos(tmp_path / "none.json", SW, SH) == w.default_icon_pos(SW, SH)
    bad = tmp_path / "bad.json"
    bad.write_text("{bad json")
    assert w.load_pos(bad, SW, SH) == w.default_icon_pos(SW, SH)
    weird = tmp_path / "weird.json"
    weird.write_text('{"x": "a", "y": null}')
    assert w.load_pos(weird, SW, SH) == w.default_icon_pos(SW, SH)


def test_save_then_load_round_trips_and_clamps(tmp_path):
    p = tmp_path / "sub" / "widget.json"
    w.save_pos(p, 300, 400)
    assert w.load_pos(p, SW, SH) == (300, 400)
    w.save_pos(p, 3000, 3000)  # e.g. saved on a bigger monitor
    assert w.load_pos(p, SW, SH) == (SW - 64, SH - 64)
