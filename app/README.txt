ZETA - your free PC assistant
(His first name was Orion, so some files still use it.)

FIRST TIME
If setup stopped early, run Finish setup.bat again. It carries on where it left off.

THE APP
- Click his icon while he's running to open the big window. To remove him, use Installed apps in Windows Settings.

THE SMALL BAR
- Zeta starts as a bar at the top of the screen that stays above other windows.
- Drag it by the stars. Click the text to type. Hold Talk (or F9) to speak.
- Open shows the full window; Shrink brings the bar back.
- Right-click it to quit. To start in the full window, add "widget": false to config.json.

TRY
  Open Discord                      Set a timer for 10 minutes
  Volume 30                         Remind me at 5 pm to call Sam
  Take a screenshot                 Note: buy filament
  How is my PC doing                Explain black holes simply

SMARTER THINGS
  What's the weather in Chicago     What's in the news today
  Who invented the 3D printer       What's 450.6 / 12
  Remember that my dog is Max       What do you remember
  Think hard about ... (slower, for tricky questions)

VOICE
- Right-click the bar and pick Choose voice.

STYLE
- The small bar always uses Ribbon. For the big window, right-click the bar and pick
  Big window animation: Shuffle, Tide, Skyline, Comet,
  Fireflies or Ribbon. They move with Zeta's voice.
- The glowing orb appears whenever he talks.
- Say "brief me" for a status report. Zeta gives a short one when it starts.
  To stop that, add "briefing": false to config.json.

ONLINE BRAIN
- Right-click the bar, pick Online brain and paste an OpenRouter key to use a bigger free AI.
  He switches to the AI on this PC by himself when the online one is busy or used up.
- Your chats then go online. Never share the key or put it on GitHub.
- Ask "which AI are you using" to see who answered last.

CHANGING THE AI ON THIS PC
- Say "use Qwen" or "use Gemma". "Undo" always goes back to Gemma.

ON YOUR PHONE
- Right-click the bar and pick Use on my phone to turn it on and see the password.
- Run Connect my phone.bat once. It uses Tailscale, so only your own network can reach it.
- The PC has to be on, with Zeta running.

BATTLE MODE AND MYSTERY MODE
- Say "battle mode" (red and rude) or "mystery mode" (purple, and he doesn't know you).
  He fills the screen and refuses everything until he gets the code
  (battle_code in config.json). Reminders still go off.
- Keyboard not working? Click the number buttons for the digits in your code, then Enter.
- Stuck? Hold Esc for ten seconds. He only covers the screen: nothing is closed.
- It is for fun. To really lock the PC, press Windows + L.

PRIVACY
Speech and AI run on this PC. Notes and reminders are in %LOCALAPPDATA%\Orion.
Look-ups go to Wikipedia, Google News and Open-Meteo. Web searches open in your browser.
Things you ask it to remember are in memory.json in the folder above. Zeta must be running for reminders to go off.

CHANGING THINGS
Edit config.json in Notepad: name, talk_key (F1-F12), ai_model, hands_free, voice_rate.

REMOVE
Use Installed apps in Windows Settings, and pick Zeta.
- Only your voice: right-click the bar and choose Learn my voice. Read five sentences. After that, a voice that clearly
  isn't yours starts battle mode. Typing still works for anyone. 'Only my voice: on/off' in the same menu turns it off.
  It's for fun, not security: a recording of you, or someone who sounds like you, could fool it.
