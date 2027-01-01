import unittest
try:
    from overlay_geometry import anchor, classify
except ImportError:
    raise SystemExit('RED: overlay geometry missing')
class TestGeometry(unittest.TestCase):
    def test_compact_anchors_above_native_footer(self):
        self.assertEqual(anchor((100,100,1300,900),240,34),(114,815))
    def test_moving_window_moves_overlay_same_delta(self):
        self.assertEqual(anchor((200,180,1400,980),240,34),(214,895))
    def test_expanded_keeps_bottom_and_within_window(self):
        x,y=anchor((100,100,1300,900),660,440)
        self.assertEqual(x,114);self.assertEqual(y+440,849);self.assertGreaterEqual(y,104)
    def test_small_window_clamp(self):
        x,y=anchor((100,100,650,400),660,440)
        self.assertGreaterEqual(x,104);self.assertGreaterEqual(y,104)
    def test_hide_when_not_active_or_minimized(self):
        self.assertEqual(classify(True,False,False,False),'hide')
        self.assertEqual(classify(True,True,True,False),'hide')
        self.assertEqual(classify(True,True,False,False),'show')
        self.assertEqual(classify(False,False,False,False),'fallback')
        self.assertEqual(classify(True,False,False,True),'show')
if __name__=='__main__':unittest.main(verbosity=2)
