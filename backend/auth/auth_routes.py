from fastapi import APIRouter, Depends, HTTPException, status
import secrets
import time
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from backend.auth.auth_models import RegisterRequest, LoginRequest, GoogleLoginRequest, TokenResponse
from backend.auth.auth_service import register_user, login_user, login_with_google, get_user_by_id
from backend.auth.token_service import decode_access_token
from backend.config.settings import settings
router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])
_bearer = HTTPBearer(auto_error=False)

def _token_response(token: str, user: dict) -> TokenResponse:
    return TokenResponse(access_token=token, user=user)

@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest):
    try:
        token, user = await register_user(payload.name, str(payload.email), payload.password)
        return _token_response(token, user)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest):
    try:
        token, user = await login_user(str(payload.email), payload.password)
        return _token_response(token, user)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

@router.post("/google", response_model=TokenResponse)
async def google_login(payload: GoogleLoginRequest):
    try:
        token, user = await login_with_google(payload.id_token)
        return _token_response(token, user)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
):
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Authentication required",
        )

    try:
        claims = decode_access_token(credentials.credentials)

        # Local development identity: accepted only when explicitly enabled.
        if (
            settings.TRIBAL_DEV_MODE
            and claims.get("dev") is True
            and claims.get("sub") == "local-dev-user"
            and claims.get("email") == "developer@localhost"
        ):
            return {
                "id": "local-dev-user",
                "name": "Local Developer",
                "email": "developer@localhost",
                "auth_provider": "development",
            }

        user = await get_user_by_id(claims.get("sub", ""))

    except ValueError:
        user = None

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session",
        )

    return user
# Short-lived, single-use handoff codes for the separate React Website Studio.
# For multi-worker production deployments, move this store to Redis.
_WEBSITE_STUDIO_HANDOFFS: dict[str, tuple[str, float]] = {}
_WEBSITE_STUDIO_HANDOFF_TTL_SECONDS = 60


@router.post("/website-studio/handoff")
async def create_website_studio_handoff(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    user: dict = Depends(get_current_user),
):
    """Create a one-time code using the user's existing Tribal AI session."""
    if credentials is None:
        raise HTTPException(status_code=401, detail="Authentication required")

    now = time.time()
    expired = [
        code for code, (_, expires_at) in _WEBSITE_STUDIO_HANDOFFS.items()
        if expires_at <= now
    ]
    for expired_code in expired:
        _WEBSITE_STUDIO_HANDOFFS.pop(expired_code, None)

    code = secrets.token_urlsafe(32)
    _WEBSITE_STUDIO_HANDOFFS[code] = (
        credentials.credentials,
        now + _WEBSITE_STUDIO_HANDOFF_TTL_SECONDS,
    )
    return {"handoff_code": code, "expires_in": _WEBSITE_STUDIO_HANDOFF_TTL_SECONDS}


@router.post("/website-studio/exchange")
async def exchange_website_studio_handoff(payload: dict):
    """Exchange a one-time code for the existing JWT exactly once."""
    code = payload.get("code") if isinstance(payload, dict) else None
    if not isinstance(code, str) or not code:
        raise HTTPException(status_code=400, detail="A handoff code is required")

    entry = _WEBSITE_STUDIO_HANDOFFS.pop(code, None)
    if entry is None:
        raise HTTPException(status_code=401, detail="Handoff code is invalid, expired, or already used")

    token, expires_at = entry
    if expires_at <= time.time():
        raise HTTPException(status_code=401, detail="Handoff code has expired")

    return {"access_token": token, "token_type": "bearer"}

@router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    return {"user": user}
