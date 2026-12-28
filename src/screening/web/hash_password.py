"""Make an argon2id hash for a recruiter in config/portal.yaml.

    uv run python -m screening.web.hash_password

Asks for the password twice without echoing it and prints only the hash. Paste the hash into
``recruiters`` as ``password_hash``; the password itself never goes in the repo.
"""

from __future__ import annotations

import sys
from getpass import getpass

from argon2 import PasswordHasher


def main() -> int:
    password = getpass("New password: ")
    if not password:
        print("No password given.", file=sys.stderr)
        return 1
    if getpass("Same again: ") != password:
        print("The two passwords differ.", file=sys.stderr)
        return 1
    print(PasswordHasher().hash(password))
    return 0


if __name__ == "__main__":
    sys.exit(main())
