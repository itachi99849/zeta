"""The Orion window."""
import ctypes, json, logging, math, queue, random, re, sys, threading, time, tkinter as tk
import numpy as np
from PIL import Image, ImageTk

import core
import phone

BG, PANEL, INK, SOFT, TRACE = "#0a35f0", "#0723a6", "#ffffff", "#cdd8ff", "#6f90ff"
GLOW, HALO, CORE = "#2f8bff", "#e07bff", "#fff4fb"  # the blue glow behind the stars, and the talking orb
COLOR = {"idle": "#dbe5ff", "listening": "#d6ff5e", "thinking": "#ffd447", "speaking": "#ffd9f6"}
THEMES = {
    "normal": dict(BG=BG, PANEL=PANEL, INK=INK, SOFT=SOFT, TRACE=TRACE, GLOW=GLOW, HALO=HALO, CORE=CORE, COLOR=COLOR,
                   PRESS="#1a45d8"),
    "battle": dict(BG="#a80012", PANEL="#66000b", INK="#fffafa", SOFT="#ffd2cd", TRACE="#ff7a66", GLOW="#ff3d2b",
                   HALO="#ff9f1c", CORE="#fff1cf", PRESS="#850010",
                   COLOR={"idle": "#ffd9d2", "listening": "#ffe14d", "thinking": "#ffb84d", "speaking": "#ffe6bf"}),
    "mystery": dict(BG="#3a0a78", PANEL="#220449", INK="#fdfaff", SOFT="#dcc8ff", TRACE="#a673ff", GLOW="#8a35ff",
                    HALO="#37e0b4", CORE="#effff8", PRESS="#2d0760",
                    COLOR={"idle": "#dcc8ff", "listening": "#a8ffdf", "thinking": "#ffc2f2", "speaking": "#d5fff0"})}
SHOW = core.DATA / "show.txt"
LABEL = {"idle": "Ready", "listening": "Listening", "thinking": "Thinking", "speaking": "Speaking"}


def skyline(i, x, y, t, v):
    return x, 45 - abs(math.sin(t * 5 + i * 1.7)) * 95 * v


def comet(i, x, y, t, v):
    p = t * 2.2 - x * 2.4
    return 0.5 + 0.46 * math.sin(p), math.sin(2 * p + 0.6) * (18 + 40 * v)


def fireflies(i, x, y, t, v):
    a = t * (1.5 + i % 4) + i * 2.4
    return x + math.cos(a) * 0.05 * (0.3 + v), y * 30 + math.sin(a) * 42 * v


def ribbon(i, x, y, t, v):
    u, side = (2 * x, 1) if x < 0.5 else (2 - 2 * x, -1)  # out along one strand, back along the other
    return u, math.sin(t * 4 + u * 9) * (8 + 46 * v) * side


def tide(i, x, y, t, v):
    return x, math.sin(t * 7 + x * 16) * 58 * v * math.sin(math.pi * x) + y * 10


STYLES = {"Tide": tide, "Skyline": skyline, "Comet": comet, "Fireflies": fireflies, "Ribbon": ribbon}


def rgb(color):
    return np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], dtype="float32")


class Glow:
    """Paints the glowing background of a star map, and the orb that drifts through it while Zeta talks."""
    def __init__(self, sky):
        self.sky, self.item, self.photo, self.size = sky, sky.create_image(0, 0, anchor="nw"), None, None
        self.strength, self.count, self.centered = 0.0, 0, False  # centered: a halo behind his face, not a loose orb

    def draw(self, talking, loud, height):
        self.strength += ((1.0 if talking else 0.0) - self.strength) * 0.15
        self.count += 1
        w, h = max(2, self.sky.winfo_width()), max(2, int(height))
        if self.size == (w, h) and self.strength < 0.02 and self.count % 8:
            return  # nothing much is moving, so save the processor
        if self.size != (w, h):
            self.size = (w, h)
            self.gw, self.gh = min(w, 240), min(h, 100)
            self.x, self.y = np.meshgrid(np.linspace(0, w, self.gw, dtype="float32"),
                                         np.linspace(0, h, self.gh, dtype="float32"))
            self.fade = np.clip(np.sin(np.pi * self.y / h), 0, 1) ** 0.6 * np.clip(np.sin(np.pi * self.x / w), 0, 1) ** 0.4
            self.photo = ImageTk.PhotoImage("RGB", (w, h))
            self.sky.itemconfig(self.item, image=self.photo)
        t = time.time()
        base = np.exp(-((self.x / w - 0.5) / 0.42) ** 2 - ((self.y / h - 0.5) / 0.34) ** 2)
        base = (base * self.fade * (0.8 + 0.2 * math.sin(t * 1.2)))[..., None]
        frame = rgb(BG) + (rgb(GLOW) - rgb(BG)) * base
        if self.strength >= 0.02:
            ox, oy = w * (0.5 + 0.33 * math.sin(t * 1.3)), h * (0.5 + 0.16 * math.sin(t * 2.1 + 0.5))
            r = h * (0.09 + 0.13 * loud)
            if self.centered:
                ox, oy, r = w / 2, h / 2, h * (0.2 + 0.1 * loud)
            d = np.hypot(self.x - ox, self.y - oy)
            halo = (np.exp(-(d / (r * 2.4)) ** 2) * self.fade * 0.85 * self.strength)[..., None]
            core_ = 0 * halo if self.centered else (1 / (1 + np.exp(np.clip((d - r) / (r * 0.16), -30, 30))) * self.strength)[..., None]
            frame += (rgb(HALO) - frame) * halo
            frame += (rgb(CORE) - frame) * core_
        image = Image.fromarray(frame.clip(0, 255).astype("uint8"))
        self.photo.paste(image.resize((w, h), Image.BILINEAR) if image.size != (w, h) else image)


