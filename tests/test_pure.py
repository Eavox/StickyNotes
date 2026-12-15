"""Tests of the pure helpers: colours, links, geometry, i18n."""
import unittest

from stickynotes import colors, constants, geometry, i18n, links


class TestColors(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(colors.normalize_hex("#f90"), "#FF9900")
        self.assertEqual(colors.normalize_hex("aabbcc"), "#AABBCC")
        for bad in ("#12", "red!", "", "#GGGGGG", None):
            with self.assertRaises(ValueError):
                colors.normalize_hex(bad)

    def test_contrast(self):
        self.assertEqual(colors.text_on("#FFFF00"), "#202020")
        self.assertEqual(colors.text_on("#1E3A8A"), "#FFFFFF")

    def test_rgb_roundtrip(self):
        self.assertEqual(colors.rgb_to_hex(*colors.hex_to_rgb("#3B82F6")), "#3B82F6")

    def test_shade(self):
        self.assertEqual(colors.shade("#000000", 0), "#000000")
        self.assertEqual(colors.shade("#000000", 1.0), "#FFFFFF")
        self.assertEqual(colors.shade("#FFFFFF", -1.0), "#000000")
        self.assertEqual(colors.shade("#808080", 0.5), "#C0C0C0")
        self.assertEqual(colors.shade("#808080", 9), "#FFFFFF")  # clamped

    def test_palette(self):
        self.assertEqual(len(constants.PALETTE), 72)
        self.assertEqual(len(constants.PRESETS), 5)
        for col in constants.PALETTE + [c for _n, c in constants.PRESETS] + constants.RAINBOW:
            self.assertEqual(colors.normalize_hex(col), col)


class TestLinks(unittest.TestCase):
    def test_find_links(self):
        text = "Go to https://example.com/path?q=1, then www.test.fr/x. End"
        self.assertEqual([u for _s, _e, u in links.find_links(text)],
                         ["https://example.com/path?q=1", "www.test.fr/x"])
        s, e, _ = links.find_links(text)[0]
        self.assertEqual(text[s:e], "https://example.com/path?q=1")

    def test_trim(self):
        self.assertEqual(links.trim_url("https://a.b/c_(d))"), "https://a.b/c_(d)")
        self.assertEqual(links.trim_url("https://a.b!?"), "https://a.b")
        self.assertEqual(links.find_links("http:// nothing"), [])

    def test_range_at(self):
        ranges = [(4, 20), (30, 41)]
        self.assertEqual(links.link_range_at(ranges, 4), (4, 20))
        self.assertEqual(links.link_range_at(ranges, 19), (4, 20))
        self.assertIsNone(links.link_range_at(ranges, 20))
        self.assertIsNone(links.link_range_at(ranges, 0))

    def test_normalize_url(self):
        self.assertEqual(links.normalize_url("www.x.org"), "https://www.x.org")
        self.assertEqual(links.normalize_url("http://x.org"), "http://x.org")


class TestGeometry(unittest.TestCase):
    VROOT = (0, 0, 1920, 1080)

    def test_restored_geometry(self):
        r = geometry.restored_geometry
        self.assertEqual(r([100, 80, 330, 420], self.VROOT), (330, 420, 100, 80))
        self.assertEqual(r([5000, 5000, 330, 420], self.VROOT), (330, 420, 150, 100))
        self.assertEqual(r(None, self.VROOT, 2), (330, 420, 222, 172))
        self.assertEqual(r([10, 10, 50, 50], self.VROOT), (240, 280, 10, 10))
        self.assertEqual(r("garbage", self.VROOT), (330, 420, 150, 100))
        self.assertEqual(r([10, 20], self.VROOT), (330, 420, 10, 20))  # legacy format
        self.assertEqual(r(["a", 1, 2, 3], self.VROOT), (330, 420, 150, 100))

    def test_placement_near(self):
        mons = [(0, 0, 1920, 1080), (1920, 0, 1920, 1080)]
        p = geometry.placement_near
        self.assertEqual(p((100, 100, 330, 420), mons), (330, 420, 132, 132))
        got = p((2000, 100, 330, 420), mons)
        self.assertEqual(got, (330, 420, 2032, 132))  # stays on monitor 2
        self.assertEqual(p((1700, 800, 330, 420), mons), (330, 420, 1338, 348))
        self.assertEqual(p((100, 100, 330, 420), mons, n=2), (330, 420, 180, 180))
        self.assertEqual(p((0, 0, 100, 100), []), (330, 420, 32, 32))  # no monitor info

    def test_placement_clamped_when_nothing_fits(self):
        w, h, x, y = geometry.placement_near((0, 0, 300, 300), [(0, 0, 400, 400)])
        self.assertTrue(x >= 0 and x + w >= 0 and y >= 0)

    def test_on_any_monitor(self):
        mons = [(0, 0, 1920, 1080), (1920, 0, 1920, 1080)]
        self.assertFalse(geometry.pos_on_any_monitor([5000, 0, 330, 420], mons))
        self.assertTrue(geometry.pos_on_any_monitor([2000, 0, 330, 420], mons))
        self.assertFalse(geometry.pos_on_any_monitor(None, mons))

    def test_edge_flags(self):
        e = geometry.edge_flags_at
        self.assertEqual(set(e(3, 3, 330, 420)), {"left", "top"})
        self.assertEqual(set(e(328, 418, 330, 420)), {"right", "bottom"})
        self.assertEqual(e(165, 210, 330, 420), ())
        self.assertEqual(e(-5, 100, 330, 420), ())
        self.assertEqual(set(e(165, 415, 330, 420)), {"bottom"})

    def test_resized_geometry(self):
        r = geometry.resized_geometry
        self.assertEqual(r(("right", "bottom"), 20, 30, 10, 10, 330, 420), (350, 450, 10, 10))
        self.assertEqual(r(("left",), 40, 0, 10, 10, 330, 420), (290, 420, 50, 10))
        self.assertEqual(r(("left",), 500, 0, 10, 10, 330, 420), (240, 420, 100, 10))  # min width
        self.assertEqual(r(("top",), 0, 500, 10, 10, 330, 420), (330, 280, 10, 150))  # min height


class TestI18n(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_every_key_in_every_language(self):
        base = set(i18n.STRINGS["en"])
        for lang, table in i18n.STRINGS.items():
            self.assertEqual(set(table), base, lang)

    def test_switch_and_fallback(self):
        i18n.set_language("fr")
        self.assertEqual(i18n.tr("notes_list"), "Liste des notes")
        i18n.set_language("xx")
        self.assertEqual(i18n.tr("notes_list"), "Notes list")


if __name__ == "__main__":
    unittest.main()
