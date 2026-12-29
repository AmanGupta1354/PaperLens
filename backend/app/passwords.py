"""Hashes and checks passwords with Argon2id."""

import threading

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .errors import ApiError

MIN_LENGTH = 10
MAX_LENGTH = 200
# The strength OWASP recommends. Each check takes 19 MB of memory, so only a few run at the same time.
_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
_turns = threading.BoundedSemaphore(4)
# Popular passwords that are long enough to pass the length check.
COMMON = frozenset(
    "1234567890 0123456789 0987654321 9876543210 1234567891 12345678910 123456789a 1q2w3e4r5t 1qaz2wsx3edc q1w2e3r4t5 qwertyuiop "
    "qwerty1234 qwerty12345 qwerty123456 qwertyuiop123 asdfghjkl1 password12 password123 password1234 password12345 "
    "password123456 passw0rd123 p@ssw0rd123 p@ssword123 iloveyou12 iloveyou123 administrator admin12345 admin123456 "
    "welcome123 welcome1234 letmein123 letmein1234 abcdefghij abcdefghijk abcd123456 abc1234567 football123 baseball123 "
    "sunshine123 princess123 superman123 changeme123 paperlens123 india12345 india123456 krishna123 1234512345 1122334455".split()
)


def check_new_password(password: str, email: str) -> None:
    if len(password) < MIN_LENGTH:
        raise ApiError(422, "weak_password", f"Use at least {MIN_LENGTH} characters.")
    if len(password) > MAX_LENGTH:
        raise ApiError(422, "weak_password", f"Use at most {MAX_LENGTH} characters.")
    if password.lower() in COMMON or len(set(password)) < 4 or password.lower() in (email, email.split("@")[0]):
        raise ApiError(422, "weak_password", "This password is easy to guess. Choose another one.")


def hash_password(password: str) -> str:
    with _turns:
        return _hasher.hash(password)


# Checked when the email is unknown, so the answer takes the same time as a wrong password.
_nobody = _hasher.hash("nobody has this password")


def is_right(password: str, password_hash: str | None) -> bool:
    if len(password) > MAX_LENGTH:
        return False
    with _turns:
        try:
            return _hasher.verify(password_hash or _nobody, password) and password_hash is not None
        except (VerificationError, InvalidHashError):
            return False


def is_outdated(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)
