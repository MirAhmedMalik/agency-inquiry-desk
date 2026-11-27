"""Who may do what: staff logins, roles, agent identities, approval tokens."""

from shared.config import _load


class Denied(Exception):
    """Not allowed. Everything that is not clearly allowed ends here."""


def rules() -> dict:
    return _load("permissions.toml")
