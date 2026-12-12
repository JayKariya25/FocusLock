"""Admin commands. There is no signup page; the single account is created here.

    uv run python -m app.cli create-user --username jay
    uv run python -m app.cli set-password --username jay
"""

import argparse
import getpass
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import User, UserSettings
from app.security import hash_password

MIN_PASSWORD_LENGTH = 12


def _prompt_password() -> str:
    password = getpass.getpass("Password: ")
    if len(password) < MIN_PASSWORD_LENGTH:
        sys.exit(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
    if getpass.getpass("Repeat password: ") != password:
        sys.exit("Passwords do not match.")
    return password


def create_user(session: Session, username: str, password: str) -> User:
    user = User(username=username, password_hash=hash_password(password))
    session.add(user)
    session.flush()
    session.add(UserSettings(user_id=user.id))
    session.flush()
    return user


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("create-user", "set-password"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--username", required=True)
    args = parser.parse_args(argv)

    with Session(get_engine()) as session:
        existing = session.scalar(select(User).where(User.username == args.username))
        if args.command == "create-user":
            if existing is not None:
                sys.exit(f"User {args.username!r} already exists.")
            create_user(session, args.username, _prompt_password())
            print(f"Created user {args.username!r} with default settings.")
        else:
            if existing is None:
                sys.exit(f"No user {args.username!r}.")
            existing.password_hash = hash_password(_prompt_password())
            print(f"Password updated for {args.username!r}.")
        session.commit()


if __name__ == "__main__":
    main()
