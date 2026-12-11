"""Authentication API endpoints."""

import hmac
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from rommie.auth.middleware import require_auth
from rommie.auth.oidc import OIDCClient
from rommie.auth.session import create_session, delete_session, session_manager
from rommie.config import get_settings
from rommie.database import get_db_session
from rommie.schemas.auth import (
    LoginResponse,
    MeResponse,
)

router = APIRouter(tags=["Authentication"])


@router.get("/login", response_model=LoginResponse, summary="Initiate OIDC login")
async def login(request: Request) -> LoginResponse | RedirectResponse:
    """Initiate OIDC login flow with PKCE."""
    # Browser navigations (bookmark, reload, stale links) go to the SPA
    # login page at /login; XHR/fetch callers fall through to the JSON below.
    if "text/html" in request.headers.get("accept", ""):
        return RedirectResponse(url="/login")

    settings = get_settings()

    if settings.auth.mode == "single":
        raise HTTPException(
            status_code=400,
            detail="Login not available in single-user mode. Use API key.",
        )

    oidc = OIDCClient(settings)

    # Generate PKCE parameters (verifier stays server-side in the session;
    # it is never returned to the client)
    code_verifier = secrets.token_urlsafe(32)
    code_challenge = oidc.generate_code_challenge(code_verifier)
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)

    request.session["pkce"] = {
        "code_verifier": code_verifier,
        "code_challenge": code_challenge,
        "state": state,
        "nonce": nonce,
    }

    # Build authorization URL
    auth_url = await oidc.build_authorization_url(
        code_challenge=code_challenge,
        state=state,
        nonce=nonce,
    )

    return LoginResponse(
        authorization_url=auth_url,
        state=state,
    )


@router.get("/callback", summary="OIDC callback")
async def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    error_description: str | None = None,
    session: AsyncSession = Depends(get_db_session),
) -> RedirectResponse:
    """Handle OIDC callback."""
    settings = get_settings()

    if settings.auth.mode == "single":
        raise HTTPException(status_code=400, detail="Not available in single-user mode")

    if error:
        raise HTTPException(
            status_code=400,
            detail=f"OIDC error: {error} - {error_description}",
        )

    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing code or state")

    # Verify state (constant-time)
    stored_pkce = request.session.get("pkce")
    if not stored_pkce or not hmac.compare_digest(str(stored_pkce.get("state", "")), state):
        raise HTTPException(status_code=400, detail="Invalid state parameter")

    code_verifier = stored_pkce["code_verifier"]

    # Exchange code for tokens
    oidc = OIDCClient(settings)
    token_data = await oidc.exchange_code_for_tokens(code, code_verifier)

    # Validate the signed ID token when the provider returned one, and
    # cross-check its subject against userinfo before trusting either.
    id_claims: dict | None = None
    if token_data.get("id_token"):
        try:
            id_claims = await oidc.validate_id_token(
                token_data["id_token"],
                expected_nonce=stored_pkce.get("nonce"),
            )
        except Exception as e:
            raise HTTPException(status_code=401, detail="Invalid ID token") from e

    # Get user info
    user_info = await oidc.get_user_info(token_data["access_token"])

    if id_claims is not None and id_claims.get("sub") != user_info.get("sub"):
        raise HTTPException(status_code=401, detail="ID token subject mismatch")

    # Determine role from groups (userinfo first, ID token as fallback)
    groups = user_info.get("groups") or (id_claims or {}).get("groups", [])
    admin_groups = settings.auth.oidc.admin_groups
    user_groups = settings.auth.oidc.user_groups
    is_admin = any(g in admin_groups for g in groups)
    is_user = any(g in user_groups for g in groups) or not user_groups

    if not is_admin and not is_user:
        raise HTTPException(status_code=403, detail="User not authorized")

    role = "admin" if is_admin else "user"

    # Create or update user
    from uuid import uuid4

    from sqlalchemy import select

    from rommie.models.user import User

    result = await session.execute(select(User).where(User.oidc_subject == user_info["sub"]))
    user = result.scalar_one_or_none()

    if user:
        user.email = user_info.get("email", user.email)
        user.name = user_info.get("name", user.name)
        user.avatar_url = user_info.get("picture", user.avatar_url)
        user.role = role
        user.last_login_at = func.now()
    else:
        user = User(
            id=uuid4(),
            email=user_info.get("email", ""),
            name=user_info.get("name"),
            avatar_url=user_info.get("picture"),
            role=role,
            oidc_subject=user_info["sub"],
            oidc_issuer=settings.auth.oidc.issuer,
        )
        session.add(user)

    await session.commit()
    await session.refresh(user)

    # Create session
    session_id = await create_session(user, role, request, session)

    # Set session cookie
    response = RedirectResponse(url="/")
    response.set_cookie(
        key=settings.auth.session.cookie_name,
        value=session_id,
        httponly=True,
        secure=settings.app.env == "production",
        samesite="lax",
        max_age=settings.auth.session.ttl_days * 86400,
    )

    # Clear PKCE from session
    request.session.pop("pkce", None)

    return response


@router.post("/logout", summary="Logout")
async def logout(
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, str]:
    """Logout and destroy session."""
    settings = get_settings()

    signed_session_id = request.cookies.get(settings.auth.session.cookie_name)
    if signed_session_id:
        try:
            raw_session_id = session_manager.unsign_session_id(signed_session_id)
            await delete_session(raw_session_id, session)
        except Exception:
            # Invalid/expired signature or already-deleted session: clearing
            # the cookie below is enough; never fail logout over it.
            pass

    response.delete_cookie(
        key=settings.auth.session.cookie_name,
        httponly=True,
        secure=settings.app.env == "production",
        samesite="lax",
    )

    return {"message": "Logged out successfully"}


@router.get("/me", response_model=MeResponse, summary="Get current user")
async def me(
    user_data: tuple = Depends(require_auth),
) -> MeResponse:
    """Get current authenticated user info."""
    user, session_id, session_obj = user_data

    return MeResponse(
        user=user,
        session_id=session_id,
        expires_at=session_obj.expires_at.isoformat(),
    )
