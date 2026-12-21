"""Simulate hard process stops at the actual os.replace boundaries, only on synthetic local files."""
import _path  # noqa: F401  first: it finds the app
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


def setup(root):
    import config
    config.CHJSON = str(root / "channels.json")
    config.SKILLS = str(root / "skills")
    config.VIDEOS = str(root / "videos")
    config.CH.clear()
    config.CHANNELS.clear()
    config.load_user_channels()


def run_child(root, step):
    setup(root)
    import channels
    import engine_recovery
    if step == "hold":
        held = engine_recovery.hold_data()
        print("held", flush=True)
        sys.stdin.read()
        return
    if step in ("startup", "conflict"):
        # Bind a real ephemeral loopback port. Stop just before the first background task.
        from unittest.mock import patch
        import app, config
        class AtFirstTask(Exception):
            pass
        servers = []
        class Server(app.ThreadingHTTPServer):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                servers.append(self)
        try:
            with (patch.multiple(config, PORT=0, REMOTE=None, ENTREGAS=str(root/"out")),
                  patch.object(app, "ThreadingHTTPServer", Server),
                  patch.object(app.socket, "create_connection", side_effect=ConnectionRefusedError),
                  patch.object(app.pcsetup, "fresh_path"),
                  patch.object(app.system, "alert") as alert,
                  patch.object(app.threading.Thread, "start", side_effect=AtFirstTask) as start):
                try:
                    app.main()
                except AtFirstTask:
                    assert step == "startup" and not alert.called
                    assert not (root / ".engine-install.json").exists()
                except SystemExit as error:
                    assert step == "conflict" and error.code == 1
                    assert alert.called and not start.called and servers[0].fileno() == -1
                else:
                    raise AssertionError("unexpected startup")
                assert len(servers) == 1
        finally:
            for server in servers:
                server.server_close()
        return
    if step == "during_recovery":
        original = os.replace
        def stop_after_restore(src, dst, *args, **kwargs):
            result = original(src, dst, *args, **kwargs)
            if Path(src).parent.name == "old":
                os._exit(73)
            return result
        os.replace = stop_after_restore
    engine_recovery.recover()
    if step == "recover":
        engine_recovery.recover()
        return
    replace = os.replace
    target = root / "videos" / "tiny" / "_engine" / "demo.txt"

    def replace_and_stop(src, dst, *args, **kwargs):
        # A process exit here skips all finally blocks, as a killed Studio would.
        result = replace(src, dst, *args, **kwargs)
        if ((step == "backup" and Path(src) == target)
                or (step == "first" and Path(dst) == root / "skills" / "tiny-skill" / "SKILL.md")
                or (step == "files" and Path(dst) == target)
                or (step == "catalog" and Path(dst) == root / "channels.json")):
            os._exit(73)
        return result

    os.replace = replace_and_stop
    _, err = channels.import_engine(root / "demo.zip", True)
    if err:
        raise AssertionError(err)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="vs-recovery-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.catalog = self.root / "channels.json"
        self.engine = self.root / "videos" / "tiny" / "_engine" / "demo.txt"
        self.skill = self.root / "skills" / "tiny-skill" / "SKILL.md"
        self.journal = self.root / ".engine-install.json"
        self.pack("old")

    def pack(self, value, version="1.0"):
        with zipfile.ZipFile(self.root / "demo.zip", "w") as z:
            z.writestr("engine.json", json.dumps(dict(id="tiny", name="Tiny", skill="tiny-skill", version=version)))
            z.writestr("skill/SKILL.md", value)
            z.writestr("engine/_engine/demo.txt", value)

    def child(self, step, status=0):
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--child", str(self.root), step],
                           env={**os.environ, "HOME": str(self.root), "USERPROFILE": str(self.root)},
                           capture_output=True, timeout=35)
        self.assertEqual(p.returncode, status, p.stderr.decode(errors="replace")[-1000:])

    def clean(self):
        self.assertFalse(self.journal.exists())
        self.assertFalse(list(self.root.rglob(".ss-install-*")))
        self.assertFalse(list(self.root.rglob(".channels-*.tmp")))

    def test_first_install_interrupted(self):
        self.child("first", 73)
        self.assertTrue(self.journal.exists())
        self.child("startup")
        self.assertFalse(self.catalog.exists())
        self.assertFalse(self.engine.exists())
        self.assertFalse(self.skill.exists())
        self.clean()
        self.child("install")
        self.assertEqual(self.engine.read_text(), "old")

    def test_update_recovery_at_each_boundary(self):
        self.child("install")
        before = self.catalog.read_bytes()
        story = self.engine.parents[1] / "episode" / "story.txt"
        story.parent.mkdir()
        story.write_text("keep")
        self.pack("new", "2.0")
        for step in ("backup", "files", "catalog"):
            with self.subTest(step=step):
                self.child(step, 73)
                self.child("recover")
                expected = "new" if step == "catalog" else "old"
                self.assertEqual(self.skill.read_text(), expected)
                self.assertEqual(self.engine.read_text(), expected)
                self.assertEqual(story.read_text(), "keep")
                if expected == "old":
                    self.assertEqual(self.catalog.read_bytes(), before)
                else:
                    self.assertEqual(json.loads(self.catalog.read_bytes())[0]["engine"], "2.0")
                self.clean()

    def test_second_app_on_the_same_data_stops_before_recovery(self):
        self.child("first", 73)
        other = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--child", str(self.root), "hold"],
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            self.assertEqual(other.stdout.readline().strip(), b"held")
            self.child("conflict")
            self.assertTrue(self.journal.exists())
        finally:
            other.kill()  # as a crash: only the system can free the folder now
            other.communicate()
        self.child("startup")
        self.clean()

    def test_same_version_reinstall(self):
        self.child("install")
        before = self.catalog.read_bytes()
        self.pack("replacement")
        for step, expected in (("files", "old"), ("catalog", "replacement")):
            self.child(step, 73)
            self.child("recover")
            self.assertEqual(self.catalog.read_bytes(), before)
            self.assertEqual(self.engine.read_text(), expected)
            self.assertEqual(self.skill.read_text(), expected)
            self.clean()

    def test_external_edit_blocks_recovery(self):
        self.child("install")
        self.pack("new", "2.0")
        self.child("files", 73)
        self.engine.write_text("edited after stop")
        self.child("conflict")
        self.assertEqual(self.engine.read_text(), "edited after stop")
        self.assertTrue(self.journal.is_file())
        self.assertTrue(list(self.root.rglob(".ss-install-*")))

    def test_restart_during_rollback(self):
        self.child("install")
        self.pack("new", "2.0")
        self.child("files", 73)
        self.child("during_recovery", 73)
        self.assertTrue(self.journal.exists())
        self.child("recover")
        self.assertEqual(self.skill.read_text(), "old")
        self.assertEqual(self.engine.read_text(), "old")
        self.clean()

    def test_invalid_journal_keeps_backups_and_all_targets(self):
        self.child("install")
        self.pack("new", "2.0")
        self.child("files", 73)
        original = self.journal.read_bytes()
        record = json.loads(original)
        record["files"][0][1] = ["..", "unexpected"]
        self.journal.write_text(json.dumps(record))
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.child("recover", 1)
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.journal.write_bytes(original)
        self.child("recover")
        self.assertEqual(self.engine.read_text(), "old")
        self.clean()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        run_child(Path(sys.argv[2]), sys.argv[3])
    else:
        unittest.main()
