"""Reset a forgotten local platform owner password interactively."""

from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.secure_store import audit, connect, decrypt_json, decrypt_text, init_db, password_hash


def recover_admin_password(user_id: str, new_password: str) -> None:
    """Reset only an active platform owner and invalidate their existing sessions."""
    if len(new_password) < 12:
        raise ValueError("Password must contain at least 12 characters.")
    with connect() as db:
        row = db.execute("SELECT role,status FROM users WHERE id=?", (user_id,)).fetchone()
        if not row or row["role"] != "platform_owner" or row["status"] != "active":
            raise ValueError("The selected account is not an active platform owner.")
        db.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash(new_password), user_id))
        db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        audit(db, None, "system_operator", "account.platform_owner_password_recovered", "user", user_id)


def main() -> None:
    if os.environ.get("APP_ENV", "development").casefold() == "production":
        raise SystemExit("This recovery utility is for local development installs only.")

    init_db()
    with connect() as db:
        admins = db.execute(
            "SELECT id,email_cipher,profile_cipher FROM users WHERE role='platform_owner' AND status='active' ORDER BY created_at"
        ).fetchall()
    if not admins:
        raise SystemExit("No active platform owner exists. Use scripts/create_admin.py instead.")

    print("Active local platform owner accounts:")
    emails: list[str] = []
    for index, row in enumerate(admins, 1):
        email = decrypt_text(row["email_cipher"])
        profile = decrypt_json(row["profile_cipher"])
        emails.append(email)
        print(f"  {index}. {profile.get('full_name', 'Administrator')} <{email}>")

    choice = input("Select the administrator number to recover: ").strip()
    if not choice.isdigit() or not 1 <= int(choice) <= len(admins):
        raise SystemExit("Choose one of the listed account numbers.")
    selected = admins[int(choice) - 1]
    email = emails[int(choice) - 1]
    confirmation = input(f"Type {email} to confirm local password recovery: ").strip().casefold()
    if confirmation != email.casefold():
        raise SystemExit("The email did not match; no changes were made.")
    password = getpass.getpass("New password (12+ characters): ")
    confirm = getpass.getpass("Confirm new password: ")
    if password != confirm or len(password) < 12:
        raise SystemExit("Passwords must match and contain at least 12 characters.")

    recover_admin_password(selected["id"], password)
    print("Password reset complete. Existing sessions were revoked. Sign in with the recovered platform owner account.")


if __name__ == "__main__":
    main()
