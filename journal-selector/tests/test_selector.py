import json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import core,archive,sampling,discover,sources,extract,zotero_bridge,journal_meta

class Test(unittest.TestCase):
    def setUp(self):
        box=tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.root=Path(box.name)
        self.input=self.root/'test.json'
        self.a=NS(input=self.input,output_dir=self.root)
        self.obj=dict(kind='journal',journal_id='J',title='测试',sections={'证据':[dict(text='待验证')]})
        self.home=patch.object(sampling,'HOME',self.root)
        self.home.start()
        self.addCleanup(self.home.stop)

    def report(self):
        core.dump(self.input,self.obj)
        return Path(archive.report(self.a)['path'])

    def test_notes(self):
        p=self.report()
        self.assertIn('待核验',p.read_text('utf8'))
        with p.open('a',encoding='utf8') as f:
            f.write('用户笔记')
        self.obj['title']='第二次'
        self.assertEqual(p,self.report())
        self.assertIn('用户笔记',p.read_text('utf8'))
        p.write_text('手写'+p.read_text('utf8'),'utf8')
        self.assertNotEqual(self.report(),p)
        self.assertTrue(p.read_text('utf8').startswith('手写'))

    def test_version(self):
        self.report()
        self.obj.update(kind='assessment',study='课题',revision='v1',links=['J'])
        p=self.report()
        self.assertIn('../../../journals/J.md',p.read_text('utf8'))
        self.obj['title']='改变'
        self.assertNotEqual(self.report(),p)
        self.obj['revision']='v2'
        self.assertNotEqual(self.report(),p)

    def test_missing_source(self):
        self.obj['sections']['证据'][0]['refs']=['not-found']
        with self.assertRaises(ValueError):
            self.report()

    def test_traversal(self):
        self.obj['journal_id']='../bad'
        with self.assertRaises(ValueError):
            self.report()

    def test_extract(self):
        c=dict(locator='p1',source_id='x',field='fee',value=5,uncertain=False,excerpt='5 USD')
        core.dump(self.input,dict(blocks={'x':{'p1':'5 USD'}},claims=[c,dict(c,excerpt='10 USD')]))
        self.assertEqual(extract.check(self.a)['needs_review'],[[1,'quote']])

    def test_abstract(self):
        self.assertEqual(sources.abstract({'a':[0,2],'b':[1]}),'a b a')
        self.assertEqual(sources.abstract(None),'')

    def test_quarters(self):
        start,end=core.period(1,'2024-02-29')
        parts=list(sampling.quarters(start,end))
        self.assertEqual(sum((hi-lo).days+1 for lo,hi in parts),366)

    def test_noise(self):
        x=dict(title='Body',doi='10.1234/ABC',type='article',date='2023')
        out=sampling.merge([('a',dict(source={},rows=[dict(x,title='Front Cover'),x,dict(x,doi='10.1234/abc')]))],10)
        self.assertEqual(out['unique'],1)
        self.assertEqual(out['filtered']['non_body'],1)

    def test_routes(self):
        def row(n):
            return dict(key='S'+str(n),key_display_name='journal '+str(n),count=10)
        result=discover.combine({'one':[row(1),row(2)],'two':[row(3),row(2)]},{})
        self.assertEqual(len(result),3)
        self.assertEqual(result[-1]['hits'],{'one':10,'two':10})

    def test_identity(self):
        x={'display_name':'X','issn_l':'1234-5678'}
        with patch('sources.remote',return_value=({'results':[x,x]},{})):
            with self.assertRaisesRegex(ValueError,'use ISSN'):
                sources.identify('X',None)

    def test_bridge(self):
        with patch('zotero_bridge.skill_path',return_value=self.root),patch('zotero_bridge.subprocess.run') as run:
            a=NS(doi='10.1000/test',collection='加速器',allow=None,commit=False,direct=True)
            for status in ('existing_pdf','browser_required','existing_pdf_unverified_or_missing','dry_run','error','verified','write_unverified'):
                run.return_value=NS(stdout=json.dumps(dict(status=status)))
                self.assertEqual(zotero_bridge.fetch(a)['status'],status)
                self.assertNotIn('--commit',run.call_args.args[0])
            a.commit=True
            run.return_value=NS(stdout='bad')
            self.assertEqual(zotero_bridge.fetch(a)['status'],'write_unverified')
            self.assertEqual(run.call_count,8)

    def test_config(self):
        with patch.object(core,'CONFIG',self.root/'config.json'),patch.object(archive,'CONFIG',self.root/'config.json'):
            a=journal_meta.cli().parse_args(['config','--set-output-dir',str(self.root/'中文目录')])
            self.assertTrue(archive.config(a)['configured'])
            self.assertEqual(core.settings()['default_output_dir'],str(self.root/'中文目录'))

if __name__=='__main__':
    unittest.main()

