import unittest
from lab import *
class EngineTests(unittest.TestCase):
 def test_equilibrium(self):
  for bc in BOUND:
   e=Experiment({**DEFAULT,'size':64,'initial':'Blank','boundary':bc});e.advance(engine());self.assertTrue(np.all(e.u==1));self.assertTrue(np.all(e.v==0))
 def test_boundaries(self):
  results=[]
  for bc in BOUND:
   e=Experiment({**DEFAULT,'size':64,'initial':'Blank','boundary':bc,'steps':1});e.v[0,0]=.25;e.advance(engine());results.append(e.v.copy())
  self.assertGreater(results[0][-1,0],0);self.assertEqual(results[1][-1,0],0);self.assertEqual(results[2][0,0],0)
 def test_parallel(self):
  fn=engine();a=Experiment({**DEFAULT,'size':64});b=Experiment(a.p)
  with ThreadPoolExecutor(2) as pool:list(pool.map(lambda e:e.advance(fn),[a,b]))
  np.testing.assert_array_equal(a.v,b.v)
 def test_initials(self):
  for initial in INITIAL:
   e=Experiment({**DEFAULT,'size':64,'initial':initial});e.advance(engine());self.assertTrue(np.isfinite(e.v).all());self.assertEqual(e.rgb().shape,(64,64,3))
if __name__=='__main__':unittest.main()
