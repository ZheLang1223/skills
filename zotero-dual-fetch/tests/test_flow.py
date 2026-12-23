import sys, unittest, tempfile, hashlib
from pathlib import Path
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import main, fetcher, pymupdf
from validator import check
from zotero import Library
from publishers.generic import route

M = {'DOI':'10.1109/example.12345','title':['A study of reproducible scientific workflows'],
     'type':'proceedings-article','author':[{'family':'Nguyen'}],
     'resource':{'primary':{'URL':'https://ieeexplore.ieee.org/document/12345/'}}}

def pdf(prefix=''):
    with pymupdf.open() as d:
        d.new_page().insert_text((22,40),prefix+'\n'+M['title'][0]+'\nNguyen\n'+M['DOI'])
        return d.tobytes()

class Test(unittest.TestCase):
    def test_route(self):
        pub,page,links = route(M)
        self.assertEqual(pub,'ieee')
        self.assertTrue(page.endswith('/12345') and links[0].endswith('=12345'))
        self.assertEqual(route(dict(M,DOI='10.1234/foo'))[0],'generic')

    def test_validation(self):
        self.assertEqual(check(pdf('Preprint'),M,'published')['version'],'preprint')
        with self.assertRaises(ValueError):
            check(b'<html>',M,'published')
        with self.assertRaises(ValueError):
            check(pdf(),dict(M,title=['Wrong title']),'published')

    @patch('fetcher.publisher',return_value=[])
    @patch('fetcher.semantic',return_value=[])
    @patch('fetcher.locations',return_value=[('https://example.org/a','accepted')])
    def test_priority(self,*_):
        with patch('fetcher.download',return_value=pdf()):
            self.assertEqual(fetcher.fetch(M,['accepted','published'])[0][1]['version'],'published')
        with patch('fetcher.download',return_value=b'html'):
            self.assertIsNone(fetcher.fetch(M,['published'])[0])

    def invoke(self,lib,*args):
        with patch('main.resolve',return_value=M),tempfile.TemporaryDirectory() as root, \
             patch('main.ROOT',Path(root)):
            return main.run(main.parser().parse_args([M['DOI'],*args]),lib,{})

    def test_existing(self):
        lib=Mock()
        lib.find.return_value={'key':'OLD'}
        lib.pdf.return_value=None
        self.assertEqual(self.invoke(lib,'--commit'),'existing_pdf_unverified_or_missing')
        lib.save.assert_not_called()

    def test_no_write(self):
        lib=Mock()
        lib.find.return_value=None
        with patch('main.fetch',return_value=(None,[])):
            self.assertEqual(self.invoke(lib,'--commit'),'browser_required')
        with patch('main.fetch',return_value=((pdf(),{}),[])):
            self.assertEqual(self.invoke(lib),'dry_run')
        lib.save.assert_not_called()

    def test_session(self):
        lib=Library()
        lib.target=Mock(return_value=('C31','COL'))
        lib.find=Mock(side_effect=[None,dict(key='KEY',collections=['COL'],title=M['title'][0])])
        lib.post=Mock()
        lib.pdf=Mock(return_value='PDF')
        data=pdf()
        self.assertEqual(lib.save(M,'test',data,check(data,M,'published')),'PDF')
        first,second,third=lib.post.call_args_list
        import json
        meta=json.loads(third.kwargs['headers']['X-Metadata'])
        self.assertEqual(first.kwargs['json']['sessionID'],meta['sessionID'])
        self.assertEqual(first.kwargs['json']['items'][0]['id'],meta['parentItemID'])
        self.assertEqual(second.kwargs['json']['target'],'C31')
        lib.pdf.assert_called_with('KEY',hashlib.md5(data).hexdigest())

    def test_race(self):
        lib=Library()
        lib.target=Mock(return_value=('L1',None))
        lib.find=Mock(return_value={'key':'OTHER'})
        lib.post=Mock()
        with self.assertRaisesRegex(ValueError,'record_appeared'):
            lib.save(M,None,b'',{})
        lib.post.assert_not_called()

    def test_browser_file(self):
        lib=Mock()
        lib.find.return_value=None
        with tempfile.TemporaryDirectory() as root,patch('tempfile.gettempdir',return_value=root):
            path=Path(root)/'browser-use'/'exports'/'test.pdf'
            path.parent.mkdir(parents=True)
            path.write_bytes(pdf())
            args=['--pdf',str(path),'--version','published','--own-export','--commit']
            lib.save.side_effect=ValueError('verification_failed')
            with self.assertRaises(ValueError):
                self.invoke(lib,*args)
            self.assertTrue(path.exists())
            lib.save.side_effect=None
            self.assertEqual(self.invoke(lib,*args),'verified')
            self.assertFalse(path.exists())

if __name__=='__main__':
    unittest.main()
