"""Who is asking: reads and sets the sign-in cookie."""

from fastapi import Request, Response

from .accounts import SIGN_IN_SECONDS, hash_token
from .errors import ApiError

COOKIE = "paperlens_sign_in"
# Before accounts existed, papers belonged to this anonymous cookie.
OLD_COOKIE = "paperlens_session"


def is_https(request: Request) -> bool:
    """nginx passes on whether the visitor came over HTTPS."""
    return request.app.state.settings.cookie_secure or request.headers.get("x-forwarded-proto") == "https"


def address(request: Request) -> str:
    """The visitor's address. nginx sets the header and replaces anything a visitor puts there."""
    return request.headers.get("x-real-ip") or (request.client.host if request.client else "")


def current_user(request: Request) -> dict:
    """The person behind a private request. The gate has already checked them."""
    return request.state.user


def signed_in_user(request: Request) -> dict:
    """For the account routes, which also work before the email is confirmed."""
    user = request.app.state.accounts.signed_in(request.cookies.get(COOKIE, ""))
    if not user:
        raise ApiError(401, "signed_out", "Sign in to continue.")
    return user


def set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE, token, max_age=SIGN_IN_SECONDS, httponly=True, samesite="lax", secure=is_https(request)
    )


def clear_cookie(request: Request, response: Response) -> None:
    response.delete_cookie(COOKIE, httponly=True, samesite="lax", secure=is_https(request))


def sign_in(request: Request, response: Response, user_id: str) -> None:
    """Start a new sign-in, and move papers from before accounts existed into this one."""
    accounts = request.app.state.accounts
    if earlier := request.cookies.get(COOKIE):
        accounts.end(earlier)
    set_cookie(request, response, accounts.start(user_id))
    if old := request.cookies.get(OLD_COOKIE):
        request.app.state.db.adopt(hash_token(old), user_id)
        response.delete_cookie(OLD_COOKIE)
