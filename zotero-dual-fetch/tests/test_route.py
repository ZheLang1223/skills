import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import route

class Routing(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p=patch.object(route,'CACHE',Path(d.name)/'runtime.json')
        p.start()
        self.addCleanup(p.stop)

    def test_miss_and_hit(self):
        self.assertEqual(route.get()['status'],'refresh')
        route.confirm('first')
        before=route.CACHE.read_bytes()
        self.assertEqual(route.get()['model'],'first')
        self.assertEqual(route.get()['fork_turns'],'none')
        self.assertEqual(route.CACHE.read_bytes(),before)

    def test_rejection(self):
        route.confirm('old')
        rows=[dict(id=n,description=d,efforts=['low']) for n,d in
              [('old','Affordable'),('large','Most capable'),('new','Low-cost model')]]
        result=route.choose(rows,'old')
        self.assertEqual(result['model'],'new')
        self.assertEqual(route.get()['status'],'refresh')
        route.confirm(result['model'])
        self.assertEqual(route.get()['model'],'new')

    def test_no_upgrade(self):
        rows=[dict(id='fast',description='Fast and efficient',efforts=['low']),
              dict(id='legacy',description='Legacy affordable',efforts=['low'])]
        self.assertEqual(route.choose(rows)['status'],'python_only')

    def test_invalid(self):
        route.CACHE.write_text('{',encoding='utf8')
        self.assertEqual(route.get()['status'],'refresh')
