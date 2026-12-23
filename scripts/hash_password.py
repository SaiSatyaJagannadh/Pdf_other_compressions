"""Generate the [auth] block for Streamlit secrets.

Usage:  python scripts/hash_password.py
The password is read without echo and is never written to disk.
"""
import getpass
import json
import sys

import bcrypt

MIN_LENGTH = 10
BCRYPT_MAX_BYTES = 72


def main() -> None:
    username = input("Username: ").strip()
    password = getpass.getpass("Password: ")
    if not username:
        sys.exit("Username cannot be empty.")
    if len(password) < MIN_LENGTH:
        sys.exit(f"Use at least {MIN_LENGTH} characters.")
    if len(password.encode()) > BCRYPT_MAX_BYTES:
        sys.exit(f"bcrypt supports at most {BCRYPT_MAX_BYTES} bytes. Use a shorter password.")
    if getpass.getpass("Repeat password: ") != password:
        sys.exit("Passwords do not match.")

    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()
    print("\nPaste this into your secrets:\n")
    print("[auth]")
    print(f"username = {json.dumps(username)}")
    print(f'password_hash = "{hashed}"')


if __name__ == "__main__":
    main()
