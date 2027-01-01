"""Finds out why Zeta can't hear, and fixes mute and volume. It measures loudness only: no sound is saved."""
import sys
import time
from pathlib import Path

import numpy as np

report = []


def say(line):
    print(line, flush=True)
    report.append(line)


def permission():
    import winreg
    base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
    for label, root, path in (("this PC", winreg.HKEY_LOCAL_MACHINE, base), ("your account", winreg.HKEY_CURRENT_USER, base),
                              ("desktop apps", winreg.HKEY_CURRENT_USER, base + r"\NonPackaged")):
        try:
            with winreg.OpenKey(root, path) as key:
                say(f"Microphone permission for {label}: {winreg.QueryValueEx(key, 'Value')[0]}")
        except OSError:
            say(f"Microphone permission for {label}: not set")


def volume():
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
    mic = AudioUtilities.GetMicrophone()
    mic = getattr(mic, "_dev", mic)
    v = cast(mic.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))
    muted, level = bool(v.GetMute()), v.GetMasterVolumeLevelScalar()
    say(f"Windows mute: {'ON' if muted else 'off'}, mic volume: {level * 100:.0f}")
    if muted:
        v.SetMute(0, None)
        say("FIXED: unmuted the microphone.")
    if level < 0.6:
        v.SetMasterVolumeLevelScalar(0.85, None)
        say("FIXED: turned the mic volume up to 85.")


def listen():
    import sounddevice as sd
    main = sd.query_devices(kind="input")
    say(f"Zeta uses: {main['name']}")
    tried = [(None, main["name"] + " (the one Zeta uses)", 6)]
    tried += [(i, d["name"], 2) for i, d in enumerate(sd.query_devices())
              if d["max_input_channels"] > 0 and d["hostapi"] == main["hostapi"] and d["name"] != main["name"]]
    print("\n>>> KEEP TALKING until this finishes <<<\n", flush=True)
    time.sleep(1)
    for index, name, seconds in tried:
        try:
            s = sd.rec(int(seconds * 16000), samplerate=16000, channels=1, dtype="float32", device=index)
            sd.wait()
            peak = float(np.abs(s).max())
            verdict = "silent" if peak < 0.002 else "very quiet" if peak < 0.03 else "hears you"
            say(f"{name}: {verdict} (peak {peak:.4f})")
        except Exception as e:
            say(f"{name}: could not open ({e})")


for step in (permission, volume, listen):
    try:
        step()
    except Exception as e:
        say(f"{step.__name__} check failed: {type(e).__name__}: {e}")
say("Finished.")
Path(__file__).with_name("mic report.txt").write_text("\n".join(report), "utf-8")
sys.exit(0)
