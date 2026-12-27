"""Sends the token saved by 'Save token.cmd' to the repository secret IG_TOKEN. Never prints it. Run on the owner's PC."""
import ctypes, subprocess
from ctypes import wintypes
from pathlib import Path

class Blob(ctypes.Structure):
    _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]

raw = bytes.fromhex((Path.home() / ".qabza-poster" / "token.dat").read_text("ascii").strip())
buf, out = ctypes.create_string_buffer(raw, len(raw)), Blob()
src = Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
    raise SystemExit("The saved token can't be opened. Run 'Save token.cmd' again.")
token = ctypes.string_at(out.p, out.n).decode("utf-16-le")
r = subprocess.run(["gh", "secret", "set", "IG_TOKEN"], input=token.encode(), cwd=Path(__file__).parent, capture_output=True)
print("IG_TOKEN is saved on GitHub." if r.returncode == 0 else "Failed: " + r.stderr.decode().replace(token, "[hidden]"))
