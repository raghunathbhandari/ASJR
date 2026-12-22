"""Exercise the exact shell source guard in an isolated disposable Git repository."""
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT=pathlib.Path(__file__).with_name("release_preview.sh").read_text()
GUARD=SCRIPT.split("# BEGIN SOURCE GUARD\n",1)[1].split("# END SOURCE GUARD",1)[0]

class ReleaseSourceGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)
        self.git("init","-q")
        self.git("config","user.name","Fixture")
        self.git("config","user.email","fixture@example.invalid")
        self.write("ASJR_OrderFlow_v2/app.txt","one")
        self.write("research/data.txt","original")
        self.git("add",".")
        self.git("commit","-qm","initial")
        self.before=self.git("rev-parse","HEAD").strip()

    def git(self,*args):
        return subprocess.check_output(["git",*args],cwd=self.root,text=True,stderr=subprocess.STDOUT)

    def write(self,name,content):
        p=self.root/name
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text(content)

    def run_guard(self,command):
        return subprocess.run(["bash","-c",'set -euo pipefail\ndie() { echo "BLOCKED | $*" >&2; exit 1; }\n'+GUARD+"\n"+command],cwd=self.root,capture_output=True,text=True)

    def test_unrelated_worktree_changes_preserved(self):
        self.write("research/data.txt","local")
        self.write("research/new.csv","private")
        self.assertEqual(self.run_guard("check_source").returncode,0)
        self.assertEqual((self.root/"research/data.txt").read_text(),"local")
        self.assertEqual((self.root/"research/new.csv").read_text(),"private")

    def test_dirty_application_or_staged_changes_block(self):
        self.write("ASJR_OrderFlow_v2/app.txt","local")
        self.assertNotEqual(self.run_guard("check_source").returncode,0)
        self.git("restore","ASJR_OrderFlow_v2/app.txt")
        self.write("ASJR_OrderFlow_v2/new.txt","untracked")
        self.assertNotEqual(self.run_guard("check_source").returncode,0)
        (self.root/"ASJR_OrderFlow_v2/new.txt").unlink()
        self.write("research/data.txt","staged")
        self.git("add","research/data.txt")
        self.assertNotEqual(self.run_guard("check_source").returncode,0)

    def test_scope_and_fast_forward_preserve_unrelated_files(self):
        self.git("checkout","-qb","candidate")
        self.write("ASJR_OrderFlow_v2/app.txt","two")
        self.git("add",".")
        self.git("commit","-qm","application")
        target=self.git("rev-parse","HEAD").strip()
        self.git("checkout","-q","--detach",self.before)
        self.write("research/data.txt","local")
        self.write("research/new.csv","private")
        r=self.run_guard(f'check_source; check_target_scope {self.before} {target}; git merge --ff-only --no-overwrite-ignore {target}')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual((self.root/"research/data.txt").read_text(),"local")
        self.assertEqual((self.root/"research/new.csv").read_text(),"private")
        self.git("add","research/data.txt")
        self.git("commit","-qm","unrelated")
        after=self.git("rev-parse","HEAD").strip()
        self.assertNotEqual(self.run_guard(f"check_target_scope {target} {after}").returncode,0)
