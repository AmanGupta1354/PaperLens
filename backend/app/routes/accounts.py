"""Sign up, sign in, passwords and email confirmation."""

import logging
import re

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from ..accounts import EmailTaken
from ..errors import ApiError
from ..passwords import check_new_password, hash_password, is_outdated, is_right
from ..session import COOKIE, address, clear_cookie, set_cookie, sign_in, signed_in_user

log = logging.getLogger("paperlens.accounts")
router = APIRouter(prefix="/auth")
# The rule browsers use for email fields, plus a dot in the domain.
EMAIL = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}@[a-z0-9-]+(?:\.[a-z0-9-]+)+")
WRONG = "The email or the password is wrong."


class Credentials(BaseModel):
    email: str
    password: str


class Email(BaseModel):
    email: str


class Link(BaseModel):
    token: str


class NewPassword(Link):
    password: str


class PasswordChange(BaseModel):
    current: str
    new: str


class Password(BaseModel):
    password: str


def _email(text: str) -> str:
    email = text.strip().lower()
    if len(email) > 254 or not EMAIL.fullmatch(email):
        raise ApiError(422, "bad_email", "Enter a full email address, such as name@example.com.")
    return email


def _public(user: dict) -> dict:
    return {"email": user["email"], "confirmed": bool(user["confirmed"])}


def _check_password(request: Request, user: dict, password: str) -> None:
    """Ask for the password again before something that can't be undone."""
    throttle, key = request.app.state.throttles.sign_in_here, f"again {user['id']}"
    throttle.take(key)
    if not is_right(password, user["password_hash"]):
        raise ApiError(403, "wrong_password", "This isn't your current password.")
    throttle.clear(key)


@router.post("/sign-up", status_code=201)
def sign_up(request: Request, response: Response, body: Credentials):
    state = request.app.state
    if not state.settings.allow_sign_ups:
        raise ApiError(403, "sign_ups_closed", "New accounts are closed at the moment.")
    email = _email(body.email)
    check_new_password(body.password, email)
    state.throttles.sign_up_address.take(address(request))
    if state.accounts.by_email(email):
        raise ApiError(409, "email_taken", "There is already an account with this email. Sign in instead.")
    try:
        user = state.accounts.add(email, hash_password(body.password), confirmed=not state.mailer.ready)
    except EmailTaken as error:
        raise ApiError(409, "email_taken", "There is already an account with this email. Sign in instead.") from error
    if state.mailer.ready:
        state.throttles.mail_person.take(f"confirm {user['id']}")
        state.mailer.send_confirmation(email, state.accounts.new_link(user["id"], "confirm"))
    sign_in(request, response, user["id"])
    return {"user": _public(user)}


@router.post("/sign-in")
def sign_in_with_password(request: Request, response: Response, body: Credentials):
    state = request.app.state
    email, place = body.email.strip().lower(), address(request)
    state.throttles.sign_in_address.take(place)
    state.throttles.sign_in_email.take(email)
    state.throttles.sign_in_here.take(f"{email} {place}")
    user = state.accounts.by_email(email)
    if not is_right(body.password, user["password_hash"] if user else None):
        raise ApiError(401, "wrong_sign_in", WRONG)
    state.throttles.sign_in_here.clear(f"{email} {place}")
    if is_outdated(user["password_hash"]):
        state.accounts.set_password(user["id"], hash_password(body.password))
    sign_in(request, response, user["id"])
    return {"user": _public(user)}


@router.post("/sign-out", status_code=204)
def sign_out(request: Request, response: Response):
    request.app.state.accounts.end(request.cookies.get(COOKIE, ""))
    clear_cookie(request, response)


@router.get("/me")
def me(request: Request, response: Response):
    """Who is signed in, or null. Each visit keeps the sign-in alive for another 30 days."""
    state, token = request.app.state, request.cookies.get(COOKIE, "")
    user = state.accounts.signed_in(token)
    if not user:
        return {"user": None}
    state.accounts.extend(token)
    set_cookie(request, response, token)
    return {"user": _public(user)}


@router.post("/confirm")
def confirm(request: Request, body: Link):
    state = request.app.state
    state.throttles.link_address.take(address(request))
    user_id = state.accounts.use_link(body.token, "confirm")
    if not user_id:
        raise ApiError(410, "old_link", "This link has expired or was already used. Sign in to get a new one.")
    state.accounts.confirm(user_id)
    return {"confirmed": True}


@router.post("/resend", status_code=202)
def resend(request: Request, user: dict = Depends(signed_in_user)):
    state = request.app.state
    if user["confirmed"]:
        return {"confirmed": True}
    if not state.mailer.ready:  # email was switched off after this account was made
        state.accounts.confirm(user["id"])
        return {"confirmed": True}
    state.throttles.mail_person.take(f"confirm {user['id']}")
    state.mailer.send_confirmation(user["email"], state.accounts.new_link(user["id"], "confirm"))
    return {"confirmed": False}


@router.post("/forgot", status_code=202)
def forgot(request: Request, body: Email):
    state = request.app.state
    if not state.mailer.ready:
        raise ApiError(503, "no_mail", "PaperLens can't send emails yet. Ask the person who runs it for a reset link.")
    email = _email(body.email)
    state.throttles.mail_address.take(address(request))
    state.throttles.mail_person.take(f"reset {email}")
    if user := state.accounts.by_email(email):
        state.mailer.send_reset(email, state.accounts.new_link(user["id"], "reset"))
    # The same answer either way, so nobody can find out who has an account.
    return {"sent": True}


@router.post("/reset")
def reset(request: Request, body: NewPassword):
    state = request.app.state
    state.throttles.link_address.take(address(request))
    # Checked first, so a weak password doesn't use up the link.
    check_new_password(body.password, "")
    user_id = state.accounts.use_link(body.token, "reset")
    if not user_id:
        raise ApiError(410, "old_link", "This link has expired or was already used. Ask for a new one.")
    state.accounts.set_password(user_id, hash_password(body.password))
    # The link came by email, so the address is theirs. Whoever was signed in before is signed out.
    state.accounts.confirm(user_id)
    state.accounts.end_all(user_id)
    return {"changed": True}


@router.post("/password")
def change_password(request: Request, body: PasswordChange, user: dict = Depends(signed_in_user)):
    state = request.app.state
    check_new_password(body.new, user["email"])
    _check_password(request, user, body.current)
    state.accounts.set_password(user["id"], hash_password(body.new))
    state.accounts.end_all(user["id"], keep=request.cookies[COOKIE])
    return {"changed": True}


@router.post("/delete", status_code=204)
def delete_account(request: Request, response: Response, body: Password, user: dict = Depends(signed_in_user)):
    state = request.app.state
    _check_password(request, user, body.password)
    for analysis_id in state.accounts.delete(user["id"]):
        state.store.forget(analysis_id)
    clear_cookie(request, response)
