"""Prints a link that lets someone choose a new password. For when PaperLens can't send emails.

python -m app.reset_link you@example.com
"""

import sys

from .accounts import Accounts
from .config import get_settings
from .db import Database
from .mail import reset_link


def main(email: str) -> int:
    settings = get_settings()
    accounts = Accounts(Database(settings.data_path / "paperlens.db"))
    user = accounts.by_email(email.strip().lower())
    if not user:
        print("There is no account with this email.")
        return 1
    print("This link works once, for 1 hour. Send it only to the account's owner:")
    print(reset_link(settings, accounts.new_link(user["id"], "reset")))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.reset_link you@example.com")
    raise SystemExit(main(sys.argv[1]))
