"""Smoke test: drawing the sample campus writes a PNG."""

from src.campus_evac.environment import draw_campus, load_campus


def test_draw_campus_saves_png(tmp_path):
    out = tmp_path / "campus_map.png"
    fig, ax = draw_campus(load_campus(), save_path=out, show=False)
    assert out.is_file()
    assert out.stat().st_size > 0
    assert ax is not None
    assert fig is not None
