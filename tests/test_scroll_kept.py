"""1.51.0, the owner on the demo: scrolling the Wardrobe pulled him back to the top. Every pick (and the automatic check
after it) draws the screen again, which put the clothes picker's own list back at its top, and the wheel over the
3D character zoomed it instead of scrolling the page. The page keeps each panel's scroll across a drawing, and the
wheel over a 3D view on the page scrolls it unless Ctrl is held or the view has keyboard focus. The headless check
(scrolling, a pick, the list and the page staying put) is in the release's scratch scripts; this guards the wiring."""
import pathlib
import unittest

APP = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'app.js').read_text(encoding='utf-8')
CSS = (pathlib.Path(__file__).resolve().parent.parent / 'ui' / 'styles.css').read_text(encoding='utf-8')


class ScrollKept(unittest.TestCase):
    def test_render_keeps_the_panels_scroll(self):
        self.assertIn('const scroll = window.scrollY, inner = keepScrolls();', APP)
        self.assertIn('if (!newView) inner();', APP)
        self.assertIn('function keepScrolls() {', APP)

    def test_the_wheel_scrolls_the_page_over_a_3d_view(self):
        self.assertIn("const v = e.target.closest?.('.opv-3d-view, [data-gp3d-host], [data-ge3d-host]');", APP)
        self.assertIn("if (!v || !main.contains(v) || e.ctrlKey || v.matches(':focus-visible')) return;", APP)
        self.assertIn('}, {capture: true, passive: true});', APP)

    def test_the_picker_hands_the_wheel_on_to_the_page(self):
        self.assertNotIn('.w3e-picker-body { max-height: calc(100vh - var(--bar-h, 0px) - 2rem); overflow: auto; overscroll-behavior: contain;', CSS)


if __name__ == '__main__':
    unittest.main()
