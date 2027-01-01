"""Downloads Orion's human voice and checks that the files arrived intact."""
import hashlib, os, sys, urllib.request
from pathlib import Path

BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {"kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
         "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"}
folder = Path(os.environ["LOCALAPPDATA"]) / "Orion" / "voice"
folder.mkdir(parents=True, exist_ok=True)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


for name, want in FILES.items():
    path, part = folder / name, folder / (name + ".part")
    if path.exists() and sha(path) == want:
        print(name, "is already here.")
        continue
    with urllib.request.urlopen(BASE + name, timeout=60) as r, part.open("wb") as f:
        total, got = int(r.headers.get("Content-Length") or 1), 0
        while data := r.read(1 << 20):
            f.write(data)
            got += len(data)
            print(f"\r{name}: {100 * got // total}%", end="", flush=True)
    print()
    if sha(part) != want:
        part.unlink()
        sys.exit(name + " did not download properly. Run this again.")
    part.replace(path)

from kokoro_onnx import Kokoro
sound, rate = Kokoro(str(folder / "kokoro-v1.0.onnx"), str(folder / "voices-v1.0.bin")).create(
    "The new voice is ready.", voice="am_fenrir", lang="en-us")
print(f"Voice test passed ({len(sound) / rate:.1f} seconds of speech).")
