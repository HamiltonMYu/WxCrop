"""Portable file lock (Agents/File_Lock.py) and the modules that used to import fcntl directly."""
import importlib
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from Agents import File_Lock

ROOT = Path(__file__).resolve().parents[1]


class FileLockTest(unittest.TestCase):
    def test_another_process_cannot_take_a_held_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.lock"
            with path.open("a+b") as held:
                File_Lock.lock_exclusive(held)
                probe = textwrap.dedent(f"""
                    import sys; sys.path.insert(0, {str(ROOT)!r})
                    from Agents import File_Lock
                    with open({str(path)!r}, "rb") as f:
                        try: File_Lock.try_lock_shared(f); print("free")
                        except BlockingIOError: print("busy")
                """)
                run = lambda: subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=30).stdout.strip()
                self.assertEqual(run(), "busy")
                File_Lock.unlock(held)
                self.assertEqual(run(), "free")

    def test_windows_branch_locks_and_unlocks_through_msvcrt(self):
        script = textwrap.dedent(f"""
            import os, sys, types, io
            sys.path.insert(0, {str(ROOT)!r})
            sys.modules["fcntl"] = None                      # as on Windows: importing fcntl fails
            calls = []
            fake = types.ModuleType("msvcrt"); fake.LK_NBLCK, fake.LK_UNLCK = 2, 0
            def locking(fd, mode, n):
                calls.append((mode, n))
                if mode == 2 and os.environ.get("HELD") == "1": raise OSError("held")
            fake.locking = locking; sys.modules["msvcrt"] = fake
            import tempfile                                  # load the standard library before pretending to be Windows
            real_name, os.name = os.name, "nt"
            from Agents import File_Lock
            os.name = real_name
            with tempfile.TemporaryFile() as f:
                File_Lock.lock_exclusive(f); File_Lock.unlock(f); File_Lock.try_lock_shared(f)
                os.environ["HELD"] = "1"
                try: File_Lock.try_lock_shared(f); print("no error")
                except BlockingIOError: print("blocking error")
            print(calls[:3])
        """)
        out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("blocking error", out.stdout)
        self.assertIn("[(2, 1), (0, 1), (2, 1)]", out.stdout)

    def test_no_runtime_module_imports_fcntl_directly(self):
        offenders = [p.name for p in list((ROOT / "Agents").glob("*.py")) + [ROOT / "api.py", ROOT / "local_app.py", ROOT / "pipeline_cost_guard.py"]
                     if p.name != "File_Lock.py" and re.search(r"^\s*(import|from)\s+[\w, ]*\bfcntl\b|\bfcntl\.", p.read_text(encoding="utf-8"), flags=re.M)]
        self.assertEqual(offenders, [])

    def test_lock_users_still_import(self):
        for name in ("Agents.Crop_Source_Audit",):
            importlib.import_module(name)


if __name__ == "__main__":
    unittest.main()
