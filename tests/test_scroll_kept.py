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
        self.assertIn('const scroll = window.scrollY, inner = keepScrolls(), picker = ', APP)
        self.assertIn('if (!newView) inner();', APP)
        self.assertIn('function keepScrolls() {', APP)

    def test_the_wheel_scrolls_the_page_over_a_3d_view(self):
        self.assertIn("const v = e.target.closest?.('.opv-3d-view, [data-gp3d-host], [data-ge3d-host]');", APP)
        self.assertIn("if (!v || !main.contains(v) || e.ctrlKey || v.matches(':focus-visible')) return;", APP)
        self.assertIn('}, {capture: true, passive: true});', APP)

    def test_the_picker_hands_the_wheel_on_to_the_page(self):
        self.assertNotIn('.w3e-picker-body { max-height: calc(100vh - var(--bar-h, 0px) - 2rem); overflow: auto; overscroll-behavior: contain;', CSS)

    def test_the_picker_is_kept_not_drawn_again(self):
        # 1.52.0, pxapxo: "scrolling through the images list of items glitches, it teleports back up". Chrome's scroll
        # anchoring pulled the list up by a row as it scrolled, and each try-on replaced every tile. The list has no
        # anchoring, the drawing patches the picker in place (morph, keepPicker) and the tiles keep their order.
        self.assertIn('overflow-anchor: none', CSS.split('.w3e-picker-body { max-height: calc(100vh', 1)[1].split('}', 1)[0])
        self.assertIn('function morph(a, b) {', APP)
        self.assertIn('function keepPicker(newView) {', APP)
        self.assertIn('const kept = picker ? picker() : false;', APP)
        self.assertIn('data-key="${esc(x.model)}"', APP)
        self.assertIn("W3E.order = {key: listKey, at: new Map(tiles.map((k, i) => [k.x.model, i]))};", APP)


if __name__ == '__main__':
    unittest.main()
