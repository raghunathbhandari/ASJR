import tempfile
import unittest
from pathlib import Path
from release_worktree import prepare, git, PROJECT

class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / "current"
        self.repo.mkdir()
        git(self.repo, "init", "-b", "main")
        git(self.repo, "config", "user.name", "Release Test")
        git(self.repo, "config", "user.email", "test@example.invalid")
        project = self.repo / PROJECT
        project.mkdir()
        self.version_file = project / "ASJR.Scanner.csproj"
        self.version_file.write_text("<Project><PropertyGroup><Version>2.0.67</Version></PropertyGroup></Project>")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-m", "67")
        self.commit = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "branch", "release/2.0.67")
        self.version_file.write_text("<Project><PropertyGroup><Version>2.0.68</Version></PropertyGroup></Project>")
        git(self.repo, "commit", "-am", "68")
        self.active = git(self.repo, "rev-parse", "HEAD")
        self.remote = self.root / "remote.git"
        git(self.repo, "clone", "--bare", str(self.repo), str(self.remote))
        git(self.repo, "remote", "add", "origin", str(self.remote))
        self.manifest = {"2.0.67": {"commit": self.commit}}
        self.destination = self.root / "restore"
    def test_restore_67_without_touching_active_or_uncommitted_files(self):
        self.version_file.write_text("local changes")
        p = prepare(self.repo, self.destination, "2.0.67", self.manifest)
        self.assertEqual(git(self.destination, "rev-parse", "HEAD"), self.commit)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), self.active)
        self.assertEqual(self.version_file.read_text(), "local changes")
        self.assertIn("2.0.67", (p / self.version_file.name).read_text())
    def test_existing_destination_not_overwritten(self):
        self.destination.mkdir()
        marker = self.destination / "keep"
        marker.write_text("keep")
        with self.assertRaises(ValueError):
            prepare(self.repo, self.destination, "2.0.67", self.manifest)
        self.assertEqual(marker.read_text(), "keep")
    def test_unknown_version_and_nested_destination_rejected(self):
        with self.assertRaises(ValueError):
            prepare(self.repo, self.destination, "2.0.69", self.manifest)
        with self.assertRaises(ValueError):
            prepare(self.repo, self.repo / "nested", "2.0.67", self.manifest)
    def test_moved_release_ref_refused(self):
        git(self.remote, "update-ref", "refs/heads/release/2.0.67", self.active)
        with self.assertRaises(ValueError):
            prepare(self.repo, self.destination, "2.0.67", self.manifest)
        self.assertFalse(self.destination.exists())
    def test_candidate_requires_explicit_opt_in(self):
        git(self.remote, "update-ref", "refs/heads/candidate/2.0.68-initial", self.active)
        manifest = {"2.0.68": {"commit": self.active, "candidate": True,
                              "ref": "refs/heads/candidate/2.0.68-initial"}}
        with self.assertRaises(ValueError):
            prepare(self.repo, self.destination, "2.0.68", manifest)
        p = prepare(self.repo, self.destination, "2.0.68", manifest, allow_candidate=True)
        self.assertEqual(git(self.destination, "rev-parse", "HEAD"), self.active)
        self.assertIn("2.0.68", (p / self.version_file.name).read_text())

    def test_project_version_mismatch_refused(self):
        git(self.remote, "update-ref", "refs/heads/release/2.0.67", self.active)
        with self.assertRaises(ValueError):
            prepare(self.repo, self.destination, "2.0.67", {"2.0.67": {"commit": self.active}})
        self.assertFalse(self.destination.exists())

if __name__ == "__main__":
    unittest.main()
