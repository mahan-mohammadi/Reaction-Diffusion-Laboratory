import pathlib
import tempfile
import threading
import unittest
from unittest.mock import patch
import numpy as np
import imageio.v2 as imageio
from lab import DEFAULT, Experiment, BOUND
from research import Backend, Volume, run_sweep, render_video, orbit_image
from gpu import OpenCLUnavailable

class ResearchTests(unittest.TestCase):
    def setUp(self):self.backend=Backend('CPU')
    def tearDown(self):self.backend.close()
    def test_cpu_2d_matches_original(self):
        from lab import engine
        a=Experiment({**DEFAULT,'size':64});b=Experiment(a.p);a.advance(engine());b.advance(self.backend);np.testing.assert_array_equal(a.v,b.v)
    def test_3d_equilibrium(self):
        for boundary in BOUND:
            v=Volume({**DEFAULT,'initial':'Blank','boundary':boundary},16);v.advance(self.backend,8);self.assertTrue(np.all(v.u==1));self.assertTrue(np.all(v.v==0));self.assertEqual(v.iterations,8)
    def test_3d_boundaries(self):
        result=[]
        for boundary in BOUND:
            v=Volume({**DEFAULT,'initial':'Blank','boundary':boundary},16);v.v[0,8,8]=.25;v.advance(self.backend,1);result.append(v.v.copy())
        self.assertGreater(result[0][-1,8,8],0);self.assertEqual(result[1][-1,8,8],0);self.assertEqual(result[2][0,8,8],0)
    def test_3d_seed_and_stability(self):
        a=Volume(DEFAULT,24);b=Volume(DEFAULT,24);a.advance(self.backend,25);b.advance(self.backend,25);np.testing.assert_array_equal(a.v,b.v);self.assertTrue(np.isfinite(a.v).all());self.assertEqual(a.image(0,12).shape,(24,24,3));self.assertEqual(a.image(1,0,True).shape,(24,24,3))
        with self.assertRaises(ValueError):Volume({**DEFAULT,'du':.2},24)
    def test_orbit_renderer(self):
        v=Volume(DEFAULT,24);v.advance(self.backend,10);im=orbit_image(v.v,35,25,.1,64);self.assertEqual(im.shape,(64,64,3));self.assertTrue(np.any(im!=[8,14,26]))
    def test_sweep(self):
        results=[];run_sweep(DEFAULT,self.backend,[.03,.04],[.06,.07],64,101,threading.Event(),results.append);self.assertEqual(len(results),4);self.assertEqual(results[-1][1:5],(1,1,.04,.07));self.assertEqual(results[0][-1].shape,(96,96,3));self.assertTrue(all(np.isfinite(r[5:8]).all() for r in results))
    def test_sweep_cancel(self):
        stop=threading.Event();stop.set();results=[];run_sweep(DEFAULT,self.backend,[.03,.04],[.06,.07],64,100,stop,results.append);self.assertEqual(results,[])
    def test_auto_fallback(self):
        with patch('research.OpenCL',side_effect=RuntimeError('test unavailable')):
            b=Backend('Auto');self.assertIn('CPU fallback',b.description);e=Experiment({**DEFAULT,'size':64});e.advance(b);b.close()
            with self.assertRaises(RuntimeError):Backend('OpenCL')
    def test_offline_video(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/'test.mp4';render_video(DEFAULT,self.backend,p,64,130,98,3,12,4,threading.Event(),lambda _:None)
            with imageio.get_reader(str(p)) as reader:
                self.assertEqual(reader.count_frames(),3);self.assertEqual(reader.get_data(0).shape,(98,130,3));self.assertAlmostEqual(reader.get_meta_data()['fps'],12)
    def test_offline_cancel(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/'test.mp4';stop=threading.Event();stop.set();render_video(DEFAULT,self.backend,p,64,128,96,3,12,4,stop,lambda _:None);self.assertFalse(p.exists());self.assertEqual(list(pathlib.Path(td).iterdir()),[])
    def test_gpu_parity_when_available(self):
        try:b=Backend('OpenCL')
        except OpenCLUnavailable as exc:self.skipTest(str(exc))
        try:
            for boundary in BOUND:
                a=Experiment({**DEFAULT,'size':64,'boundary':boundary});c=Experiment(a.p);a.advance(self.backend);c.advance(b);np.testing.assert_allclose(a.v,c.v,rtol=2e-5,atol=2e-6);np.testing.assert_allclose(a.u,c.u,rtol=2e-5,atol=2e-6)
                a=Volume({**DEFAULT,'boundary':boundary},16);c=Volume(a.p,16);a.advance(self.backend,8);c.advance(b,8);np.testing.assert_allclose(a.v,c.v,rtol=2e-5,atol=2e-6);np.testing.assert_allclose(a.u,c.u,rtol=2e-5,atol=2e-6)
        finally:b.close()
if __name__=='__main__':unittest.main()
