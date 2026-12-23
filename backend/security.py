"""Security utilities: scrypt password hashing, sessions, RBAC, upload validation."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from starlette.exceptions import HTTPException
from starlette.requests import Request

from config import (
    ALLOWED_UPLOAD_EXTENSIONS,
    COOKIE_NAME,
    MAX_UPLOAD_BYTES,
    ROLE_DEPT_ADMIN,
    ROLE_STUDENT,
    ROLE_WARDEN,
    SESSION_TTL_HOURS,
    UPLOAD_DIR,
)
from db import get_connection, new_id, row_to_dict, transaction, utcnow_iso


def hash_password(password: str) -> str:
    """Hash a password with scrypt and a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification of scrypt password hash."""
    try:
        scheme, salt_hex, hash_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(user_id: str, user_agent: str = "") -> Tuple[str, str]:
    """Create a persistent hashed session token. Returns (raw_token, expires_at_iso)."""
    raw_token = secrets.token_urlsafe(32)
    expires_at = (datetime.now(timezone.utc) + timedelta(hours=SESSION_TTL_HOURS)).replace(microsecond=0).isoformat()
    with transaction() as conn:
        conn.execute(
            """
            INSERT INTO sessions (id, user_id, token_hash, expires_at, created_at, user_agent, revoked)
            VALUES (?, ?, ?, ?, ?, ?, 0)
            """,
            (new_id("ses"), user_id, hash_token(raw_token), expires_at, utcnow_iso(), user_agent[:240]),
        )
    return raw_token, expires_at


def revoke_session(raw_token: str) -> None:
    if not raw_token:
        return
    with transaction() as conn:
        conn.execute("UPDATE sessions SET revoked = 1 WHERE token_hash = ?", (hash_token(raw_token),))


def extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_current_user(request: Request) -> Dict[str, Any]:
    """Authenticate request and enrich user with student/department info."""
    token = extract_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    conn = get_connection()
    row = conn.execute(
        """
        SELECT
            s.expires_at,
            s.revoked,
            u.id,
            u.email,
            u.full_name,
            u.phone,
            u.role,
            u.department_id,
            u.is_active,
            u.preferred_language,
            d.slug AS department_slug,
            d.name AS department_name,
            d.short_name AS department_short_name,
            st.id AS student_id,
            st.roll_number,
            st.hostel_block,
            st.floor_number,
            st.room_number,
            st.year_of_study
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        LEFT JOIN departments d ON d.id = u.department_id
        LEFT JOIN students st ON st.user_id = u.id
        WHERE s.token_hash = ?
        """,
        (hash_token(token),),
    ).fetchone()

    if not row:
        raise HTTPException(status_code=401, detail="Invalid or expired session.")

    user = row_to_dict(row)
    assert user is not None

    if user["revoked"] or not user["is_active"]:
        raise HTTPException(status_code=401, detail="Session has been revoked or account is inactive.")

    try:
        expires = datetime.fromisoformat(user["expires_at"].replace("Z", "+00:00"))
        if expires <= datetime.now(timezone.utc):
            raise HTTPException(status_code=401, detail="Session has expired. Please log in again.")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid session expiry.")

    user.pop("revoked", None)
    user.pop("expires_at", None)
    return user


def require_roles(user: Dict[str, Any], *allowed_roles: str) -> None:
    if user.get("role") not in allowed_roles:
        raise HTTPException(status_code=403, detail="You do not have permission to perform this action.")


def assert_can_view_complaint(user: Dict[str, Any], complaint: Dict[str, Any]) -> None:
    """Strictly enforce backend read authorization on a single complaint."""
    role = user["role"]
    if role == ROLE_WARDEN:
        return
    if role == ROLE_STUDENT:
        if complaint.get("student_id") != user.get("student_id"):
            raise HTTPException(status_code=403, detail="Access denied to another student's complaint.")
        return
    if role == ROLE_DEPT_ADMIN:
        if complaint.get("is_confidential"):
            raise HTTPException(
                status_code=403,
                detail="Confidential personal complaints are restricted strictly to the Warden Office.",
            )
        if complaint.get("assigned_department_id") != user.get("department_id"):
            raise HTTPException(
                status_code=403,
                detail="You can only access complaints assigned to your department.",
            )
        return
    raise HTTPException(status_code=403, detail="Access denied.")


def validate_magic_bytes(ext: str, content: bytes) -> Optional[str]:
    """Verify file signature matches claimed extension and return safe MIME type."""
    if ext in {".jpg", ".jpeg"} and content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if ext == ".png" and content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if ext == ".webp" and len(content) >= 12 and content[0:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    if ext == ".pdf" and content.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def sanitize_filename(name: str) -> str:
    clean = Path(name or "file").name
    clean = re.sub(r"[^A-Za-z0-9._-]", "_", clean)
    return clean[:100] or "attachment"


def save_validated_upload(filename: str, content: bytes) -> Tuple[str, str, str, int]:
    """Validate extension, size, and magic bytes, then write to private upload dir."""
    if not content:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"File exceeds maximum allowed size of {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )
    safe_original = sanitize_filename(filename)
    ext = Path(safe_original).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file type. Allowed types: JPG, JPEG, PNG, WEBP, PDF.",
        )
    mime_type = validate_magic_bytes(ext, content)
    if not mime_type:
        raise HTTPException(status_code=400, detail="File content does not match the file extension.")

    stored_name = f"{new_id('att')}{ext}"
    target = (UPLOAD_DIR / stored_name).resolve()
    if UPLOAD_DIR.resolve() not in target.parents:
        raise HTTPException(status_code=400, detail="Invalid upload path.")
    target.write_bytes(content)
    return safe_original, stored_name, mime_type, len(content)


def sanitize_csv_cell(value: Any) -> str:
    """Prevent CSV formula injection in Excel/Sheets."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text
