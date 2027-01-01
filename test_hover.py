import unittest
from overlay_geometry import HoverPolicy,native_hotspot,panel_above_hotspot,in_rect,exact_button_hotspot
class HoverTests(unittest.TestCase):
    def test_dwell_enter_leave(self):
        h=HoverPolicy()
        self.assertEqual(h.decide(0,True,False),'none')
        self.assertEqual(h.decide(.29,True,False),'none')
        self.assertEqual(h.decide(.31,True,False),'open')
        self.assertEqual(h.decide(.4,True,True),'none')
        self.assertEqual(h.decide(.5,False,True),'none')
        self.assertEqual(h.decide(.99,False,True),'none')
        self.assertEqual(h.decide(1.01,False,True),'close')
    def test_reenter_cancels_leave(self):
        h=HoverPolicy();h.decide(0,False,True)
        h.decide(.4,True,True)
        self.assertEqual(h.decide(.8,False,True),'none')
        self.assertEqual(h.decide(1.31,False,True),'close')
    def test_pin_resize_and_inactive(self):
        h=HoverPolicy()
        for t in (0,1,2):
            self.assertEqual(h.decide(t,False,True,pinned=True),'none')
            self.assertEqual(h.decide(t,False,True,busy=True),'none')
            self.assertEqual(h.decide(t,True,False,active=False),'none')
    def test_dismiss_suppression(self):
        h=HoverPolicy();h.dismiss()
        self.assertEqual(h.decide(0,True,False),'none')
        self.assertEqual(h.decide(1,True,False),'none')
        h.decide(1.1,False,False)
        h.decide(2,True,False)
        self.assertEqual(h.decide(2.31,True,False),'open')
    def test_native_hotspot_dpi_and_no_overlap(self):
        rect=(100,50,2660,1578)
        hot=native_hotspot(rect,144)
        self.assertEqual(hot,(112,1503,472,1574))
        self.assertEqual(panel_above_hotspot(rect,hot)[3]-51,hot[1]-6)
        self.assertTrue(in_rect((200,1540),hot))
        self.assertFalse(in_rect((500,1540),hot))
    def test_calibrated_hotspot_relative_to_window(self):
        one=native_hotspot((100,50,1200,900),96,(120,25))
        two=native_hotspot((300,250,1400,1100),96,(120,25))
        self.assertEqual(tuple(x+200 for x in one),two)
    def test_exact_usage_button_excludes_adjacent_account(self):
        rect=(0,0,2560,1528);button=(420,1410,520,1510)
        hot=exact_button_hotspot(button,rect,144)
        self.assertTrue(in_rect((470,1460),hot))
        self.assertFalse(in_rect((180,1490),hot))
        self.assertEqual(panel_above_hotspot(rect,button)[3]-51,button[1]-6)
if __name__=='__main__':unittest.main()
