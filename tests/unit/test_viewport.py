"""Mouse mapping tests independent of Tk, GUI events and monitor scaling."""

import pytest

from formflow.calibration.viewport import ViewportTransform, fit_zoom


SIZE = (2480, 3508)


def test_initial_fit_waits_for_real_canvas_dimensions() -> None:
    assert fit_zoom(SIZE, (1, 1)) is None
    assert fit_zoom(SIZE, (900, 701)) == pytest.approx(669 / 3508)
    assert fit_zoom(SIZE, (652, 1700)) == 0.25


def test_half_scale_reverse_drag_with_centering_and_scroll() -> None:
    view = ViewportTransform(SIZE, (1240, 1754), offset=(42, 30), scroll=(120, 110))
    assert view.selection((422, 320), (122, 220)) == (400, 600, 1000, 800)
    assert view.to_display((400, 600)) == (122, 220)
    assert view.selection((122, 320), (422, 220)) == (400, 600, 1000, 800)


@pytest.mark.parametrize("display", [SIZE, (1240, 1754), (1583, 2239), (3720, 5262)])
def test_display_round_trip_with_independently_rounded_image_dimensions(display) -> None:
    view = ViewportTransform(SIZE, display)
    assert view.selection((0, 0), display) == (0, 0, *SIZE)
    for point in [(0, 0), (421, 633), (1199, 3253), SIZE]:
        displayed = view.to_display(point)
        assert view.to_canonical(displayed) == point
        mouse = tuple(round(v) for v in displayed)
        recovered = view.to_canonical(mouse)
        tolerance = 0 if display == SIZE else 1
        assert max(abs(a - b) for a, b in zip(point, recovered, strict=True)) <= tolerance


def test_outside_and_collapsed_selections_are_rejected_without_clipping() -> None:
    view = ViewportTransform((100, 100), (400, 400), offset=(5, 6))
    for point in [(4, 6), (406, 7), (7, 5), (5, 407), (float("nan"), 6)]:
        with pytest.raises(ValueError):
            view.selection(point, (20, 20))
    with pytest.raises(ValueError, match="nonempty"):
        view.selection((5, 6), (6, 7))
    with pytest.raises(ValueError, match="outside"):
        view.to_display((-1, 0))


@pytest.mark.parametrize("size", [(1, 0), (-1, 2), (True, 1), (12.5, 23)])
def test_invalid_sizes_are_rejected(size) -> None:
    with pytest.raises(ValueError):
        ViewportTransform(SIZE, size)
    with pytest.raises(ValueError):
        ViewportTransform(size, SIZE)
