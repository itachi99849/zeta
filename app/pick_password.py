"""Asks for the password that ends battle mode and mystery mode, and saves it in config.json."""
import json, re
from pathlib import Path

path = Path(__file__).with_name("config.json")
if not path.exists():
    print("Pick a secret password. It ends battle mode and mystery mode.")
    print("This is for fun, not security, so don't use a password from a real account.")
    while not re.fullmatch("[A-Za-z]{2,20}", word := input("One word, letters only: ").strip()):
        print("Use one word with only the letters A to Z.")
    while not re.fullmatch("[0-9]{3,8}", number := input("A number with 3 to 8 digits: ").strip()):
        print("Use 3 to 8 digits.")
    path.write_text(json.dumps({"name": "Zeta", "battle_code": word + number}, indent=2), encoding="utf-8")
    print(f"Saved. Your password is {word}{number}. If you ever get stuck, hold Esc for ten seconds.")
