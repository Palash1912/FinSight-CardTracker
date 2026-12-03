"""Sign up, log in, log out and current user — /api/v1/auth.

Passwords are stored as scrypt hashes. Login returns a random bearer token; only its hash
is kept in the database. The first signup claims the data of the pre-login local account.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Response, status
from sqlalchemy import delete, select

from app.dependencies import CurrentUser, DbSession
from app.models.user import User
from app.models.user_session import UserSession
from app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    RecoveryCodeResponse,
    RegenerateCodeRequest,
    ResetPasswordRequest,
    SignupRequest,
    UserPublic,
)
from app.services.auth_service import (
    count_password_accounts,
    create_session,
    generate_recovery_code,
    hash_password,
    legacy_owner,
    normalise_recovery_code,
    revoke_token,
    verify_password,
)
from app.services.rate_limit import AttemptLimiter, login_limiter, reset_limiter

router = APIRouter(prefix="/auth")

_BAD_LOGIN = "Email or password is incorrect."
_BAD_RESET = "Email or recovery code is incorrect."
# Used to spend the same time on unknown emails, so timing does not reveal which emails exist.
_DUMMY_HASH = hash_password("not-a-real-password")


def _too_many(limiter: AttemptLimiter) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=(
            "Too many attempts. Try again in "
            f"{limiter.retry_after_minutes()} minutes."
        ),
    )


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def signup(body: SignupRequest, db: DbSession) -> AuthResponse:
    """Create an account and sign in. The first account claims the existing local data."""
    if await count_password_accounts(db) == 0 and (legacy := await legacy_owner(db)):
        user = legacy
        user.email = body.email
        user.display_name = body.display_name or user.display_name
        user.password_hash = hash_password(body.password)
        recovery_code = generate_recovery_code()
        user.recovery_code_hash = hash_password(normalise_recovery_code(recovery_code))
    else:
        existing = (
            await db.execute(select(User).where(User.email == body.email))
        ).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )
        recovery_code = generate_recovery_code()
        user = User(
            email=body.email,
            display_name=body.display_name,
            password_hash=hash_password(body.password),
            recovery_code_hash=hash_password(normalise_recovery_code(recovery_code)),
            is_active=True,
        )
        db.add(user)
        await db.flush()

    token = await create_session(db, user)
    await db.commit()
    return AuthResponse(
        token=token, user=UserPublic.model_validate(user), recovery_code=recovery_code
    )


@router.post("/reset-password", response_model=AuthResponse)
async def reset_password(body: ResetPasswordRequest, db: DbSession) -> AuthResponse:
    """Set a new password using the recovery code. Signs out every session and rotates the code."""
    if reset_limiter.is_blocked(body.email):
        raise _too_many(reset_limiter)
    user = (await db.execute(select(User).where(User.email == body.email))).scalar_one_or_none()
    if user is None:
        verify_password(body.recovery_code, _DUMMY_HASH)  # same cost as a real check
        reset_limiter.record_failure(body.email)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_BAD_RESET)
    code_ok = verify_password(
        normalise_recovery_code(body.recovery_code), user.recovery_code_hash
    )
    if not code_ok or not user.is_active:
        reset_limiter.record_failure(body.email)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=_BAD_RESET)

    reset_limiter.clear(body.email)

    user.password_hash = hash_password(body.new_password)
    new_code = generate_recovery_code()
    user.recovery_code_hash = hash_password(normalise_recovery_code(new_code))
    await db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    token = await create_session(db, user)
    await db.commit()
    return AuthResponse(
        token=token, user=UserPublic.model_validate(user), recovery_code=new_code
    )


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginRequest, db: DbSession) -> AuthResponse:
    """Check email and password and start a session."""
    if login_limiter.is_blocked(body.email):
        raise _too_many(login_limiter)
    user = (await db.execute(select(User).where(User.email == body.email))).scalar_one_or_none()
    if user is None:
        verify_password(body.password, _DUMMY_HASH)
        login_limiter.record_failure(body.email)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_BAD_LOGIN)
    if not user.is_active or not verify_password(body.password, user.password_hash):
        login_limiter.record_failure(body.email)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=_BAD_LOGIN)

    login_limiter.clear(body.email)
    token = await create_session(db, user)
    await db.commit()
    return AuthResponse(token=token, user=UserPublic.model_validate(user))


@router.post("/recovery-code", response_model=RecoveryCodeResponse)
async def regenerate_recovery_code(
    body: RegenerateCodeRequest, user: CurrentUser, db: DbSession
) -> RecoveryCodeResponse:
    """Issue a new recovery code. Needs the current password; the old code stops working."""
    key = f"regen:{user.id}"
    if login_limiter.is_blocked(key):
        raise _too_many(login_limiter)
    if not verify_password(body.password, user.password_hash):
        login_limiter.record_failure(key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Password is incorrect."
        )
    login_limiter.clear(key)
    new_code = generate_recovery_code()
    user.recovery_code_hash = hash_password(normalise_recovery_code(new_code))
    await db.commit()
    return RecoveryCodeResponse(recovery_code=new_code)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    user: CurrentUser,
    db: DbSession,
    authorization: Annotated[str | None, Header()] = None,
) -> Response:
    """End the current session."""
    token = (authorization or "").partition(" ")[2].strip()
    await revoke_token(db, token)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserPublic)
async def me(user: CurrentUser) -> UserPublic:
    return UserPublic.model_validate(user)
