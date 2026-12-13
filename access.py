"""Locally provisioned workspace identities. Only token digests are persisted."""

import argparse
import hashlib
import os
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ROLE = Literal["owner", "admin", "responder", "viewer", "alerts"]


def hashed(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Member(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    workspace: str = Field(pattern=r"^[a-z][a-z0-9-]{0,47}$")
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.@+-]{0,99}$")
    role: ROLE
    token_hash: str = Field(pattern="^[a-f0-9]{64}$")

    @property
    def actor(self):
        return "member:" + hashed(f"{self.workspace}:{self.name}:{self.token_hash}")

    @property
    def reviews(self):
        return self.role in ("owner", "admin")

    @property
    def starts(self):
        return self.reviews or self.role == "responder"


LOCAL = Member(workspace="local", name="sandbox", role="owner", token_hash="0" * 64)


class Directory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    members: list[Member]
    writes: list[str] = []

    @model_validator(mode="after")
    def validate_members(self):
        names = {(m.workspace, m.name) for m in self.members}
        hashes = {m.token_hash for m in self.members}
        spaces = {m.workspace for m in self.members}
        if "local" in spaces or not set(self.writes) <= spaces:
            raise ValueError("Unknown or reserved workspace")
        if len(names) != len(self.members) or len(hashes) != len(self.members):
            raise ValueError("Duplicate membership or credential")
        return self


def directory():
    path = os.getenv("DEUCALION_ACCESS_FILE")
    if path is None:
        return None
    try:
        return Directory.model_validate_json(Path(path).read_bytes())
    except (OSError, ValueError):
        raise RuntimeError("Workspace access file missing or invalid") from None


def identify(token, config):
    if config is None:
        return LOCAL
    if token:
        fingerprint = hashed(token)
        for member in config.members:
            if secrets.compare_digest(fingerprint, member.token_hash):
                return member
    return None


def authorized(workspace, actor):
    config = directory()
    return bool(
        config
        and workspace in config.writes
        and any(
            m.workspace == workspace and m.reviews and m.actor == actor
            for m in config.members
        )
    )


def provision():
    parser = argparse.ArgumentParser(
        description="Provision one workspace access key using DEUCALION_ACCESS_FILE."
    )
    parser.add_argument("workspace")
    parser.add_argument("name")
    parser.add_argument(
        "role", choices=["owner", "admin", "responder", "viewer", "alerts"]
    )
    args = parser.parse_args()
    if not os.getenv("DEUCALION_ACCESS_FILE"):
        parser.error(
            "Set DEUCALION_ACCESS_FILE to a private path outside the repository"
        )
    path = Path(os.environ["DEUCALION_ACCESS_FILE"]).resolve()
    if path.is_relative_to(Path(__file__).resolve().parent):
        parser.error("Keep the access directory outside the repository")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    config = directory() if path.exists() else Directory(members=[])
    token = secrets.token_urlsafe(32)
    member = Member(**vars(args), token_hash=hashed(token))
    updated = Directory(members=[*config.members, member], writes=config.writes)
    with NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as temp:
        temp.write(updated.model_dump_json(indent=2) + "\n")
    os.replace(temp.name, path)
    print(token)


if __name__ == "__main__":
    provision()