class Face:
    """Zeta himself: he bobs, blinks, and moves his mouth with his voice."""
    def __init__(self, sky, size):
        self.sky, self.size, self.item, self.frames = sky, size, sky.create_image(0, 0), {}
        self.blink_at, self.shown = time.time() + 3, None

    def frame(self, mode, pose):
        if (mode, pose) not in self.frames:
            image = Image.open(core.HERE / "art" / f"{mode}_{pose}.png")
            self.frames[mode, pose] = ImageTk.PhotoImage(image.resize((self.size, self.size), Image.LANCZOS))
        return self.frames[mode, pose]

    def draw(self, state, loud, mode, height):
        now, pose = time.time(), "idle"
        if state == "speaking":
            beat = loud * (0.6 + 0.4 * math.sin(now * 17))
            pose = "talk2" if beat > 0.42 else "talk1" if beat > 0.14 else "idle"
        if now > self.blink_at:
            pose = "blink"
            if now > self.blink_at + 0.13:
                self.blink_at = now + random.uniform(2.2, 5.5)
        if self.shown != (mode, pose):
            self.shown = (mode, pose)
            self.sky.itemconfig(self.item, image=self.frame(mode or "normal", pose))
        lift = math.sin(now * (3.2 if state == "speaking" else 1.3)) * self.size * 0.018
        self.sky.coords(self.item, self.sky.winfo_width() / 2, height / 2 + lift)


