"""Tells whether the person talking is the one Zeta was taught. It all runs on this PC, and no recordings are kept."""
import hashlib, urllib.request
import numpy as np

RATE = 16000
URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
       "wespeaker_en_voxceleb_resnet34_LM.onnx")
SHA = "ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b"
LINES = ["Zeta, this is my voice, and I am the only one you listen to.",
         "The quick brown fox jumps over the lazy dog near the river.",
         "What time is it, and how is the weather going to be tomorrow?",
         "Open my favorite game, turn up the volume and play some music.",
         "Seven silver spaceships flew past the big blue moon last night."]
SAME, SAME_SHORT = 0.38, 0.3  # at least this alike is you; a short command gives him less to go on
OTHER, OTHER_SHORT = 0.28, 0.18  # less alike than this is someone else, and anything between is "not sure"
LONG, SHORT = 2.0, 1.5  # seconds of speech he needs before he calls anyone a stranger


def _mel():
    mel = lambda f: 1127 * np.log(1 + np.asarray(f) / 700)
    edges = np.linspace(mel(20), mel(RATE / 2), 82)
    at = mel(np.arange(256) * RATE / 512)
    up = (at - edges[:-2, None]) / (edges[1:-1] - edges[:-2])[:, None]
    down = (edges[2:, None] - at) / (edges[2:] - edges[1:-1])[:, None]
    return np.maximum(0, np.minimum(up, down))


MEL = _mel()


def features(audio):
    """The sound as 80 loudness bands every 0.01 seconds, the way the model was trained (Kaldi filter banks)."""
    x = np.asarray(audio, dtype="float64") * 32768
    f = np.lib.stride_tricks.sliding_window_view(x, 400)[::160]
    f = f - f.mean(1, keepdims=True)
    f = np.concatenate([f[:, :1] * 0.03, f[:, 1:] - 0.97 * f[:, :-1]], 1) * np.hamming(400)
    bands = np.log(np.maximum((np.abs(np.fft.rfft(f, 512)[:, :256]) ** 2) @ MEL.T, 1.1920929e-07))
    return (bands - bands.mean(0)).astype("float32")


def speech_only(audio):
    from faster_whisper.vad import get_speech_timestamps
    parts = get_speech_timestamps(np.asarray(audio, dtype="float32"))
    return np.concatenate([audio[p["start"]:p["end"]] for p in parts]) if parts else np.zeros(0, "float32")


class MyVoice:
    def __init__(self, folder):
        self.model_file, self.print_file, self.off_file = (
            folder / "voice" / "speaker.onnx", folder / "my_voice.npy", folder / "my_voice_off")
        self.model, self.me = None, None
        try:
            self.me = np.load(self.print_file, allow_pickle=False)
        except (OSError, ValueError):
            pass

    @property
    def on(self):
        return self.me is not None and not self.off_file.exists()

    def turn(self, on):
        if on:
            self.off_file.unlink(missing_ok=True)
        else:
            self.off_file.write_text("off", "utf-8")

    def ready(self):
        """Load the model. The first time, download it (26 MB) and check that it is the right file."""
        if self.model:
            return
        if not self.model_file.exists():
            with urllib.request.urlopen(URL, timeout=60) as r:
                data = r.read()
            if hashlib.sha256(data).hexdigest() != SHA:
                raise ValueError("the download was damaged")
            self.model_file.parent.mkdir(parents=True, exist_ok=True)
            part = self.model_file.with_suffix(".part")
            part.write_bytes(data)
            part.replace(self.model_file)
        import onnxruntime
        o = onnxruntime.SessionOptions()
        o.intra_op_num_threads = 2
        self.model = onnxruntime.InferenceSession(str(self.model_file), o, providers=["CPUExecutionProvider"])

    def fingerprint(self, speech):
        self.ready()
        v = self.model.run(None, {self.model.get_inputs()[0].name: features(speech)[None]})[0][0]
        return v / np.linalg.norm(v)

    def learn(self, prints):
        m = np.mean(prints, 0)
        self.me = m / np.linalg.norm(m)
        np.save(self.print_file, self.me)
        self.turn(True)

    def score(self, audio):
        speech = speech_only(audio)
        return (float(self.fingerprint(speech) @ self.me) if len(speech) >= RATE * 0.4 else None), len(speech) / RATE

    def who(self, audio):
        """'me', 'other' or 'unsure'."""
        score, seconds = self.score(audio)
        if score is None:
            return "unsure"
        long = seconds >= SHORT
        return "me" if score >= (SAME if long else SAME_SHORT) else (
            "other" if long and score < (OTHER if seconds >= LONG else OTHER_SHORT) else "unsure")
