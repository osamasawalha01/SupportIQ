"""Private workstation directory. Only the existing trusted console provisions Admin."""

import hmac
import os
from pathlib import Path
from secrets import token_bytes
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from supportiq.owner_account import derive
from supportiq.schemas.dashboard import OwnerLogin


class Fields(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, hide_input_in_errors=True
    )


class Create(Fields):
    action: Literal["create"]
    username: str = Field(pattern=r"^[\w.-]{3,48}$")
    name: str = Field(min_length=1, max_length=96)
    password: str = Field(repr=False)


class Manage(Fields):
    action: Literal["activate", "deactivate"]
    id: str


class Reset(Fields):
    action: Literal["reset"]
    id: str
    password: str = Field(repr=False)


class Change(Fields):
    current: str = Field(max_length=64, repr=False)
    password: str = Field(repr=False)


class User(Fields):
    id: str
    username: str
    name: str
    active: bool = True
    temporary: bool = True
    salt: str = Field(repr=False)
    digest: str = Field(repr=False)

    def accepts(self, password):
        return hmac.compare_digest(
            derive(password, bytes.fromhex(self.salt)).hex(), self.digest
        )


COMMAND = TypeAdapter(Create | Manage | Reset)
DIRECTORY = TypeAdapter(dict[str, User])


def hashed(username, password):
    if (
        not 15 <= len(password) <= 64
        or not password.strip()
        or len(
            OwnerLogin(username=username, secret=password).model_dump_json().encode()
        )
        > 256
    ):
        raise ValueError("invalid password")
    salt = token_bytes(16)
    return dict(salt=salt.hex(), digest=derive(password, salt).hex())


class Users:
    def __init__(self, path: Path, admin: str):
        self.path = path
        self.admin = admin.casefold()
        self.lock = Lock()
        if path.is_symlink():
            raise ValueError("invalid directory")
        self.rows = DIRECTORY.validate_json(path.read_bytes()) if path.exists() else {}
        if any(
            k != u.id or u.username.casefold() == self.admin
            for k, u in self.rows.items()
        ):
            raise ValueError("conflicting account")

    def login(self, username, password):
        user = next(
            (
                u
                for u in self.rows.values()
                if u.username.casefold() == username.casefold()
            ),
            None,
        )
        if user is None:
            return None
        if not user.accepts(password) or not user.active:
            raise PermissionError
        return user

    def public(self):
        return [u.model_dump(exclude={"salt", "digest"}) for u in self.rows.values()]

    def apply(self, command, actor: User | None = None):
        with self.lock:
            if isinstance(command, Change):
                if (
                    not actor
                    or self.rows.get(actor.id) is not actor
                    or not actor.accepts(command.current)
                    or command.current == command.password
                ):
                    raise ValueError("invalid change")
                row = actor.model_copy(
                    update=dict(
                        temporary=False, **hashed(actor.username, command.password)
                    )
                )
            elif actor is not None:
                raise PermissionError
            elif isinstance(command, Create):
                key = command.username.casefold()
                if (
                    key == self.admin
                    or any(u.username.casefold() == key for u in self.rows.values())
                    or not command.name.strip()
                    or not command.name.isprintable()
                ):
                    raise ValueError("invalid user")
                row = User(
                    id=uuid4().hex,
                    name=command.name.strip(),
                    username=command.username,
                    **hashed(command.username, command.password),
                )
            else:
                user = self.rows.get(command.id)
                if user is None:
                    raise ValueError("unknown account")
                changes = (
                    dict(temporary=True, **hashed(user.username, command.password))
                    if isinstance(command, Reset)
                    else dict(active=command.action == "activate")
                )
                row = user.model_copy(update=changes)
            rows = {**self.rows, row.id: row}
            with NamedTemporaryFile(dir=self.path.parent, delete=False) as out:
                out.write(DIRECTORY.dump_json(rows))
            try:
                os.replace(out.name, self.path)
            finally:
                Path(out.name).unlink(missing_ok=True)
            self.rows = rows
