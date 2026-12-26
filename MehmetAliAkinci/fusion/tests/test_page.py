"""Static checks of web/index.html: the "Görünüm" boxes change the drawing only.

The page is plain JavaScript and this repository has no browser test runner, so these tests read the page's
text. They guard the decisions; the behaviour itself (real clicks, canvas pixels, requests, reload, replay
comparison) was checked in headless Chrome against a fake Pi, see LOG.md maa-2026-12-10-fusion-ui-simplify."""
import re
import unittest

from fusion import paths

PAGE = (paths.WEB / 'index.html').read_text(encoding='utf-8')
SCRIPT = PAGE[PAGE.index('<script>'):]


class VisibilityTests(unittest.TestCase):
    def test_rest_buttons_are_hidden_unless_the_algorithm_uses_them(self):
        self.assertIn('<div id="v_rest" class="hidden">', PAGE)
        self.assertIn("$('v_rest').classList.toggle('hidden', imuParams.algorithm !== 'strapdown')", SCRIPT)
        for name, value in (('b_rest', 'true'), ('b_move', 'false')):
            self.assertIn(f'id="{name}"', PAGE)
            self.assertIn(f"$('{name}').onclick = () => act('rest_confirmation', {{enabled: {value}}})", SCRIPT)

    def test_every_rest_note_of_the_estimator_has_a_turkish_text(self):
        source = (paths.IMU / 'odometry.py').read_text(encoding='utf-8')
        notes = set(re.findall(r'rest_note = (?:None, )?"([^"]+)"', source)) | {'ended: the readings changed'}
        self.assertGreaterEqual(len(notes), 5)
        table = SCRIPT[SCRIPT.index('const REST = {'):SCRIPT.index('function restText')]
        for note in notes:
            self.assertTrue(f"'{note}':" in table or f'{note}:' in table, note)

    def test_showing_or_hiding_is_never_sent_to_a_server(self):
        # the server still accepts show_point/show_trail (older pages); this page must not send them: in a review
        # every page action disables the replay comparison, and a display event would enter a recording
        for name in ('show_point', 'show_trail'):
            self.assertNotIn(name, SCRIPT)
        handler = re.search(r"box\.onchange = \(\) => \{([^}]*)\};", SCRIPT)
        self.assertIsNotNone(handler)
        self.assertEqual(handler.group(1).strip(), 'vis[k] = box.checked; saveVis(); render();')

    def test_uwb_and_fusion_layers_visible_at_first_and_kept_in_the_browser(self):
        defaults = re.search(r'const VIS_DEFAULT = \{([^}]*)\};', SCRIPT).group(1)
        for source in ('uwb', 'fused'):
            self.assertIn(f'{source}: true', defaults)
            self.assertIn(f'id="v_{source}"', PAGE)          # Görünüm box (drawing)
            self.assertIn(f'id="ro_{source}"', PAGE)         # X/Y readout at the top
        self.assertIn('localStorage.setItem(VIS_KEY', SCRIPT)
        self.assertIn('localStorage.getItem(VIS_KEY', SCRIPT)

    def test_imu_is_hidden_at_first_and_shown_from_the_imu_tab(self):
        defaults = re.search(r'const VIS_DEFAULT = \{([^}]*)\};', SCRIPT).group(1)
        self.assertIn('imu: false', defaults)
        tab = PAGE[PAGE.index('<div id="p_imu"'):PAGE.index('<div id="p_rec"')]
        for node in ('v_imu', 'ro_imu', 'estbox', 'v_rest'):
            self.assertIn(f'id="{node}"', tab)
        self.assertIn('IMU Konumunu Göster', tab)
        self.assertIn('<button id="t_imu" data-panel="imu">IMU</button>', PAGE)

    def test_reference_points_stay_in_the_browser(self):
        code = SCRIPT[SCRIPT.index('const REF_KEY'):SCRIPT.index("$('c_uwb').onchange")]
        self.assertNotIn('act(', code)
        self.assertNotIn('fetch(', code)
        for node in ('rp_x', 'rp_y', 'rp_ok', 'rp_list'):
            self.assertIn(f'id="{node}"', PAGE)

    def test_fusion_switch_is_a_separate_control(self):
        self.assertRegex(PAGE, r'<input type="checkbox" id="c_uwb"[^>]*> UWB.yi Füzyonda Kullan')
        self.assertIn("$('c_uwb').onchange = () => act('uwb_fusion'", SCRIPT)
        self.assertNotIn("$('v_uwb').onchange", SCRIPT)

    def test_explanations_start_closed(self):
        boxes = re.findall(r'<div class="infobox[^"]*" id="(\w+)"([^>]*)>', PAGE)
        self.assertGreaterEqual(len(boxes), 6)
        for name, attributes in boxes:
            self.assertIn('hidden', attributes, name)
            self.assertIn(f'aria-controls="{name}"', PAGE, name)    # opened by a button, not by hovering


if __name__ == '__main__':
    unittest.main()
