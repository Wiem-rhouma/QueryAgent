# auth.py — drop this file next to your main.py
# Then in main.py: from auth import auth_router, get_current_user, require_admin

import jwt
import hashlib
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException, Depends, Request
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

# ── Config ────────────────────────────────────────────────────────────────────
SECRET_KEY = "change-this-in-production-use-env-var"
ALGORITHM  = "HS256"
TOKEN_EXPIRY_HOURS = 8

# ── Simple user store (replace with DB later) ─────────────────────────────────
# Passwords are sha256-hashed. To generate: hashlib.sha256(b"yourpass").hexdigest()
USERS = {
    "admin": {
        "password_hash": hashlib.sha256(b"admin123").hexdigest(),
        "role": "admin",
        "display_name": "Administrator",
    },
    "user": {
        "password_hash": hashlib.sha256(b"user123").hexdigest(),
        "role": "user",
        "display_name": "Demo User",
    },
}

# ── Schemas ───────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str
    role: str = "user"   # from the tab selector in the frontend

class LoginResponse(BaseModel):
    token: str
    role: str
    username: str
    display_name: str

# ── JWT helpers ───────────────────────────────────────────────────────────────
def create_token(username: str, role: str) -> str:
    payload = {
        "sub": username,
        "role": role,
        "exp": datetime.utcnow() + timedelta(hours=TOKEN_EXPIRY_HOURS),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired — please log in again")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

# ── Dependency: get current user from Bearer token ────────────────────────────
security = HTTPBearer(auto_error=False)

def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> dict:
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return decode_token(credentials.credentials)

def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user

# ── Router ────────────────────────────────────────────────────────────────────
auth_router = APIRouter(prefix="/api/auth", tags=["auth"])

@auth_router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest):
    username = body.username.strip().lower()
    user = USERS.get(username)

    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    pw_hash = hashlib.sha256(body.password.encode()).hexdigest()
    if pw_hash != user["password_hash"]:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    # Verify selected role matches actual role (prevents user selecting admin tab)
    if body.role == "admin" and user["role"] != "admin":
        raise HTTPException(status_code=403, detail="You don't have admin access")

    token = create_token(username, user["role"])
    return LoginResponse(
        token=token,
        role=user["role"],
        username=username,
        display_name=user["display_name"],
    )

@auth_router.get("/me")
async def me(user: dict = Depends(get_current_user)):
    """Returns current user info — useful for the frontend to verify token."""
    return {"username": user["sub"], "role": user["role"]}

@auth_router.post("/logout")
async def logout():
    """Client just deletes the token. This endpoint is for convention."""
    return {"message": "Logged out"}

# ── Page routes (serve HTML files) ───────────────────────────────────────────
pages_router = APIRouter(tags=["pages"])

@pages_router.get("/", response_class=HTMLResponse)
async def serve_login():
    with open("login.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@pages_router.get("/chat", response_class=HTMLResponse)
async def serve_chat():
    with open("chat.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())

@pages_router.get("/admin", response_class=HTMLResponse)
async def serve_admin():
    with open("admin.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())