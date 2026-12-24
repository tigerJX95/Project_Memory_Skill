import copy, hashlib, json, subprocess, sys, tempfile, unittest
from pathlib import Path
SKILL=Path(__file__).resolve().parents[1]
CLI=SKILL/'scripts/project_memory.py'
SAMPLE=json.loads((SKILL/'assets/examples/orbit-notes-state.json').read_text())
CURRENT=json.loads((SKILL/'assets/examples/orbit-notes-current.json').read_text())
class BindingTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(prefix='binding-case-');self.addCleanup(t.cleanup)
        self.base=Path(t.name);self.root=self.base/'archive';self.src=self.base/'state.json';self.current=self.base/'current.json'
        self.put(self.src,{**SAMPLE,'worktree':'clean'});self.put(self.current,{**CURRENT,'worktree':'clean'})
        self.call('init','--title','Notes','--archive-lang','en')
        self.project=self.root/'Projects/orbit-notes'
    def put(self,p,value): p.write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
    def call(self,cmd,*args,ok=True,raw=False):
        r=subprocess.run([sys.executable,str(CLI),cmd,'--root',str(self.root),'--project','orbit-notes',*map(str,args)],capture_output=True,text=True,encoding='utf-8',timeout=15)
        self.assertEqual(r.returncode,0 if ok else 2,r.stdout+r.stderr)
        if not ok:
            self.assertNotIn('Traceback',r.stderr);return json.loads(r.stderr)
        return r.stdout if raw else json.loads(r.stdout)
    def save(self,name='snapshot.json',bind=True):
        p=self.base/name;flags=['--bind-archive'] if bind else []
        self.call('snapshot','--input',self.src,'--output',p,*flags)
        return p
    def recover(self,snapshot,verify=True,*flags):
        return self.call('recover','--snapshot',snapshot,'--current',self.current,*(['--verify-archive'] if verify else []),*flags)
    def hashes(self):
        return {str(x.relative_to(self.root)):hashlib.sha256(x.read_bytes()).hexdigest() for x in self.root.rglob('*') if x.is_file() and not x.is_symlink()}
    def test_bound_snapshot_fixed_scope(self):
        other=self.root/'Projects/other';other.mkdir();(other/'PROGRESS.md').write_text('other marker')
        (self.project/'extra.md').write_text('extra marker')
        s=json.loads(self.save().read_text())
        self.assertEqual(s['schema'],'project-memory/development-state-v2')
        b=s['archive_binding'];self.assertEqual(set(b['documents']),{'CONTEXT','ROADMAP','DECISIONS','PROGRESS','ISSUES','TESTING'})
        self.assertEqual(b['documents']['PROGRESS'],hashlib.sha256((self.project/'PROGRESS.md').read_bytes()).hexdigest())
        self.assertFalse(s['claims_verified_by_tool']);self.assertNotIn('other marker',json.dumps(s))
    def test_default_unchanged_v1(self):
        s=self.save(bind=False);data=json.loads(s.read_text())
        self.assertEqual(data['schema'],'project-memory/development-state-v1');self.assertNotIn('archive_binding',data)
        r=self.recover(s,False);self.assertNotIn('archive_binding',r);self.assertEqual(r['status'],'reported_consistent')
    def test_binding_opt_in(self):
        s=self.save();r=self.recover(s,False)
        self.assertEqual(r['archive_binding']['verification'],'not_checked');self.assertEqual(r['status'],'unverified')
        self.assertEqual(self.recover(s)['archive_binding']['status'],'match')
    def test_unbound_verify_no_comparison(self):
        r=self.recover(self.save(bind=False))
        self.assertEqual(r['archive_binding']['verification'],'not_checked');self.assertEqual(r['archive_binding']['status'],'unverified')
    def test_changed_markdown_caught(self):
        s=self.save();f=self.project/'PROGRESS.md';f.write_bytes(f.read_bytes()+b'\nchanged')
        before=self.hashes();r=self.recover(s);self.assertEqual(before,self.hashes())
        self.assertEqual(r['status'],'differences');self.assertEqual(r['archive_binding']['status'],'different')
        self.assertEqual([row['path'] for row in r['archive_binding']['documents'] if row['status']=='different'],['Projects/orbit-notes/PROGRESS.md'])
        self.assertFalse(r['historical_acceptance_transferred'])
    def test_other_project_change_ignored(self):
        s=self.save();other=self.root/'Projects/other';other.mkdir();(other/'PROGRESS.md').write_text('changed')
        self.assertEqual(self.recover(s)['archive_binding']['status'],'match')
    def test_missing_not_deleted(self):
        s=self.save();(self.project/'TESTING.md').unlink()
        r=self.recover(s);self.assertEqual(r['archive_binding']['status'],'unverified');self.assertEqual(r['status'],'unverified')
        self.assertEqual(next(x for x in r['archive_binding']['documents'] if x['path'].endswith('TESTING.md'))['status'],'unverified')
    def test_both_unavailable_unknown(self):
        (self.project/'TESTING.md').unlink();s=self.save();r=self.recover(s)
        self.assertEqual(r['archive_binding']['status'],'unverified')
    def test_symlink_not_followed(self):
        s=self.save();f=self.project/'PROGRESS.md';f.unlink();outside=self.base/'secret.md';outside.write_text('unselected secret')
        try:f.symlink_to(outside)
        except OSError:self.skipTest('symlinks unavailable')
        r=self.recover(s);row=next(x for x in r['archive_binding']['documents'] if x['path'].endswith('PROGRESS.md'))
        self.assertIsNone(row['after_sha256']);self.assertNotIn('secret',json.dumps(r))
    def test_oversize_unverified(self):
        s=self.save();(self.project/'PROGRESS.md').write_bytes(b'x'*(512*1024+1))
        self.assertEqual(self.recover(s)['archive_binding']['status'],'unverified')
    def test_reject_arbitrary_binding(self):
        s=self.save();d=json.loads(s.read_text());d['archive_binding']['documents']['../other.md']='f'*64;self.put(s,d)
        self.call('recover','--snapshot',s,'--current',self.current,'--verify-archive',ok=False)
    def test_reject_invalid_hash(self):
        s=self.save();d=json.loads(s.read_text());d['archive_binding']['documents']['PROGRESS']='https://download.invalid/demo';self.put(s,d)
        self.call('recover','--snapshot',s,'--current',self.current,'--verify-archive',ok=False)
    def test_mixed_saved_bindings(self):
        before=self.save('a.json',bind=False);after=self.save('b.json')
        r=self.call('state-compare','--before',before,'--after',after)
        self.assertEqual(r['archive_binding']['status'],'unverified');self.assertEqual(r['archive_binding']['verification'],'recorded_only')
    def test_state_compare_saved_only(self):
        a=self.save('a.json');f=self.project/'PROGRESS.md';f.write_bytes(f.read_bytes()+b'\nchanged')
        b=self.save('b.json');f.unlink()
        before=self.hashes();r=self.call('state-compare','--before',a,'--after',b)
        self.assertEqual(before,self.hashes());self.assertEqual(r['archive_binding']['status'],'different')
        self.assertEqual(r['archive_binding']['verification'],'recorded_only')
    def test_bilingual_text(self):
        s=self.save();f=self.project/'PROGRESS.md';f.write_text('changed https://download.invalid/demo')
        for lang,expected in [('en','Archive byte fingerprints'),('zh-CN','档案字节指纹')]:
            r=self.call('recover','--snapshot',s,'--current',self.current,'--verify-archive','--format','text','--lang',lang,raw=True)
            self.assertIn(expected,r);self.assertNotIn('https://download.invalid',r)
    def test_wrong_project_before_read_binding(self):
        s=self.save();d=json.loads(s.read_text());d['project']='other';self.put(s,d)
        self.call('recover','--snapshot',s,'--current',self.current,'--verify-archive',ok=False)
if __name__=='__main__': unittest.main()
