"""Microphone, speech recognition (on this PC) and the Windows voice."""
import difflib, html, logging, queue, re, threading, time
import numpy as np

RATE, BLOCK = 16000, 1600  # 0.1 second blocks


VOICES = {"Fenrir": "am_fenrir", "Michael": "am_michael", "Heart": "af_heart", "Bella": "af_bella", "Emma": "bf_emma",
          "Windows voice": ""}


AUDIO = threading.RLock()  # held while sound devices are opened or looked up again
mics_open = 0


def refresh_devices(sd):
    """Look for speakers again: the list is otherwise fixed when the program starts, before a Bluetooth one connects."""
    with AUDIO:
        if not mics_open:
            sd._terminate()
            sd._initialize()


def deepen(samples, rate, by=0.76):
    """Lower the pitch, like slowing down a recording. The words are made a little faster to make up for it."""
    n = int(len(samples) / by)
    return np.interp(np.arange(n) * by, np.arange(len(samples)), samples).astype("float32"), rate


class Speaker:
    """One thread turns sentences into sound, another plays them, so the next one is ready early."""
    def __init__(self, rate=1, voice="am_fenrir", folder=None):
        self.rate, self.voice, self.folder, self.turn, self.waiting = rate, voice, folder, 0, 0
        self.deep = None  # how far to lower the voice, such as 0.76
        self.last_sound = 0
        self.level = None  # loudness right now, or None when it is not known
        self.lock, self.words, self.sounds = threading.Lock(), queue.Queue(), queue.Queue()
        threading.Thread(target=self._make, daemon=True).start()
        threading.Thread(target=self._play, daemon=True).start()

    @property
    def busy(self):
        return self.waiting > 0

    def _count(self, n):
        with self.lock:
            self.waiting += n

    def say(self, text):
        if text.strip():
            self._count(1)
            self.words.put((self.turn, text, self.deep))

    def stop(self):
        self.turn += 1  # anything queued before this is skipped

    def _load(self):
        model, voices = self.folder / "kokoro-v1.0.onnx", self.folder / "voices-v1.0.bin"
        if not (model.exists() and voices.exists()):
            return None
        from kokoro_onnx import Kokoro
        k = Kokoro(str(model), str(voices))
        k.create("Ready.", voice="am_fenrir", lang="en-us")  # the first run is slow, so do it now
        return k

    def _make(self):
        try:
            human = self._load() if self.folder else None
        except Exception:
            logging.exception("human voice")
            human = None
        while True:
            turn, text, deep = self.words.get()
            sound = None
            voice = self.voice
            if human and voice and turn == self.turn:
                try:
                    sound = human.create(text, voice=voice, speed=1.18 if deep else 1.0,
                                         lang="en-gb" if voice[0] == "b" else "en-us")
                    sound = deepen(*sound, deep) if deep else sound
                except Exception:
                    logging.exception("human voice")
            self.sounds.put((turn, text, deep, sound))

    def _play(self):
        try:
            import comtypes, comtypes.client
            comtypes.CoInitialize()
            windows = comtypes.client.CreateObject("SAPI.SpVoice")
            windows.Rate = self.rate
        except Exception:
            windows = None
        while True:
            turn, text, deep, sound = self.sounds.get()
            try:
                if turn == self.turn and not (sound and self._play_sound(turn, *sound)) and windows:
                    if deep:  # 8 means the text has tags in it
                        windows.Speak(f'<pitch absmiddle="{-10 if deep < 0.8 else -5}">{html.escape(text)}</pitch>', 1 | 8)
                    else:
                        windows.Speak(text, 1 | 16)  # in the background, as plain text
                    while not windows.WaitUntilDone(50):
                        if turn != self.turn:
                            windows.Speak("", 3)
                            break
            except Exception:
                logging.exception("speaking")
            if self.sounds.empty() and self.words.empty():
                time.sleep(0.2)
            self._count(-1)

    def _play_sound(self, turn, samples, rate):
        try:
            import sounddevice as sd
            samples = np.asarray(samples, dtype="float32").reshape(-1, 1)
            with AUDIO:
                if time.time() - self.last_sound > 5:
                    refresh_devices(sd)
                stream = sd.OutputStream(samplerate=rate, channels=1, dtype="float32")
            with stream as out:
                for i in range(0, len(samples), rate // 20):
                    if turn != self.turn:
                        out.abort()
                        return True
                    part = samples[i:i + rate // 20]
                    self.level = min(1.0, float(np.sqrt(np.mean(part ** 2))) * 7)
                    out.write(part)
            return True
        except Exception:
            logging.exception("playing")
            return False
        finally:
            self.level, self.last_sound = None, time.time()


def after_name(text, name):
    """The words after the assistant's name; None when the name wasn't said first."""
    m = re.match(rf"\W*(?:(?:hey|ok|okay|hi)\W+)?{re.escape(name)}(?![a-z])\W*(.*)", text, re.I | re.S)
    if m:
        return m[1].strip()
    # Speech recognition may spell the name differently, such as "Zetta".
    m = re.match(r"\W*(?:(?:hey|ok|okay|hi)\W+)?(\w+)\W*(.*)", text, re.I | re.S)
    if m and difflib.SequenceMatcher(None, m[1].lower(), name.lower()).ratio() > 0.76:
        return m[2].strip()
    return None


class Segmenter:
    """Cuts a stream of sound blocks into spoken phrases."""
    def __init__(self):
        self.floor, self.before, self.phrase, self.quiet = 0.004, [], [], 0

    def feed(self, block):
        level = float(np.sqrt(np.mean(block ** 2)))
        loud = level > max(0.01, self.floor * 3)
        if not self.phrase:
            if not loud:
                self.floor = 0.95 * self.floor + 0.05 * level
                self.before = (self.before + [block])[-4:]
                return None
            self.phrase, self.before, self.quiet = self.before + [block], [], 0
            return None
        self.phrase.append(block)
        self.quiet = 0 if loud else self.quiet + 1
        if self.quiet >= 8 or len(self.phrase) >= 150:
            if len(self.phrase) >= 150:  # steady noise, so raise the floor
                self.floor = max(self.floor, level)
            out, self.phrase = np.concatenate(self.phrase), []
            return out
        return None


class Ears:
    def __init__(self, cfg, speaker, on_text, on_problem):
        self.cfg, self.speaker, self.on_text, self.on_problem = cfg, speaker, on_text, on_problem
        self.level, self.holding, self.hands_free, self.awake_until = 0.0, False, False, 0
        self.held, self.stream, self.model, self.working = [], None, None, False
        self.loading = threading.Lock()
        self.me, self.learner = None, None  # my_voice.MyVoice, and who gets the recordings while he learns a voice
        self.jobs, self.cut, self.lock = queue.Queue(), Segmenter(), threading.Lock()
        threading.Thread(target=self._loop, daemon=True).start()

    def _open(self):
        import sounddevice as sd
        global mics_open
        with AUDIO:
            if self.stream is None:
                s = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK, callback=self._sound)
                s.start()
                self.stream, mics_open = s, 1

    def _close(self):
        if self.stream and not self.holding and not self.hands_free:
            s, self.stream = self.stream, None
            s.stop()
            s.close()
            global mics_open
            mics_open = 0
            self.level = 0

    def _sound(self, data, *_):
        block = data[:, 0].copy()
        self.level = float(np.sqrt(np.mean(block ** 2)))
        with self.lock:
            if self.holding:
                if len(self.held) < 600:
                    self.held.append(block)
            elif self.hands_free and not self.speaker.busy:
                phrase = self.cut.feed(block)
                if phrase is not None:
                    self.jobs.put((phrase, True))
            else:
                self.cut.phrase = []

    def hold(self):
        try:
            with self.lock:
                self.held, self.holding = [], True
            self._open()
        except Exception as e:
            self.holding = False
            self.on_problem(f"I can't use the microphone: {e}")

    def release(self):
        with self.lock:
            was, self.holding, held, self.held = self.holding, False, self.held, []
        self._close()
        if was and len(held) >= 5:
            self.jobs.put((np.concatenate(held), False))

    def set_hands_free(self, on):
        self.hands_free = on
        try:
            self._open() if on else self._close()
        except Exception as e:
            self.hands_free = False
            self.on_problem(f"I can't use the microphone: {e}")
        return self.hands_free

    def load(self):
        with self.loading:
            if self.model is None:
                from faster_whisper import WhisperModel
                self.model = WhisperModel(self.cfg["speech_model"], device="cpu", compute_type="int8")

    def hear(self, audio):
        self.load()
        parts, _ = self.model.transcribe(audio, beam_size=1, vad_filter=True, initial_prompt=self.cfg["name"] + ",")
        return " ".join(p.text.strip() for p in parts).strip()

    def whose(self, audio):
        try:
            return self.me.who(audio) if self.me and self.me.on else "me"
        except Exception:
            logging.exception("checking the voice")
            return "me"

    def why_silent(self, audio):
        try:
            import sounddevice as sd
            mic = sd.query_devices(kind="input")["name"]
        except Exception:
            mic = "your microphone"
        if float(np.abs(audio).max()) < 0.01:
            return (f"I heard only silence from {mic}. In Windows Settings, under System then Sound, "
                    "check that the right microphone is chosen and not muted.")
        return f"I heard sound from {mic}, but no words. Try again, a little closer."

    def _loop(self):
        while True:
            audio, need_name = self.jobs.get()
            self.working = not need_name
            if self.learner:
                try:
                    if not need_name:
                        self.learner(audio)
                except Exception as e:
                    logging.exception("learning a voice")
                    self.on_problem(f"I couldn't learn from that recording: {e}")
                self.working = False
                continue
            try:
                text = self.hear(audio)
            except Exception as e:
                self.on_problem(f"Speech recognition failed: {e}")
                continue
            finally:
                self.working = False
            if not text and not need_name:
                self.on_problem(self.why_silent(audio))
                continue
            said = after_name(text, self.cfg["name"])
            if need_name and said is None and time.time() > self.awake_until:
                continue
            self.awake_until = 0
            raw, text = text, text if said is None else said
            if not text and said is not None:
                self.awake_until = time.time() + 8
            if text or said is not None:
                self.on_text((text, raw, self.whose(audio)))