class App:
    def __init__(self, root):
        self.root, self.cfg, self.inbox, self.work = root, core.load_config(), queue.Queue(), queue.Queue()
        self.name = self.cfg["name"]
        self.store = core.Store()
        self.skills = core.Skills(self.store, self.cfg["units"], self.name)
        self.turn, self.vitals, self.short_vitals = 0, "", "Ask me anything"
        self.mode, self.last_line, self.esc_since, self.failed = None, "", 0, False
        self.lines, self.partial, self.hush = [], "", False  # hush: the question came from the phone
        self.phone = phone.Phone(core.DATA, self.phone_state, lambda t: self.inbox.put(("phone", t)))
        if self.phone.wanted:
            try:
                self.phone.start()
            except OSError:
                logging.exception("phone page")
        self.brain = core.Brain(self.cfg, self.skills)
        self.thinking, self.key_down, self.button_down, self.ears, self.speaker = False, False, False, None, None
        self.style, self.was, self.loud = "Tide", "idle", 0.0
        self.style_file = core.DATA / "animation.txt"
        try:
            self.style_pick = self.style_file.read_text("utf-8").strip()
        except OSError:
            self.style_pick = "Shuffle"
        if self.style_pick not in STYLES:
            self.style_pick = "Shuffle"
        self.build()
        self.bar, self.cover = Bar(self), Cover(self)
        try:
            import voice
            self.voices, self.voice_file = voice.VOICES, core.DATA / "voice.txt"
            try:
                chosen = self.voice_file.read_text("utf-8").strip()
            except OSError:
                chosen = self.cfg["voice"]
            chosen = chosen if chosen in self.voices.values() else "am_fenrir"
            self.speaker = voice.Speaker(int(self.cfg["voice_rate"]), chosen, core.DATA / "voice")
            self.bar.add_voices(chosen)
            self.ears = voice.Ears(self.cfg, self.speaker, lambda t: self.inbox.put(("heard", t)),
                                   lambda p: self.inbox.put(("bot", p)))
        except Exception as e:
            logging.exception("voice")
            self.write(self.name, f"Voice isn't available ({e}). You can still type.")
        self.me, self.learn_win = None, None
        try:
            import my_voice
            self.me = my_voice.MyVoice(core.DATA)
            if self.ears:
                self.ears.me = self.me
        except Exception:
            logging.exception("voice check")
        key = str(self.cfg["talk_key"]).upper()
        self.vks = [0x6F + int(key[1:]) if key[:1] == "F" and key[1:].isdigit() else 0x78, 0xA3]  # 0xA3: Right Ctrl
        self.write(self.name, f"Hold Right Ctrl or {key} and speak, or type below.")
        if self.cfg["briefing"]:
            self.reply(self.skills.briefing())
        for job in (self.worker, self.clock, self.warm_up):
            threading.Thread(target=job, daemon=True).start()
        if self.cfg["hands_free"] and self.ears:
            self.toggle_hands()
        if self.cfg.get("widget", True):
            self.shrink()
        self.tick()

    def build(self):
        r = self.root
        r.title(self.name); r.configure(bg=BG); r.geometry("460x680"); r.minsize(380, 480)
        font = "Segoe UI"
        self.sky = tk.Canvas(r, height=190, bg=BG, highlightthickness=0)
        self.sky.pack(fill="x")
        self.glow = Glow(self.sky)
        random.seed(7)
        self.stars = [(i / 45, random.uniform(-1, 1), random.uniform(1.2, 3.8), random.random() * 6.3) for i in range(46)]
        self.trace = self.sky.create_line(0, 0, 0, 0, fill=TRACE)
        self.dots = [self.sky.create_oval(0, 0, 0, 0, width=0) for _ in self.stars]
        self.face, self.glow.centered = Face(self.sky, 176), True
        self.status = tk.Label(r, text="Ready", bg=BG, fg=SOFT, font=(font, 10))
        self.status.pack()
        self.readout = tk.Label(r, text="", bg=BG, fg=SOFT, font=("Consolas", 10))
        self.readout.pack(pady=(2, 8))
        bottom = tk.Frame(r, bg=BG)
        bottom.pack(side="bottom", fill="x", padx=16, pady=14)
        self.entry = tk.Entry(bottom, bg=PANEL, fg=INK, insertbackground=INK, relief="flat", font=(font, 12))
        self.entry.pack(fill="x", ipady=9)
        self.entry.bind("<Return>", self.typed)
        self.entry.focus()
        row = tk.Frame(bottom, bg=BG)
        row.pack(fill="x", pady=(10, 0))

        def button(text):
            b = tk.Button(row, text=text, bg=PANEL, fg=INK, activebackground="#1a45d8", activeforeground=INK,
                          relief="flat", bd=0, font=(font, 10), padx=4, pady=7)
            b.pack(side="left", expand=True, fill="x", padx=2)
            return b

        talk = button("Hold to talk")
        talk.bind("<ButtonPress-1>", lambda e: self.press(True))
        talk.bind("<ButtonRelease-1>", lambda e: self.press(False))
        self.hands = button("Hands-free: off")
        self.hands.config(command=self.toggle_hands)
        self.voice_btn = button("Voice: on" if self.cfg["speak_replies"] else "Voice: off")
        self.voice_btn.config(command=self.toggle_voice)
        button("Shrink").config(command=self.shrink)
        self.log = tk.Text(r, bg=BG, fg=INK, relief="flat", wrap="word", font=(font, 11), padx=18, state="disabled",
                           highlightthickness=0, spacing3=8, height=5)
        self.log.pack(fill="both", expand=True)
        self.log.tag_config("who", foreground=SOFT, font=(font, 9))

    def phone_state(self, since):  # runs on the phone page's threads
        lines = self.lines
        return {"last": lines[-1][0] if lines else 0, "lines": [{"who": w, "text": t} for n, w, t in lines[-60:] if n > since],
                "state": self.was, "mode": self.mode, "partial": self.partial}

    def online_brain(self):
        """A small window for the OpenRouter key. The key goes straight to a file on this PC."""
        w = tk.Toplevel(self.root, bg=BG, padx=22, pady=18)
        w.title("Online brain")
        w.attributes("-topmost", True)
        w.resizable(False, False)
        say = lambda t, size=10: tk.Label(w, text=t, bg=BG, fg=INK, font=("Segoe UI", size), justify="left", anchor="w",
                                          wraplength=420).pack(fill="x", pady=(0, 10))
        say("Online brain is " + ("on" if self.brain.key else "off"), 15)
        say("Paste an OpenRouter key to let me use a bigger free AI. Your questions, and the chat around them, then go online, "
            "and the company behind the model may keep them. Saved facts and notes stay on this PC.")
        box = tk.Entry(w, bg=PANEL, fg=INK, insertbackground=INK, relief="flat", font=("Segoe UI", 12), show="\u2022", width=44)
        box.pack(fill="x", ipady=8, pady=(0, 12))
        row = tk.Frame(w, bg=BG)
        row.pack(fill="x")

        def save(_=None):
            key = box.get().strip()
            if key.startswith("sk-or-") and " " not in key:
                self.brain.set_key(key)
                w.destroy()
                self.reply("Online brain on. If it's busy or out of free questions, I'll use the one on this PC.")
            else:
                box.delete(0, "end")
                w.title("That doesn't look like an OpenRouter key. They start with sk-or-")

        def off():
            self.brain.set_key("")
            w.destroy()
            self.reply("Online brain off, and the key is deleted. Everything stays on this PC.")

        for text, job in (("Save and turn on", save), ("Turn off and delete key", off)):
            tk.Button(row, text=text, command=job, bg=PANEL, fg=INK, relief="flat", bd=0, font=("Segoe UI", 10), padx=12,
                      pady=7).pack(side="left", padx=(0, 8))
        box.bind("<Return>", save)
        box.focus_force()

    def learn_voice(self):
        """A small window that teaches him one voice, from five sentences read out loud."""
        import my_voice
        if not (self.ears and self.me) or self.mode or self.learn_win:
            return
        w = self.learn_win = tk.Toplevel(self.root, bg=BG, padx=24, pady=20)
        w.title("Learn my voice")
        w.attributes("-topmost", True)
        w.resizable(False, False)
        w.protocol("WM_DELETE_WINDOW", self.stop_learning)
        label = lambda t, size: tk.Label(w, text=t, bg=BG, fg=INK, font=("Segoe UI", size), justify="left", anchor="w",
                                         wraplength=460, width=46 if size == 11 else 0)
        head, line, note = label("Getting ready", 11), label("", 17), label("The first time, I download a 26 MB file.", 11)
        for part in (head, line, note):
            part.pack(fill="x", pady=(0, 12))
        talk = tk.Label(w, text="Hold to talk", bg=PANEL, fg=INK, font=("Segoe UI", 12), padx=18, pady=9, cursor="hand2")
        prints = []

        def show(problem=""):  # on the window's own thread
            if self.learn_win is not w:
                return
            if len(prints) == len(my_voice.LINES):
                self.me.learn(prints)
                self.stop_learning()
                return self.reply("Got it. I know your voice now, and I only answer to you. Anyone else gets battle mode.")
            head.config(text=f"Sentence {len(prints) + 1} of {len(my_voice.LINES)}. Hold Right Ctrl, read this, then let go:")
            line.config(text=my_voice.LINES[len(prints)])
            note.config(text=problem or "Use your normal voice, in a quiet room. Only you should talk.")
            talk.pack(anchor="w")

        def heard(audio):  # on the listening thread
            if len(prints) >= len(my_voice.LINES):
                return
            speech = my_voice.speech_only(audio)
            problem = ""
            if len(speech) < 1.6 * my_voice.RATE:
                problem = "I didn't hear enough. Read the whole sentence, a little closer to the microphone."
            else:
                new = self.me.fingerprint(speech)
                if prints and float(new @ sum(prints)) / len(prints) < 0.4:
                    problem = "That sounded different from before. Please read it again."
                else:
                    prints.append(new)
            self.inbox.put(("call", lambda: show(problem)))

        def prepare():
            try:
                self.me.ready()
                self.ears.load()
            except Exception as e:
                logging.exception("voice check")
                text = f"I couldn't get ready: {e}. Check the internet, then try again."
                return self.inbox.put(("call", lambda: self.learn_win is w and note.config(text=text)))
            self.inbox.put(("call", start))

        def start():
            if self.learn_win is w:
                self.ears.learner = heard
                show()

        talk.bind("<ButtonPress-1>", lambda e: self.press(True))
        talk.bind("<ButtonRelease-1>", lambda e: self.press(False))
        threading.Thread(target=prepare, daemon=True).start()

    def stop_learning(self):
        if self.learn_win:
            self.ears.learner = None
            self.learn_win.destroy()
            self.learn_win = None

    def only_me(self, on=None):
        """Turn the voice check on or off. With nothing learned yet, learn first."""
        if not self.me:
            return self.reply("I can't check voices right now.")
        on = not self.me.on if on is None else on
        if on and self.me.me is None:
            return self.learn_voice()
        self.me.turn(on)
        self.reply("I only answer to your voice now. Anyone else gets battle mode." if on else "I'll listen to everyone again.")

    def stranger(self, text):
        """Someone else is talking, so he goes into battle mode."""
        if self.mode:
            return self.refuse()
        self.turn += 1
        self.speaker.stop()
        self.write("Someone else", text)
        self.set_mode("battle")
        self.reply("You're not my master. Battle mode. Give me the password, or walk away.")

    def use_phone(self):
        if self.phone.server:
            self.phone.stop()
            return self.reply("The phone page is off, and every phone is signed out.")
        try:
            self.phone.start()
        except OSError as e:
            return self.reply(f"The phone page couldn't start: {e}")
        self.write(self.name, "The phone page is on. Run Connect my phone once to get the address.")
        self.bar.message(f"The phone page is on. Your phone password is:\n{self.phone.password}\n"
                         "Run Connect my phone in my folder to get the address. Click here to hide this.", keep=True)

    def write(self, who, text):
        self.partial = ""
        self.lines = (self.lines + [((self.lines[-1][0] if self.lines else 0) + 1, who, text)])[-200:]
        self.log.config(state="normal")
        self.log.insert("end", who + "\n", "who")
        self.log.insert("end", text + "\n")
        self.log.config(state="disabled")
        self.log.see("end")

    def shrink(self):
        self.root.withdraw()
        self.bar.show()

    def expand(self):
        self.bar.hide()
        self.root.deiconify()
        self.root.lift()
        self.entry.focus_force()

    def reply(self, text):
        self.write(self.name, text)
        self.bar.message(text)
        self.cover.message(text)
        if self.speaker and self.cfg["speak_replies"] and not self.hush:
            self.speaker.say(text)

    def typed(self, _=None):
        text = self.entry.get().strip()
        self.entry.delete(0, "end")
        if text:
            self.submit(text)

    def set_mode(self, mode):
        """Lock into 'battle' or 'mystery' mode, or go back to normal with None."""
        self.stop_learning()
        if not mode:
            self.cover.hide()
        self.recolor(THEMES[self.mode or "normal"], THEMES[mode or "normal"])
        if mode:
            self.small = self.bar.shown
            self.bar.hide()
            self.root.withdraw()
            self.cover.show(core.MODES[mode]["title"])
        elif self.small:
            self.shrink()
        else:
            self.expand()
        self.mode = mode
        if self.speaker:
            self.speaker.deep = core.MODES[mode]["deep"] if mode else None

    def recolor(self, old, new):
        swap = {old[k].lower(): new[k] for k in new if k != "COLOR"}
        globals().update({k: v for k, v in new.items() if k != "PRESS"})
        todo = [self.root]
        while todo:
            w = todo.pop()
            todo += w.winfo_children()
            for option in ("background", "foreground", "activebackground", "activeforeground", "insertbackground",
                           "highlightbackground", "highlightcolor"):
                try:
                    color = str(w.cget(option)).lower()
                except tk.TclError:
                    continue
                if color in swap:
                    w.config(**{option: swap[color]})
        self.sky.itemconfig(self.trace, fill=TRACE)
        self.bar.sky.itemconfig(self.bar.trace, fill=TRACE)
        self.log.tag_config("who", foreground=SOFT)

    def refuse(self):
        m = core.MODES[self.mode]
        self.last_line = random.choice([t for t in m["lines"] if t != self.last_line])
        self.reply(m["start"] + self.last_line)

    def submit(self, text, raw=None, hush=False):
        self.hush = hush
        unlock = bool(self.mode) and core.is_code(raw or text, self.cfg["battle_code"])
        self.write("You", "********" if unlock else text)
        self.bar.message("")
        self.turn += 1  # drops an answer that is still being written
        if self.speaker:
            self.speaker.stop()
        mode = None if self.mode else core.wants_mode(text, self.name)
        ask = None if self.mode else re.sub(r"[^a-z ]", "", text.lower()).strip()
        if unlock:
            goodbye = core.MODES[self.mode]["off"]
            self.set_mode(None)
            self.reply(goodbye)
        elif mode:
            self.set_mode(mode)
            self.reply(core.MODES[mode]["on"])
        elif self.mode:
            if text.lower().strip(" .!") not in ("stop", "stop talking", "quiet"):
                self.refuse()
        elif ask in ("learn my voice", "recognize my voice", "remember my voice", "relearn my voice"):
            self.learn_voice()
        elif ask in ("only listen to me", "only listen to my voice", "only answer to me", "recognize only my voice",
                     "only recognize my voice"):
            self.only_me(True)
        elif ask in ("listen to everyone", "listen to everybody", "listen to anyone"):
            self.only_me(False)
        elif text.lower().strip(" .!") not in ("stop", "stop talking", "quiet", "never mind"):
            self.work.put((self.turn, text))

    def press(self, down):
        if self.ears:
            if down:
                self.speaker.stop()
                self.wake()
                self.ears.hold()
            else:
                self.ears.release()

    def pick_style(self, name):
        self.style_pick, self.was = name, "idle"
        self.style_file.write_text(name, "utf-8")
        if self.speaker:
            self.speaker.stop()
            self.speaker.say("Shuffle it is. A new look every time I speak." if name == "Shuffle"
                             else f"This one is called {name}. I think it suits me.")

    def pick_voice(self, name):
        self.speaker.stop()
        self.speaker.voice = self.voices[name]
        self.voice_file.write_text(self.voices[name], "utf-8")
        self.speaker.say("Hi, this is how I sound now.")

    def wake(self):
        """Reload the model as soon as the user starts, if LM Studio has put it to sleep."""
        threading.Thread(target=self.brain.warm, daemon=True).start()

    def toggle_hands(self):
        if self.ears:
            on = self.ears.set_hands_free(not self.ears.hands_free)
            self.hands.config(text="Hands-free: " + ("on" if on else "off"))
            if on:
                self.write(self.name, f"I'm listening for my name. Try: {self.name}, what time is it?")

    def toggle_voice(self):
        self.cfg["speak_replies"] = not self.cfg["speak_replies"]
        self.voice_btn.config(text="Voice: " + ("on" if self.cfg["speak_replies"] else "off"))
        if self.speaker and not self.cfg["speak_replies"]:
            self.speaker.stop()

    # ---------- background threads: they only talk to the window through the inbox ----------
    def worker(self):
        while True:
            turn, text = self.work.get()
            self.thinking = True
            try:
                asks = re.fullmatch(r"(?:which|what) (?:ai|ai model|model|brain)(?: are you| is this| do you)?(?: using| use| on| running)?[?. ]*",
                                    text.strip(), re.I)
                swap = re.fullmatch(r"(?:use|switch to|go back to|change to) (?:the )?(qwen|gemma)(?: model)?[. !]*|undo[. !]*",
                                    text.strip(), re.I)
                answer = (self.brain.who() if asks else self.brain.pick_model((swap[1] or "gemma").lower()) if swap
                          else self.skills.quick(text))
                if not answer:
                    said = []

                    def part(sentence):
                        said.append(sentence)
                        self.thinking = False
                        self.inbox.put(("part", (turn, sentence, " ".join(said))))

                    answer = self.brain.ask(text, part, lambda: turn != self.turn)
                    if said:
                        self.thinking = False
                        self.inbox.put(("done", (turn, answer)))
                        continue
            except Exception as e:
                logging.exception("request")
                answer = f"Something went wrong: {e}"
            self.thinking = False
            if answer:
                self.inbox.put(("bot", answer))

    def warm_up(self):
        if self.ears:
            try:
                self.ears.load()
            except Exception:
                logging.exception("speech model")
        if self.me and self.me.on:
            try:
                self.me.ready()
            except Exception:
                logging.exception("voice check")
        self.skills.load_apps()
        if self.brain.online:
            return
        for wait in (3, 6, 10, 15, 0):  # LM Studio can take a while after sign-in
            problem = self.brain.connect()
            if not problem:
                return self.brain.warm()
            time.sleep(wait)
        self.inbox.put(("quiet", problem))

    def clock(self):
        while True:
            for i in self.store.due():
                late = time.time() - i["due"] > 90
                text = "Your timer is done." if i["text"].lower() == "timer" else "Reminder: " + i["text"] + "."
                self.inbox.put(("alert", ("While I was off: " if late else "") + text))
            try:
                self.vitals, self.short_vitals = self.skills.vitals()
            except Exception:
                pass  # the readout is only decoration
            time.sleep(1)

    def tick(self):
        """Runs about 30 times a second. An error is logged, and never stops the next round."""
        try:
            self.step()
        except Exception:
            if not self.failed:
                logging.exception("main loop")
            self.failed = True
        self.root.after(33, self.tick)

    def step(self):
        if sys.platform == "win32":
            down = any(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000 for vk in self.vks)
            if down != self.key_down:
                self.key_down = down
                self.press(down)
            if self.mode:  # the emergency exit: hold Esc for ten seconds
                if not ctypes.windll.user32.GetAsyncKeyState(0x1B) & 0x8000:
                    self.esc_since = time.time()
                elif time.time() - self.esc_since > 10:
                    self.set_mode(None)
                    self.reply("Emergency exit. Back to normal.")
            else:
                self.esc_since = time.time()
        if SHOW.exists():  # someone clicked the Zeta icon while he was already running
            SHOW.unlink(missing_ok=True)
            if not self.mode:
                self.expand()
        while not self.inbox.empty():
            kind, text = self.inbox.get()
            if kind == "phone":
                self.submit(text, text, hush=True)
            elif kind == "heard":
                self.hush = False
                text, raw, whose = text
                if whose == "other":
                    self.stranger(raw)
                elif whose == "unsure" and text and not self.mode and text.lower().strip(" .!") not in ("stop", "stop talking"):
                    self.write("You", text)
                    self.reply("I'm not sure that's you. Say it again, a little longer.")
                elif text:
                    self.submit(text, raw)
                else:
                    self.refuse() if self.mode else self.reply("Yes?")
            elif kind == "call":
                text()
            elif kind == "part":
                turn, sentence, so_far = text
                if turn == self.turn:
                    self.bar.message(so_far)
                    self.partial = so_far
                    if self.speaker and self.cfg["speak_replies"] and not self.hush:
                        self.speaker.say(sentence)
            elif kind == "done":
                if text[0] == self.turn and text[1]:
                    self.write(self.name, text[1])
                    self.bar.message(text[1])
            elif kind == "quiet":
                self.write(self.name, text)
                self.bar.message(text)
            else:
                if kind == "alert":
                    self.hush = False
                    self.root.bell()
                    if not self.bar.shown and not self.mode:
                        self.root.deiconify()
                        self.root.lift()
                self.reply(text)
        self.draw()

    def draw(self):
        state = ("listening" if self.ears and self.ears.holding else "thinking" if self.thinking or (self.ears and self.ears.working)
                 else "speaking" if self.speaker and self.speaker.busy else "idle")
        if state == "speaking":
            if self.was != "speaking":
                self.style = (random.choice([s for s in STYLES if s != self.style]) if self.style_pick == "Shuffle"
                              else self.style_pick)
            known = self.speaker.level
            target = 0.45 + 0.35 * math.sin(time.time() * 6) if known is None else known
            self.loud += (target - self.loud) * 0.35
        self.was = state
        if self.cover.win:
            self.cover.draw(state)
        elif self.bar.shown:
            self.bar.glow.draw(state == "speaking", self.loud, self.bar.px(46))
            pulse = self.bar.glow.strength * (0.35 + 0.65 * self.loud)
            edge = rgb(GLOW) + (rgb(CORE) - rgb(GLOW)) * pulse
            self.bar.win.config(highlightbackground="#%02x%02x%02x" % tuple(int(c) for c in edge.clip(0, 255)))
            self.paint(self.bar.sky, self.bar.trace, self.bar.dots, state, self.bar.px(46), 0.3 * self.bar.scale, 0.5 * self.bar.scale, 8, "Ribbon")
            self.bar.tick(state)
        else:
            self.glow.draw(state == "speaking", self.loud, 190)
            self.show_face(self, state, self.face, 190)
            self.paint(self.sky, self.trace, self.dots, state, 200, 1, 1, 30)
            self.status.config(text=LABEL[state], fg=COLOR[state] if state != "idle" else SOFT)
            self.readout.config(text=self.vitals)

    def show_face(self, owner, state, face, height):
        """Draw his face, or carry on without it if the pictures are missing."""
        if face:
            try:
                face.draw(state, self.loud, self.mode, height)
            except OSError:
                owner.face = None
                owner.glow.centered = False

    def paint(self, sky, trace, dots, state, height, k, dot_k, pad, style=None):
        t, w, mid = time.time(), sky.winfo_width(), height / 2
        level, path = min(1, (self.ears.level if self.ears else 0) * 12), []
        for dot, (x, y, size, phase) in zip(dots, self.stars[::len(self.stars) // len(dots)]):
            wave = 0
            if state == "listening":
                wave, y = math.sin(t * 9 + phase) * 55 * level, y * .5
            elif state == "thinking":
                wave, y = math.sin(t * 4 + x * 9) * 26, y * .25
            elif state == "speaking":
                x, wave = STYLES[style or self.style](len(path) // 2, x, y, t, self.loud)
                y = 0
            elif style:  # the small bar keeps a slow, calm version while it waits
                x, wave = STYLES[style](len(path) // 2, x, y, t * 0.3, 0.3)
                y = 0
            px, s = pad + x * (w - 2 * pad), size * dot_k
            py = mid + (y * 60 + wave + math.sin(t * .7 + phase) * 4) * k
            sky.coords(dot, px - s, py - s, px + s, py + s)
            sky.itemconfig(dot, fill=COLOR[state])
            path += [px, py]
        sky.coords(trace, *path)


def take_keyboard(window, entry):
    """Bring a window to the front with the keyboard, even when another program had it."""
    if sys.platform == "win32":
        u = ctypes.windll.user32
        u.GetForegroundWindow.restype = ctypes.c_void_p
        u.GetAncestor.restype = ctypes.c_void_p
        u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        u.SetForegroundWindow.argtypes = u.BringWindowToTop.argtypes = [ctypes.c_void_p]
        u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        top = u.GetAncestor(window.winfo_id(), 2)
        front = u.GetForegroundWindow()
        if front != top:
            # Windows only lets the program in front hand the keyboard over, so join its input for a moment.
            mine, other = ctypes.windll.kernel32.GetCurrentThreadId(), u.GetWindowThreadProcessId(front, None) if front else 0
            joined = bool(other) and other != mine and u.AttachThreadInput(mine, other, True)
            try:
                u.BringWindowToTop(top)
                u.SetForegroundWindow(top)
            finally:
                if joined:
                    u.AttachThreadInput(mine, other, False)
    entry.focus_force()


def has_keyboard(window):
    if sys.platform != "win32":
        return window.focus_get() is not None
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = u.GetAncestor.restype = ctypes.c_void_p
    u.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    return u.GetForegroundWindow() == u.GetAncestor(window.winfo_id(), 2)


class Cover:
    """Fills every screen in battle and mystery mode. It only covers things: nothing behind it is closed or changed."""
    def __init__(self, app):
        self.app, self.win, self.count, self.opened, self.noted = app, None, 0, 0, True

    def show(self, title):
        w = self.win = tk.Toplevel(self.app.root, bg=BG, cursor="arrow")
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        wide, tall, left, top = w.winfo_screenwidth(), w.winfo_screenheight(), 0, 0
        full_w, full_h = wide, tall
        if sys.platform == "win32":  # all monitors together
            left, top, full_w, full_h = (ctypes.windll.user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))
        w.geometry(f"{full_w}x{full_h}{left:+d}{top:+d}")
        w.protocol("WM_DELETE_WINDOW", lambda: None)
        main = tk.Frame(w, bg=BG)  # the main screen, where everything is shown
        main.place(x=-left, y=-top, width=wide, height=tall)
        k = self.k = min(wide / 1920, tall / 1080)
        size = lambda n: max(9, round(n * k))
        tk.Label(main, text=title, bg=BG, fg=INK, font=("Segoe UI Semibold", size(44))).place(relx=.5, rely=.13, anchor="center")
        self.high = round(460 * k)
        self.sky = tk.Canvas(main, bg=BG, highlightthickness=0)
        self.sky.place(relx=.5, rely=.4, anchor="center", width=min(wide, round(1500 * k)), height=self.high)
        self.glow = Glow(self.sky)
        self.trace = self.sky.create_line(0, 0, 0, 0, fill=TRACE)
        self.dots = [self.sky.create_oval(0, 0, 0, 0, width=0) for _ in self.app.stars]
        self.face, self.glow.centered = Face(self.sky, round(430 * k)), True
        self.words = tk.Label(main, bg=BG, fg=INK, font=("Segoe UI", size(24)), wraplength=round(1200 * k), justify="center")
        self.words.place(relx=.5, rely=.69, anchor="center")
        self.entry = tk.Entry(main, bg=PANEL, fg=INK, insertbackground=INK, relief="flat", font=("Segoe UI", size(20)),
                              justify="center", show="\u2022")
        self.entry.place(relx=.5, rely=.815, anchor="center", width=round(460 * k), height=round(62 * k))
        self.entry.bind("<Return>", self.send)
        w.bind("<Button-1>", lambda e: take_keyboard(w, self.entry))  # a click anywhere gets the keyboard
        pad = tk.Frame(main, bg=BG)  # number buttons, so the mouse alone is enough
        pad.place(relx=.5, rely=.885, anchor="center")
        for n in "1234567890":
            self.key(pad, n, lambda n=n: self.entry.insert("end", n), size(15))
        self.key(pad, "Clear", lambda: self.entry.delete(0, "end"), size(13))
        self.key(pad, "Enter", self.send, size(13))
        talk = tk.Label(main, text="Hold to talk", bg=PANEL, fg=INK, font=("Segoe UI", size(14)), cursor="hand2")
        talk.place(relx=.5, rely=.94, anchor="center", width=round(200 * k), height=round(48 * k))
        talk.bind("<ButtonPress-1>", lambda e: self.app.press(True))
        talk.bind("<ButtonRelease-1>", lambda e: self.app.press(False))
        self.status = tk.Label(main, text="", bg=BG, fg=SOFT, font=("Segoe UI", size(14)))
        self.status.place(relx=.5, rely=.98, anchor="center")
        self.opened, self.noted = time.time(), False
        w.update_idletasks()
        w.deiconify()  # Windows only gives the keyboard to a window that is already on screen
        take_keyboard(w, self.entry)

    def key(self, pad, text, job, size):
        b = tk.Label(pad, text=text, bg=PANEL, fg=INK, font=("Segoe UI", size), padx=round(13 * self.k), pady=round(5 * self.k),
                     cursor="hand2")
        b.pack(side="left", padx=round(3 * self.k))
        b.bind("<ButtonRelease-1>", lambda e: job())

    def hide(self):
        if self.win:
            self.win.destroy()
            self.win = None

    def message(self, text):
        if self.win:
            self.words.config(text=text)

    def send(self, _=None):
        text = self.entry.get().strip()
        self.entry.delete(0, "end")
        code = self.app.cfg["battle_code"]
        if text.isdigit() and text == re.sub(r"\D", "", code):  # the number buttons have no letters
            text = code
        if text:
            self.app.submit(text)

    def draw(self, state):
        self.count += 1
        if self.count % 15 == 0 and not has_keyboard(self.win):  # get back in front, and get the keyboard back
            self.win.lift()
            take_keyboard(self.win, self.entry)
        if not self.noted and time.time() - self.opened > 3:
            self.noted = True
            logging.warning("full screen: keyboard %s", has_keyboard(self.win))
        if self.count % 3 == 0:
            self.glow.draw(state == "speaking", self.app.loud, self.high)
        self.app.show_face(self, state, self.face, self.high)
        self.app.paint(self.sky, self.trace, self.dots, state, self.high, 2.2 * self.k, 1.8 * self.k, round(90 * self.k))
        self.status.config(text="Enter the password, or hold Right Ctrl and say it" if state == "idle" else LABEL[state])


class Bar:
    """The small bar that floats above other windows."""
    WIDTH, HEIGHT = 420, 46

    def __init__(self, app):
        self.app, self.shown, self.until, self.text = app, False, 0, ""
        self.scale = max(1, app.root.winfo_fpixels("1i") / 96)
        self.place_file = core.DATA / "widget.json"
        w = self.win = tk.Toplevel(app.root, bg=BG, highlightthickness=2, highlightbackground=GLOW, highlightcolor=GLOW)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        font, px = "Segoe UI", self.px
        self.row = tk.Frame(w, bg=BG, height=px(self.HEIGHT), width=px(self.WIDTH))
        self.row.pack_propagate(False)
        self.row.pack(fill="x")
        self.sky = tk.Canvas(self.row, width=px(96), height=px(46), bg=BG, highlightthickness=0, cursor="fleur")
        self.sky.pack(side="left")
        self.glow = Glow(self.sky)
        self.trace = self.sky.create_line(0, 0, 0, 0, fill=TRACE)
        self.dots = [self.sky.create_oval(0, 0, 0, 0, width=0) for _ in range(23)]

        def button(text, width):
            b = tk.Label(self.row, text=text, bg=PANEL, fg=INK, font=(font, 9), width=width, cursor="hand2")
            b.pack(side="right", padx=(0, px(7)), pady=px(9), fill="y")
            return b

        button("Open", 6).bind("<Button-1>", lambda e: app.expand())
        talk = button("Talk", 6)
        talk.bind("<ButtonPress-1>", lambda e: app.press(True))
        talk.bind("<ButtonRelease-1>", lambda e: app.press(False))
        self.entry = tk.Entry(self.row, bg=BG, fg=SOFT, insertbackground=INK, relief="flat", font=(font, 11),
                              highlightthickness=0)
        self.entry.pack(side="left", fill="both", expand=True, padx=(px(4), px(8)))
        self.hint = True
        self.show_hint("Ready")
        self.entry.bind("<Button-1>", self.start_typing)
        self.entry.bind("<Return>", self.send)
        self.entry.bind("<Escape>", lambda e: self.stop_typing())
        self.entry.bind("<FocusOut>", lambda e: None if self.entry.get().strip() and not self.hint else self.stop_typing())
        self.answer = tk.Label(w, bg=BG, fg=INK, font=(font, 10), justify="left", anchor="w",
                               wraplength=px(self.WIDTH - 28), padx=px(14))
        self.answer.bind("<Button-1>", lambda e: self.message(""))
        self.sky.bind("<ButtonPress-1>", self.grab)
        self.sky.bind("<B1-Motion>", self.drag)
        self.sky.bind("<ButtonRelease-1>", self.drop)
        self.sky.bind("<Double-Button-1>", lambda e: app.expand())
        self.menu = tk.Menu(w, tearoff=0)
        self.menu.add_command(label="Open full window", command=app.expand)
        self.menu.add_command(label="Hands-free on/off", command=app.toggle_hands)
        self.menu.add_command(label="Voice on/off", command=app.toggle_voice)
        looks, self.look = tk.Menu(self.menu, tearoff=0), tk.StringVar(value=app.style_pick)
        for n in ["Shuffle", *STYLES]:
            looks.add_radiobutton(label=n, value=n, variable=self.look, command=lambda n=n: app.pick_style(n))
        self.menu.add_cascade(label="Big window animation", menu=looks)
        self.menu.add_command(label="Learn my voice...", command=app.learn_voice)
        self.menu.add_command(label="Only my voice: on/off", command=app.only_me)
        self.menu.add_command(label="Online brain...", command=app.online_brain)
        self.menu.add_command(label="Use on my phone: on/off", command=app.use_phone)
        self.menu.add_separator()
        self.menu.add_command(label="Quit " + app.name, command=app.root.destroy)
        for part in (self.sky, self.answer, self.entry, self.row):
            part.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))

    def add_voices(self, chosen):
        self.choice = tk.StringVar(value=next(n for n, v in self.app.voices.items() if v == chosen))
        sub = tk.Menu(self.menu, tearoff=0)
        for n in self.app.voices:
            sub.add_radiobutton(label=n, value=n, variable=self.choice, command=lambda n=n: self.app.pick_voice(n))
        self.menu.insert_cascade(1, label="Choose voice", menu=sub)

    def px(self, n):
        return round(n * self.scale)

    def show(self):
        w, wide, tall = self.win, self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        try:
            self.x, self.y = json.loads(self.place_file.read_text())
            left, top, vw, vh = w.winfo_vrootx(), w.winfo_vrooty(), w.winfo_vrootwidth(), w.winfo_vrootheight()
            if not (left <= self.x <= left + vw - 100 and top <= self.y <= top + vh - 40):
                raise ValueError
        except (OSError, ValueError, TypeError):
            self.x, self.y = (wide - self.px(self.WIDTH)) // 2, self.px(8)
        self.shown = True
        w.deiconify()
        self.fit()
        if sys.platform == "win32":  # rounded corners on Windows 11
            try:
                w.update_idletasks()
                handle = ctypes.windll.user32.GetParent(w.winfo_id()) or w.winfo_id()
                ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 33, ctypes.byref(ctypes.c_int(2)), 4)
            except OSError:
                pass

    def hide(self):
        self.shown = False
        self.win.withdraw()

    def fit(self):
        self.win.update_idletasks()
        tall = 4 + self.px(self.HEIGHT) + (self.answer.winfo_reqheight() + self.px(12) if self.text else 0)
        self.win.geometry(f"{self.px(self.WIDTH)}x{tall}+{self.x}+{self.y}")

    def message(self, text, keep=False):
        self.text = text if len(text) <= 420 else text[:420].rsplit(" ", 1)[0] + "... (Open shows the rest)"
        self.until = float("inf") if keep else time.time() + 6 + len(self.text) / 15
        self.answer.config(text=self.text)
        self.answer.pack(fill="x") if self.text else self.answer.pack_forget()
        if self.shown:
            self.fit()

    def tick(self, state):
        if self.hint and self.entry.get() != self.words(state):
            self.show_hint(self.words(state))
        if self.text and time.time() > self.until and state == "idle":
            self.message("")

    def words(self, state):
        return self.app.short_vitals if state == "idle" else LABEL[state]

    def show_hint(self, text):
        self.entry.delete(0, "end")
        self.entry.insert(0, text)
        self.entry.config(fg=SOFT)

    def start_typing(self, _=None):
        if self.hint:
            self.hint = False
            self.entry.delete(0, "end")
            self.entry.config(fg=INK)
        self.entry.focus_force()
        self.app.wake()

    def stop_typing(self):
        self.hint = True
        self.show_hint(self.words("idle"))
        self.sky.focus_set()

    def send(self, _=None):
        text = "" if self.hint else self.entry.get().strip()
        self.stop_typing()
        if text:
            self.app.submit(text)

    def grab(self, e):
        self.from_x, self.from_y = e.x_root - self.x, e.y_root - self.y

    def drag(self, e):
        self.x, self.y = e.x_root - self.from_x, e.y_root - self.from_y
        self.win.geometry(f"+{self.x}+{self.y}")

    def drop(self, _):
        try:
            self.place_file.write_text(json.dumps([self.x, self.y]))
        except OSError:
            pass


def main():
    core.DATA.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=core.DATA / "orion.log", level=logging.WARNING)
    if sys.platform == "win32":
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        main.mutex = k.CreateMutexW(None, False, "OrionAssistant")
        if ctypes.get_last_error() == 183:  # already running, so just bring him up
            SHOW.write_text("show")
            return
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Zeta.Assistant")  # his own taskbar icon
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except OSError:
            pass
    SHOW.unlink(missing_ok=True)
    root = tk.Tk()
    try:
        root.iconbitmap(default=str(core.HERE / "zeta.ico"))
    except tk.TclError:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("start")
        raise
