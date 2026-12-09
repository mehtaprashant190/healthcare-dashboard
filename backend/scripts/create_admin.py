"""Create the first platform owner interactively. No password is written to disk."""

import getpass
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.secure_store import audit, connect, email_lookup, encrypt_json, encrypt_text, init_db, password_hash, utc_now


def main() -> None:
    init_db()
    email = input("Platform owner email: ").strip().casefold()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise SystemExit("Enter a valid email address.")
    name = input("Administrator name: ").strip()
    password = getpass.getpass("Password (12+ characters): ")
    confirm = getpass.getpass("Confirm password: ")
    if len(password) < 12 or password != confirm:
        raise SystemExit("Passwords must match and contain at least 12 characters.")
    now = utc_now().isoformat()
    with connect() as db:
        if db.execute("SELECT 1 FROM users WHERE role='platform_owner' AND status='active'").fetchone():
            raise SystemExit("An active platform owner already exists.")
        if db.execute("SELECT 1 FROM users WHERE email_key=?", (email_lookup(email),)).fetchone():
            raise SystemExit("That account already exists.")
        import uuid
        user_id = str(uuid.uuid4())
        db.execute("INSERT INTO users(id,email_key,email_cipher,password_hash,role,status,profile_cipher,created_at) VALUES(?,?,?,?,?,?,?,?)",
                   (user_id, email_lookup(email), encrypt_text(email), password_hash(password), "platform_owner", "active",
                    encrypt_json({"full_name": name or "Platform Owner", "specialty": ""}), now))
        db.execute("INSERT INTO privacy_consents(user_id,purpose,policy_version,granted,created_at) VALUES(?,?,?,?,?)",
                   (user_id, "staff_workspace", "prototype-v1", 1, now))
        audit(db, user_id, "platform_owner", "account.bootstrap", "user", user_id)
    print("Platform owner account created. Sign in to create hospitals and invite hospital administrators.")


if __name__ == "__main__":
    main()
