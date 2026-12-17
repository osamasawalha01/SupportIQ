"""Single workstation owner. Provision and recover only from a trusted console."""

import argparse
import hmac
import json
import os
import re
import sys
from dataclasses import dataclass, field
from getpass import getpass
from hashlib import scrypt
from pathlib import Path
from secrets import token_bytes
from tempfile import NamedTemporaryFile

from supportiq.schemas.dashboard import OwnerLogin

ACCOUNT = Path.home() / ".supportiq" / "owner.json"


def derive(password: str, salt: bytes) -> bytes:
    return scrypt(
        password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=192 * 1024**2, dklen=32
    )


@dataclass(frozen=True)
class OwnerAccount:
    username: str
    salt: bytes = field(repr=False)
    digest: bytes = field(repr=False)

    def accepts(self, username: str, password: str) -> bool:
        matches = hmac.compare_digest(derive(password, self.salt), self.digest)
        return (
            hmac.compare_digest(username.encode(), self.username.encode()) and matches
        )

    @classmethod
    def load(cls, path: Path):
        data = json.loads(path.read_bytes())
        salt, digest = bytes.fromhex(data["salt"]), bytes.fromhex(data["digest"])
        if (
            data["version"] != 1
            or len(salt) != 16
            or len(digest) != 32
            or not re.fullmatch(r"[\w.-]{3,48}", data["username"])
        ):
            raise ValueError("invalid account")
        return cls(data["username"], salt, digest)


def provision(path: Path, username: str, password: str, *, reset: bool):
    if (
        not re.fullmatch(r"[\w.-]{3,48}", username)
        or not 15 <= len(password) <= 64
        or not password.strip()
    ):
        raise ValueError("invalid account")
    if (
        len(OwnerLogin(username=username, secret=password).model_dump_json().encode())
        > 256
    ):
        raise ValueError("login too long")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or path.exists() != reset:
        raise ValueError("incorrect setup action")
    salt = token_bytes(16)
    data = dict(
        version=1,
        username=username,
        salt=salt.hex(),
        digest=derive(password, salt).hex(),
    )
    with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as f:
        json.dump(data, f)
    try:
        if reset:
            os.replace(f.name, path)
        else:
            os.link(f.name, path)
    finally:
        Path(f.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["create", "reset"])
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("Use a trusted interactive terminal.")
    print("Stop the dashboard before recovery. Restart it after setup.")
    username = input(
        "Admin username (3-48 letters, numbers, dot, dash or underscore): "
    ).strip()
    password = getpass("New password (15-64 characters): ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match.")
    try:
        provision(ACCOUNT, username, password, reset=args.action == "reset")
    except (ValueError, OSError):
        parser.error(
            "Check the account action, lengths, combined UTF-8 size and private directory permissions."
        )
    print("Account saved. Start the dashboard with --local-account.")


if __name__ == "__main__":
    main()
