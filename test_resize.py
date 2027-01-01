import unittest,tempfile,pathlib,subprocess,sys
from overlay_geometry import resize_box,safe_rect
from panel import load_size,save_size,load_hover_mode,load_trigger,MIN_W,MIN_H,WIDE,HEIGHT
class ResizeTests(unittest.TestCase):
    def setUp(self):
        self.bounds=(0,0,1600,1000);self.start=(400,200,500,600)
    def test_edges_and_corners(self):
        for e,dx,dy,expected in [
            ('n',0,-40,(400,160,500,640)),('s',0,40,(400,200,500,640)),
            ('w',-40,0,(360,200,540,600)),('e',40,0,(400,200,540,600)),
            ('nw',-40,-40,(360,160,540,640)),('ne',40,-40,(400,160,540,640)),
            ('sw',-40,40,(360,200,540,640)),('se',40,40,(400,200,540,640))]:
            with self.subTest(edge=e):self.assertEqual(resize_box(self.start,e,dx,dy,self.bounds,(430,480)),expected)
    def test_min_size_and_footer(self):
        self.assertEqual(resize_box(self.start,'se',-1000,-1000,self.bounds,(430,480)),(400,200,430,480))
        self.assertEqual(resize_box(self.start,'nw',1000,1000,self.bounds,(430,480)),(470,320,430,480))
        g=resize_box(self.start,'se',9999,9999,self.bounds,(430,480))
        self.assertLessEqual(g[0]+g[2],1596);self.assertEqual(g[1]+g[3],949)
    def test_monitor_intersection(self):
        self.assertEqual(safe_rect((-20,-10,1600,1020),(0,0,1920,1000)),(0,0,1600,1000))
    def test_persistence_atomic_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=pathlib.Path(tmp)/'panel-layout.json'
            self.assertEqual(load_size(p),(WIDE,HEIGHT))
            self.assertTrue(load_hover_mode(p));self.assertEqual(load_trigger(p),('native',None))
            save_size((680,720),p,hover_mode=False,trigger_mode='chip_manual',calibration=(120,25));self.assertFalse(load_hover_mode(p));self.assertEqual(load_size(p),(680,720));self.assertEqual(load_trigger(p),('chip_manual',(120,25)))
            self.assertFalse(p.with_suffix('.tmp').exists())
            result=subprocess.check_output([sys.executable,'-c','import pathlib,sys;from panel import load_size;print(load_size(pathlib.Path(sys.argv[1])))',str(p)],text=True).strip()
            self.assertEqual(result,'(680, 720)')
            p.write_text('{"width":1,"height":-1}');self.assertEqual(load_size(p),(MIN_W,MIN_H))
            p.write_text('not json');self.assertEqual(load_size(p),(WIDE,HEIGHT))
if __name__=='__main__':unittest.main()
