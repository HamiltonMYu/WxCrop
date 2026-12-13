"""Run one script of mirror/ with a write guard: python guard_run.py mirror/<folder>/<script>.py [args].
The script must be a real file inside mirror/ (a symlinked script would resolve its own folder to the original one). Every file opened for writing must lie inside mirror/:
a path that is a symlink to an original is unlinked first, so the new file is written in the mirror and the original stays as it is; any other path that resolves outside
mirror/ raises PermissionError. The working directory is the script's folder."""
import sys, os, io, builtins, runpy, shutil
from pathlib import Path
MIR = os.path.realpath(Path(__file__).resolve().parent / os.environ.get("BF_MIRROR", "mirror")) + os.sep
script = os.path.abspath(sys.argv[1])
assert not os.path.islink(script) and os.path.realpath(script).startswith(MIR), f"not a real file of the mirror: {script}"
_open = io.open
def guarded(file, mode="r", *a, **k):
    if isinstance(file, (str, bytes, os.PathLike)) and any(c in str(mode) for c in "wax+"):
        p = os.path.abspath(os.fsdecode(file))
        if os.path.islink(p) and (os.path.realpath(os.path.dirname(p)) + os.sep).startswith(MIR): os.unlink(p)   # a link to an original, in a real folder of the mirror
        if not os.path.realpath(p).startswith(MIR) and p != "/dev/null": raise PermissionError(f"guard_run: write outside the mirror refused: {p}")
    return _open(file, mode, *a, **k)
builtins.open = io.open = guarded
def _no(*a, **k): raise PermissionError("guard_run: shutil copy or move refused")
shutil.copy = shutil.copy2 = shutil.copyfile = shutil.move = _no
os.chdir(os.path.dirname(script)); sys.argv = [script] + sys.argv[2:]
runpy.run_path(script, run_name="__main__")
