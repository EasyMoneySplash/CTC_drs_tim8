import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GENERATOR = Path(__file__).resolve().parents[1] / "init_secrets.py"

NAMES = (
    "postgres_admin_password",
    "postgres_app_password",
    "redis_password",
    "flask_secret_key",
)


class SecretGeneratorTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory(prefix="ctc-secret-test-")
        self.addCleanup(temporary.cleanup)

        self.root = Path(temporary.name)
        self.base = self.root / ".secrets"
        self.base.mkdir(mode=0o700)
        self.folder = self.base / "current"
        self.script = self.root / "scripts" / "init_secrets.py"

        self.script.parent.mkdir()
        shutil.copyfile(GENERATOR, self.script)

    def execute(self) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(self.script)],
            cwd=self.root,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )

    def create(self) -> None:
        result = self.execute()

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "CREATED")
        self.assertEqual(result.stderr, "")

    def snapshot(self) -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in self.folder.iterdir() if path.is_file()}

    def verify_rejection(self) -> None:
        before = self.snapshot()

        result = self.execute()

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("STOP:", result.stderr)

        self.assertTrue(before == self.snapshot())

    def test_sec_01_creates_all_secrets(self) -> None:
        self.create()

        self.assertTrue(self.folder.is_dir())
        self.assertEqual(set(self.snapshot()), set(NAMES))

    def test_sec_02_valid_format_and_length(self) -> None:
        self.create()

        for value in self.snapshot().values():
            self.assertEqual(len(value), 64)
            self.assertTrue(all(character in b"0123456789abcdef" for character in value))

    def test_sec_03_unique_values(self) -> None:
        self.create()

        values = self.snapshot().values()

        self.assertEqual(len(set(values)), len(NAMES))

    def test_sec_04_idempotent_execution(self) -> None:
        self.create()

        before = self.snapshot()

        result = self.execute()

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "UNCHANGED")
        self.assertEqual(result.stderr, "")
        self.assertTrue(before == self.snapshot())

    def test_sec_05_rejects_incomplete_set(self) -> None:
        self.create()

        (self.folder / NAMES[0]).unlink()

        self.verify_rejection()

    def test_sec_06_rejects_empty_file(self) -> None:
        self.create()

        (self.folder / NAMES[0]).write_bytes(b"")

        self.verify_rejection()

    def test_sec_07_rejects_invalid_length(self) -> None:
        self.create()

        (self.folder / NAMES[0]).write_bytes(b"a" * 63)

        self.verify_rejection()

    def test_sec_08_rejects_invalid_characters(self) -> None:
        self.create()

        (self.folder / NAMES[0]).write_bytes(b"z" * 64)

        self.verify_rejection()

    def test_sec_09_rejects_duplicate_values(self) -> None:
        self.create()

        original = (self.folder / NAMES[0]).read_bytes()

        (self.folder / NAMES[1]).write_bytes(original)

        self.verify_rejection()

    def test_sec_10_rejects_directory_as_secret(self) -> None:
        self.create()

        target = self.folder / NAMES[0]

        target.unlink()
        target.mkdir()

        self.verify_rejection()

        self.assertTrue(target.is_dir())

    def test_sec_11_independent_installations(self) -> None:
        self.create()

        first = self.snapshot()

        self.base.rename(self.root / "first-installation")

        self.create()

        second = self.snapshot()

        self.assertTrue(set(first.values()).isdisjoint(second.values()))

    def test_sec_12_no_secret_output(self) -> None:
        result = self.execute()

        self.assertEqual(result.returncode, 0)

        output = result.stdout + result.stderr

        for value in self.snapshot().values():
            self.assertFalse(value.decode("ascii") in output)

        self.assertEqual(result.stdout.strip(), "CREATED")
        self.assertEqual(result.stderr, "")

    def test_sec_13_rejects_directory_symlink(self) -> None:
        target = self.root / "external-directory"
        target.mkdir()

        try:
            self.base.rmdir()
            self.base.symlink_to(target, target_is_directory=True)
        except OSError as error:
            if getattr(error, "winerror", 0) == 1314:
                self.skipTest("Windows symlink privilege unavailable")
            raise

        result = self.execute()

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("STOP:", result.stderr)
        self.assertEqual(list(target.iterdir()), [])

    def test_sec_14_rejects_file_symlink(self) -> None:
        self.create()

        target = self.root / "external-file"
        original = self.folder / NAMES[0]

        original.rename(target)

        before = target.read_bytes()

        try:
            original.symlink_to(target)
        except OSError as error:
            if getattr(error, "winerror", 0) == 1314:
                self.skipTest("Windows symlink privilege unavailable")
            raise

        self.verify_rejection()

        self.assertTrue(target.read_bytes() == before)

    @unittest.skipUnless(os.name == "nt", "Windows junction test")
    def test_sec_15_rejects_windows_junction(self) -> None:
        target = self.root / "junction-target"
        target.mkdir()

        self.base.rmdir()
        result = subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", ".secrets", "junction-target"],
            cwd=self.root,
            capture_output=True,
            check=False,
            timeout=15,
        )

        self.assertEqual(result.returncode, 0)
        self.assertTrue(self.base.is_junction())

        try:
            rejected = self.execute()

            self.assertNotEqual(rejected.returncode, 0)
            self.assertEqual(rejected.stdout, "")
            self.assertIn("STOP:", rejected.stderr)
            self.assertEqual(list(target.iterdir()), [])
        finally:
            self.base.rmdir()

    def test_sec_16_concurrent_initialization(self) -> None:
        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [executor.submit(self.execute) for _ in range(8)]
            results = [future.result() for future in futures]

        created = [
            result
            for result in results
            if result.returncode == 0 and result.stdout.strip() == "CREATED"
        ]

        self.assertEqual(len(created), 1)

        for result in results:
            if result.returncode == 0:
                self.assertIn(result.stdout.strip(), {"CREATED", "UNCHANGED"})
                self.assertEqual(result.stderr, "")
            else:
                self.assertEqual(result.stdout, "")
                self.assertIn("STOP:", result.stderr)

        values = self.snapshot()

        self.assertEqual(set(values), set(NAMES))
        self.assertEqual(len(set(values.values())), len(NAMES))

        for value in values.values():
            self.assertEqual(len(value), 64)
            self.assertTrue(all(character in b"0123456789abcdef" for character in value))

        verification = self.execute()

        self.assertEqual(verification.returncode, 0)
        self.assertEqual(verification.stdout.strip(), "UNCHANGED")
        self.assertTrue(values == self.snapshot())

    def test_sec_17_preserves_modification_times(self) -> None:
        self.create()

        for name in NAMES:
            path = self.folder / name
            os.utime(path, (1600000000, 1600000000))

        before = {name: (self.folder / name).stat().st_mtime_ns for name in NAMES}

        result = self.execute()

        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "UNCHANGED")

        after = {name: (self.folder / name).stat().st_mtime_ns for name in NAMES}

        self.assertEqual(before, after)

    def test_sec_18_rejects_interrupted_write_state(self) -> None:
        self.folder.mkdir()

        completed = self.folder / NAMES[0]
        interrupted = self.folder / NAMES[1]

        completed.write_bytes(b"a" * 64)
        interrupted.write_bytes(b"b" * 17)

        self.verify_rejection()

        self.assertEqual(completed.stat().st_size, 64)
        self.assertEqual(interrupted.stat().st_size, 17)
        self.assertFalse((self.folder / NAMES[2]).exists())
        self.assertFalse((self.folder / NAMES[3]).exists())

    def interrupt(self, count: int) -> None:
        # Patch only the child process. os._exit bypasses the generator's finally.
        child = """
import os
import sys
from pathlib import Path
import init_secrets as generator

original = generator.write_secret
remaining = int(sys.argv[1])

def interrupted(path):
    global remaining
    original(path)
    remaining -= 1
    if remaining == 0:
        os._exit(73)

generator.write_secret = interrupted
if remaining == 0:
    Path.rename = lambda *_: os._exit(73)
generator.initialize(Path.cwd().parent / '.secrets')
"""
        result = subprocess.run(
            [sys.executable, "-c", child, str(count)],
            cwd=self.script.parent,
            capture_output=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(result.returncode, 73)
        self.assertFalse(self.folder.exists())
        stages = list(self.base.glob(".staging-*"))
        self.assertEqual(len(stages), 1)
        self.assertEqual(len(list(stages[0].iterdir())), count or 4)

    def test_sec_19_atomic_publish(self) -> None:
        child = """
from pathlib import Path
import init_secrets as generator
rename = Path.rename
events = []
def checked(stage, dest):
    assert stage.parent == dest.parent and dest.name == 'current'
    assert not dest.exists()
    generator.validate(stage)
    events.append(1)
    return rename(stage, dest)
Path.rename = checked
generator.initialize(Path.cwd().parent / '.secrets')
assert events == [1]
"""
        result = subprocess.run(
            [sys.executable, "-c", child],
            cwd=self.script.parent,
            capture_output=True,
            timeout=15,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(set(self.snapshot()), set(NAMES))

    def test_sec_20_after_first_write(self) -> None:
        self.interrupt(1)

    def test_sec_21_after_second_write(self) -> None:
        self.interrupt(2)

    def test_sec_22_after_third_write(self) -> None:
        self.interrupt(3)

    def test_sec_23_before_publish(self) -> None:
        self.interrupt(0)

    def test_sec_24_recover(self) -> None:
        self.interrupt(2)
        self.create()
        self.assertEqual(set(self.snapshot()), set(NAMES))
        self.assertFalse(list(self.base.glob(".staging-*")))

    def test_sec_25_concurrent_recovery(self) -> None:
        self.interrupt(3)
        with ThreadPoolExecutor(max_workers=8) as pool:
            tasks = [pool.submit(self.execute) for _ in range(8)]
            results = [task.result() for task in tasks]
        self.assertTrue(all(r.returncode == 0 for r in results))
        states = [r.stdout.strip() for r in results]
        self.assertEqual(states.count("CREATED"), 1)
        self.assertEqual(states.count("UNCHANGED"), 7)
        self.assertEqual(set(self.snapshot()), set(NAMES))
        self.assertFalse(list(self.base.glob(".staging-*")))

    def test_sec_26_missing_current_never_rotates(self) -> None:
        self.create()
        backup = self.root / "saved"
        self.folder.rename(backup)
        result = self.execute()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.folder.exists())
        self.assertEqual({p.name for p in backup.iterdir()}, set(NAMES))

    def test_sec_27_cleanup_preserves_active_set(self) -> None:
        self.create()
        before = self.snapshot()
        stage = self.base / (".staging-" + "a" * 32)
        stage.mkdir()
        (stage / NAMES[0]).write_bytes(b"unfinished")
        result = self.execute()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "UNCHANGED")
        self.assertFalse(stage.exists())
        self.assertTrue(before == self.snapshot())

    def test_sec_28_redirected_current(self) -> None:
        target = self.root / "external"
        target.mkdir()
        if os.name == "nt":
            subprocess.run(
                ["cmd.exe", "/d", "/c", "mklink", "/J", "current", "..\\external"],
                cwd=self.base,
                capture_output=True,
                check=True,
                timeout=15,
            )
            self.addCleanup(self.folder.rmdir)
        else:
            self.folder.symlink_to(target, target_is_directory=True)
        self.assertNotEqual(self.execute().returncode, 0)
        self.assertFalse(list(target.iterdir()))


if __name__ == "__main__":
    unittest.main()
