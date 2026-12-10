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
    def test_showing_or_hiding_is_never_sent_to_a_server(self):
        # the server still accepts show_point/show_trail (older pages); this page must not send them: in a review
        # every page action disables the replay comparison, and a display event would enter a recording
        for name in ('show_point', 'show_trail'):
            self.assertNotIn(name, SCRIPT)
        handler = re.search(r"box\.onchange = \(\) => \{([^}]*)\};", SCRIPT)
        self.assertIsNotNone(handler)
        self.assertEqual(handler.group(1).strip(), 'vis[k] = box.checked; saveVis(); render();')

    def test_three_independent_layers_visible_at_first_and_kept_in_the_browser(self):
        defaults = re.search(r'const VIS_DEFAULT = \{([^}]*)\};', SCRIPT).group(1)
        for source in ('uwb', 'imu', 'fused'):
            self.assertIn(f'{source}: true', defaults)
            self.assertIn(f'id="v_{source}"', PAGE)          # Görünüm box (drawing)
            self.assertIn(f'id="ro_{source}"', PAGE)         # X/Y readout at the top
        self.assertIn('localStorage.setItem(VIS_KEY', SCRIPT)
        self.assertIn('localStorage.getItem(VIS_KEY', SCRIPT)

    def test_fusion_switch_is_a_separate_control(self):
        self.assertRegex(PAGE, r'<input type="checkbox" id="c_uwb"[^>]*> Füzyonda UWB kullan')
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
