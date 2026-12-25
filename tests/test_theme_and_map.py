"""Theme tokens and monitor map geometry; no window or display API is used."""
import unittest

LG = {'name': 'LG ULTRAGEAR', 'width': 1920, 'height': 1080, 'x': 0, 'y': 0, 'rotation_degrees': 0, 'primary': True}
HG = {'name': 'HG556J02', 'width': 1080, 'height': 1920, 'x': -1080, 'y': -1289, 'rotation_degrees': 90, 'primary': False}


class ThemeTests(unittest.TestCase):
    def test_text_tokens_meet_contrast_on_every_background(self):
        from theme import PALETTES, contrast
        for name, colors in PALETTES.items():
            for text in ('text', 'muted', 'error', 'accent'):
                for back in ('bg', 'surface'):
                    with self.subTest(theme=name, text=text, back=back):
                        self.assertGreaterEqual(contrast(colors[text], colors[back]), 4.5)

    def test_windows_accent_uses_a_readable_shade_or_the_fallback(self):
        from theme import PALETTES, choose_accent, contrast
        purple = bytes.fromhex('f0c0f400db9ee500b763cb00a94dc1008e3aa70069278200400e590088179800')
        for dark, name in ((False, 'light'), (True, 'dark')):
            accent = choose_accent(dark, purple)
            colors = PALETTES[name]
            self.assertNotEqual(accent, colors['accent'])
            self.assertGreaterEqual(min(contrast(accent, colors[b]) for b in ('bg', 'surface')), 4.5)
            for broken in (None, b'', b'123', bytes([128] * 32)):
                self.assertEqual(choose_accent(dark, broken), colors['accent'])

    def test_fonts_fall_back_to_installed_families(self):
        from theme import choose_fonts
        self.assertEqual(choose_fonts('ko', {'맑은 고딕'}), ('맑은 고딕', '맑은 고딕', 'bold'))
        self.assertEqual(choose_fonts('ko', {'Malgun Gothic'}), ('Malgun Gothic', 'Malgun Gothic', 'bold'))
        self.assertEqual(choose_fonts('en', {'Segoe UI Variable Text', 'Segoe UI Variable Text Semibold', 'Segoe UI'}),
                         ('Segoe UI Variable Text', 'Segoe UI Variable Text Semibold', 'normal'))
        self.assertEqual(choose_fonts('en', {'Segoe UI'}), ('Segoe UI', 'Segoe UI', 'bold'))


class MonitorMapTests(unittest.TestCase):
    def fit(self, outputs, width=600, height=300):
        from monitor_map import fit
        return fit(outputs, width, height, 12)

    def test_reference_layout_keeps_real_proportions(self):
        lg, hg = self.fit([LG, HG])
        scale = (lg[2] - lg[0]) / 1920
        self.assertAlmostEqual(hg[2], lg[0])
        self.assertAlmostEqual((lg[1] - hg[1]) / scale, 1289)
        self.assertAlmostEqual((hg[3] - lg[1]) / scale, 631)
        self.assertAlmostEqual((hg[2] - hg[0]) / scale, 1080)  # Not rotated a second time.
        self.assertAlmostEqual((hg[3] - hg[1]) / scale, 1920)

    def test_any_monitor_count_is_centered_inside_the_area(self):
        third = dict(LG, x=1920, y=200, primary=False)
        for outputs in ([LG], [LG, HG], [LG, HG, third], [LG, HG, third, dict(LG, x=0, y=-2160, width=3840, height=2160)]):
            for size in ((600, 300), (300, 600), (200, 80)):
                with self.subTest(count=len(outputs), size=size):
                    rects = self.fit(outputs, *size)
                    self.assertEqual(len(rects), len(outputs))
                    left, top = min(r[0] for r in rects), min(r[1] for r in rects)
                    right, bottom = max(r[2] for r in rects), max(r[3] for r in rects)
                    self.assertGreaterEqual(min(left, top), 12 - 1e-6)
                    self.assertAlmostEqual(left, size[0] - right)
                    self.assertAlmostEqual(top, size[1] - bottom)

    def test_unusable_geometry_draws_nothing(self):
        for outputs in ([], [{'name': 'x'}], [dict(LG, width=0)], [dict(LG, x=None)]):
            self.assertEqual(self.fit(outputs), [None] * len(outputs))
        self.assertEqual(self.fit([LG], 10, 10), [None])


if __name__ == '__main__':
    unittest.main()
