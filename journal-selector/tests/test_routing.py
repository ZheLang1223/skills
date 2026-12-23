import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import route,zotero_bridge,journal_meta

class Routing(unittest.TestCase):
    def setUp(self):
        box=tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.cfg=dict(worker='auto',min_items=5,min_chars=6000)
        for obj in [patch.object(route,'CACHE',Path(box.name)/'runtime.json'),patch.object(route,'settings',return_value=self.cfg)]:
            obj.start()
            self.addCleanup(obj.stop)

    def test_gate(self):
        self.assertEqual(route.plan(4,5999)['status'],'local')
        self.assertEqual(route.plan(5,0)['status'],'refresh')
        self.assertEqual(route.plan(1,6000)['status'],'refresh')
        self.cfg['worker']='off'
        self.assertEqual(route.plan(10,6001)['status'],'local')

    def test_cached(self):
        route.confirm('old')
        before=route.CACHE.read_bytes()
        self.assertEqual(route.plan(6,0),dict(status='ready',model='old',fork_turns='none',reasoning_effort='low'))
        self.assertEqual(before,route.CACHE.read_bytes())

    def test_switch(self):
        route.confirm('old')
        rows=[dict(id=x,description='Affordable',efforts=['low']) for x in ('old','new')]
        self.assertEqual(route.choose(rows,'old')['model'],'new')
        self.assertEqual(route.get()['status'],'refresh')
        route.confirm('new')
        self.assertEqual(route.get()['model'],'new')

    def test_no_upgrade(self):
        self.assertEqual(route.choose([dict(id='large',description='most capable',efforts=['low'])])['status'],'local')

    def test_handoff(self):
        with patch('zotero_bridge.skill_path',return_value=Path('fake')),patch('zotero_bridge.subprocess.run') as run:
            for flags in ([],['--commit']):
                a=journal_meta.cli().parse_args(['fetch','--doi','10.1000/a','--doi','10.1000/b','--collection','加速器',*flags])
                result=a.fn(a)
                self.assertEqual(result['status'],'handoff_required')
                self.assertFalse(result['executed'])
                self.assertEqual(result['commit'],bool(flags))
                self.assertEqual(len(result['papers']),2)
                self.assertEqual(result['collection'],'加速器')
            run.assert_not_called()
