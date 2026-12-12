import hashlib
import hmac
import os
import getpass
from pathlib import Path
from config import DEFAULT_CONFIG

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PHRASE_FILE = PROJECT_ROOT / DEFAULT_CONFIG.passphrase_file


def setup_passphrase():
    phrase = getpass.getpass("Create secret phrase: ").strip()

    if len(phrase.split()) < 3:
        print("Use at least 3 words.")
        return False

    confirm = getpass.getpass("Confirm secret phrase: ").strip()

    if phrase != confirm:
        print("Phrases do not match.")
        return False

    salt = os.urandom(16)
    hashed = hashlib.pbkdf2_hmac("sha256", phrase.encode(), salt, 200000)

    with open(PHRASE_FILE, "wb") as file:
        file.write(salt + hashed)

    os.chmod(PHRASE_FILE, 0o600)
    print("OWNER PASSPHRASE CREATED.")
    return True


def verify_passphrase(phrase):
    if not os.path.exists(PHRASE_FILE):
        return False

    with open(PHRASE_FILE, "rb") as file:
        data = file.read()

    salt, stored_hash = data[:16], data[16:]

    entered_hash = hashlib.pbkdf2_hmac("sha256", phrase.strip().encode(), salt, 200000)

    return hmac.compare_digest(stored_hash, entered_hash)
