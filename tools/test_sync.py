import unittest
import json, tempfile
from pathlib import Path
import kb
from kb import state

class SyncTests(unittest.TestCase):
    def test_unchanged(self): self.assertEqual(state('a','b','a','b'),'unchanged')
    def test_local_only(self): self.assertEqual(state('new','b','a','b'),'push')
    def test_remote_only(self): self.assertEqual(state('a','new','a','b'),'pull_review')
    def test_both_changed(self): self.assertEqual(state('new','new','a','b'),'conflict')
    def test_unread_remote_is_not_safe(self): self.assertEqual(state('new',None,'a','b'),'remote_not_checked')
    def test_no_baseline_is_not_safe(self): self.assertEqual(state('a','b',None,None),'unbaselined')

class PullTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.oldroot=kb.ROOT;kb.ROOT=Path(self.tmp.name)
        self.meta={'id':'M001','title':'测试','updated':'2026-12-08'}
        self.path='30_methods/M001_test.md';p=kb.ROOT/self.path;p.parent.mkdir()
        self.original='---\n'+ '\n'.join(k+': '+json.dumps(v,ensure_ascii=False) for k,v in self.meta.items())+'\n---\n\n# 测试\n\n原正文\n'
        p.write_text(self.original,encoding='utf-8')
        self.remote='```json\n'+json.dumps(self.meta,ensure_ascii=False)+'\n```\n\n## 正文\n\n更新后的正文'
        kb.writejson('.sync/notion-map.json',{'pages':{self.path:{'page_id':'page1','local_hash':kb.digest(self.original),'remote_hash':kb.digest('old cloud')}}})
        kb.writejson('.sync/incoming/page1.json',{'title':'M001｜测试','content':self.remote,'checked_at':'2026-12-08'})
    def tearDown(self): kb.ROOT=self.oldroot;self.tmp.cleanup()
    def test_pull_preserves_metadata_and_backup(self):
        kb.pull(self.path)
        m,b=kb.split((kb.ROOT/self.path).read_text(encoding='utf-8'))
        self.assertEqual(m['id'],'M001');self.assertIn('更新后的正文',b)
        self.assertEqual((kb.ROOT/'.sync/conflicts/M001_before_pull.md').read_text(encoding='utf-8'),self.original)
    def test_conflict_does_not_overwrite(self):
        p=kb.ROOT/self.path;p.write_text(self.original+'local edit',encoding='utf-8')
        with self.assertRaises(ValueError):kb.pull(self.path)
        self.assertTrue(p.read_text(encoding='utf-8').endswith('local edit'))
    def test_changed_metadata_requires_review(self):
        kb.writejson('.sync/incoming/page1.json',{'title':'M001｜测试','content':self.remote.replace('M001','M002')})
        with self.assertRaises(ValueError):kb.pull(self.path)
        self.assertEqual((kb.ROOT/self.path).read_text(encoding='utf-8'),self.original)
    def test_native_structure_requires_review(self):
        kb.writejson('.sync/incoming/page1.json',{'title':'M001｜测试','content':self.remote+'\n<page url="x">child</page>'})
        with self.assertRaises(ValueError):kb.pull(self.path)

if __name__=='__main__':unittest.main()
