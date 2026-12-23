"""Application configuration, domain taxonomy, and environment settings."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List

BASE_DIR = Path(__file__).resolve().parent
IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
_default_data_dir = "/tmp/hostel_ai_data" if IS_VERCEL else str(BASE_DIR / "data")
_default_upload_dir = "/tmp/hostel_ai_uploads" if IS_VERCEL else str(BASE_DIR / "uploads")
DATA_DIR = Path(os.getenv("DATA_DIR", _default_data_dir))
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", _default_upload_dir))
DB_PATH = Path(os.getenv("SQLITE_DB_PATH", str(DATA_DIR / "hostel_ai.db")))
DATABASE_URL = os.getenv("DATABASE_URL", "")  # Optional PostgreSQL URL for production

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Runtime environment
APP_ENV = os.getenv("APP_ENV", "development").lower()
IS_PRODUCTION = APP_ENV == "production"
SEED_DEMO_DATA = os.getenv("SEED_DEMO_DATA", "true" if not IS_PRODUCTION else "false").lower() == "true"

# CORS
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
    ).split(",")
    if origin.strip()
]
_vercel_url = os.getenv("VERCEL_URL", "").strip()
if _vercel_url and f"https://{_vercel_url}" not in CORS_ORIGINS:
    CORS_ORIGINS.append(f"https://{_vercel_url}")

# Session & Upload Security
SESSION_TTL_HOURS = int(os.getenv("SESSION_TTL_HOURS", "24"))
COOKIE_NAME = "hostelos_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true" if IS_PRODUCTION else "false").lower() == "true"
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(5 * 1024 * 1024)))  # 5 MB
ALLOWED_UPLOAD_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}

# Optional External AI Provider Keys (strictly from env)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()

# Optional External Notification Integrations (honest status when not configured)
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
SMS_PROVIDER_KEY = os.getenv("SMS_PROVIDER_KEY", "").strip()
WHATSAPP_API_TOKEN = os.getenv("WHATSAPP_API_TOKEN", "").strip()

SLA_CHECK_INTERVAL_SECONDS = int(os.getenv("SLA_CHECK_INTERVAL_SECONDS", "30"))

# Roles
ROLE_STUDENT = "student"
ROLE_DEPT_ADMIN = "department_admin"
ROLE_WARDEN = "warden"

# Departments (slug -> display metadata)
DEPARTMENTS = [
    {
        "slug": "maintenance",
        "name": "Maintenance Head",
        "short_name": "Maintenance",
        "description": "Washing machines, water, plumbing, lifts, water coolers, and furniture repairs.",
    },
    {
        "slug": "housekeeping",
        "name": "Housekeeping Head",
        "short_name": "Housekeeping",
        "description": "Room and bathroom cleaning, dustbins, odour control, corridors, and pest management.",
    },
    {
        "slug": "mess",
        "name": "Mess Manager",
        "short_name": "Mess & Dining",
        "description": "Food quality, hygiene, dining hall cleanliness, drinking water safety, and quantity.",
    },
    {
        "slug": "it_network",
        "name": "IT/Network Admin",
        "short_name": "IT / Network",
        "description": "Wi-Fi connectivity, speed issues, dead zones, routers, and LAN ports.",
    },
    {
        "slug": "electrical",
        "name": "Electrical Supervisor",
        "short_name": "Electrical",
        "description": "Fans, lights, switchboards, power fluctuations, corridor lighting, and wiring hazards.",
    },
    {
        "slug": "security",
        "name": "Security Head",
        "short_name": "Security",
        "description": "Noise disturbances, unauthorized entry, CCTV, gates, and campus safety support.",
    },
    {
        "slug": "warden_office",
        "name": "Warden Office",
        "short_name": "Warden Office",
        "description": "Confidential personal matters, harassment, ragging, room changes, outpasses, and escalations.",
    },
]

# Complaint Categories & Subcategories (A - I)
COMPLAINT_CATEGORIES: Dict[str, Dict] = {
    "washing_machine": {
        "code": "A",
        "label": "Washing Machine",
        "default_department": "maintenance",
        "confidential": False,
        "subcategories": [
            "Washing machine not working",
            "Clothes stuck inside",
            "Water not draining",
            "Unusual noise",
            "Machine not starting",
        ],
    },
    "mess_food": {
        "code": "B",
        "label": "Mess and Food",
        "default_department": "mess",
        "confidential": False,
        "subcategories": [
            "Poor food quality",
            "Cold food",
            "Dirty dining tables",
            "Insects found in food",
            "Unsafe drinking water",
            "Insufficient food quantity",
        ],
    },
    "housekeeping": {
        "code": "C",
        "label": "Room Cleaning and Housekeeping",
        "default_department": "housekeeping",
        "confidential": False,
        "subcategories": [
            "Room not cleaned",
            "Bathroom not cleaned",
            "Dustbins not emptied",
            "Bad smell",
            "Pests or mosquitoes",
            "Corridor cleaning issues",
        ],
    },
    "water_plumbing": {
        "code": "D",
        "label": "Water and Plumbing",
        "default_department": "maintenance",
        "confidential": False,
        "subcategories": [
            "Water leakage",
            "No water supply",
            "Blocked drainage",
            "Broken taps or showers",
            "Low water pressure",
        ],
    },
    "electricity": {
        "code": "E",
        "label": "Electricity",
        "default_department": "electrical",
        "confidential": False,
        "subcategories": [
            "Fan not working",
            "Light not working",
            "Damaged switchboard",
            "Power fluctuations",
            "Exposed electrical wires",
            "Sparks or burning smell",
        ],
    },
    "wifi_internet": {
        "code": "F",
        "label": "Wi-Fi and Internet",
        "default_department": "it_network",
        "confidential": False,
        "subcategories": [
            "Cannot connect",
            "Slow internet",
            "No signal in certain rooms",
            "Frequent disconnections",
        ],
    },
    "personal_roommate": {
        "code": "G",
        "label": "Personal and Roommate Issues",
        "default_department": "warden_office",
        "confidential": True,
        "subcategories": [
            "Uncomfortable around roommates",
            "Disturbance",
            "Privacy concerns",
            "Harassment or bullying",
            "Ragging",
            "Room change request",
            "Personal safety concerns",
        ],
    },
    "outpass_gatepass": {
        "code": "H",
        "label": "Outpass and Gatepass",
        "default_department": "warden_office",
        "confidential": False,
        "subcategories": [
            "Day outpass",
            "Overnight leave",
            "Emergency leave",
            "Return-time extension",
        ],
    },
    "other": {
        "code": "I",
        "label": "Other Hostel Issues",
        "default_department": "maintenance",
        "confidential": False,
        "subcategories": [
            "Lift problems",
            "Water cooler problems",
            "Furniture damage",
            "Corridor lights",
            "Noise complaints",
            "Security concerns",
        ],
    },
}

OUTPASS_TYPES = [
    "Day outpass",
    "Overnight leave",
    "Emergency leave",
    "Return-time extension",
]

EMERGENCY_CATEGORIES = [
    "Fire or smoke",
    "Gas leakage",
    "Medical emergency",
    "Electric shock",
    "Exposed live wires or electrical sparks",
    "Serious water flooding",
    "Lift trapping",
    "Physical assault or immediate personal safety threats",
    "Unauthorised entry or serious security threats",
    "Structural damage or other immediate danger",
]

PRIORITIES = ["Low", "Medium", "High", "Critical"]

COMPLAINT_STATUSES = [
    "Submitted",
    "AI Analysing",
    "Assigned",
    "Accepted",
    "In Progress",
    "Waiting for Information",
    "Resolved",
    "Reopened",
    "Escalated",
    "Closed",
]

OPEN_STATUSES = {
    "Submitted",
    "AI Analysing",
    "Assigned",
    "Accepted",
    "In Progress",
    "Waiting for Information",
    "Reopened",
    "Escalated",
}

TERMINAL_STATUSES = {"Resolved", "Closed"}

# Allowed status transitions per role (deterministic state machine)
ALLOWED_STATUS_TRANSITIONS: Dict[str, List[str]] = {
    "Submitted": ["AI Analysing", "Assigned", "Escalated", "Closed"],
    "AI Analysing": ["Assigned", "Escalated"],
    "Assigned": ["Accepted", "In Progress", "Waiting for Information", "Resolved", "Escalated"],
    "Accepted": ["In Progress", "Waiting for Information", "Resolved", "Escalated"],
    "In Progress": ["Waiting for Information", "Resolved", "Escalated"],
    "Waiting for Information": ["In Progress", "Accepted", "Resolved", "Escalated"],
    "Resolved": ["Closed", "Reopened"],
    "Reopened": ["Assigned", "Accepted", "In Progress", "Waiting for Information", "Resolved", "Escalated"],
    "Escalated": ["Assigned", "Accepted", "In Progress", "Waiting for Information", "Resolved", "Closed"],
    "Closed": ["Reopened"],
}

DEFAULT_EMERGENCY_CONTACTS = [
    {"label": "Chief Warden (24x7 Desk)", "number": "+91-98480-11220", "type": "hostel"},
    {"label": "Hostel Security Control Room", "number": "+91-98480-11221", "type": "hostel"},
    {"label": "Campus Medical / Ambulance Desk", "number": "+91-98480-11222", "type": "hostel"},
    {"label": "Electrical Emergency Technician", "number": "+91-98480-11223", "type": "hostel"},
    {"label": "National Emergency Helpline (Manual Call)", "number": "112", "type": "external_manual"},
    {"label": "Fire Service (Manual Call)", "number": "101", "type": "external_manual"},
    {"label": "Ambulance (Manual Call)", "number": "108", "type": "external_manual"},
]


def get_ai_provider_status() -> Dict:
    """Honest disclosure of whether live external AI or local hybrid demo mode is active."""
    if GEMINI_API_KEY:
        return {
            "mode": "live_llm",
            "provider": "Google Gemini API",
            "model": GEMINI_MODEL,
            "embeddings": "local_tfidf_semantic",
            "label": "Live LLM + Deterministic Safety Rules",
        }
    if OPENAI_API_KEY:
        return {
            "mode": "live_llm",
            "provider": "OpenAI API",
            "model": OPENAI_MODEL,
            "embeddings": "local_tfidf_semantic",
            "label": "Live LLM + Deterministic Safety Rules",
        }
    return {
        "mode": "demo_local",
        "provider": "Local Hybrid NLU Engine (Demo Mode)",
        "model": "multilingual-rules-tfidf-v1",
        "embeddings": "local_tfidf_semantic",
        "label": "Demo Mode (No external LLM key configured) — Local Hybrid NLU + TF-IDF Embeddings + Deterministic Safety Rules",
    }


def get_notification_channel_status() -> Dict:
    """Honest status of optional notification providers."""
    return {
        "in_app": {"configured": True, "status": "active", "label": "In-App Notifications"},
        "email": {
            "configured": bool(SMTP_HOST),
            "status": "active" if SMTP_HOST else "not_configured",
            "label": "Email (SMTP)" if SMTP_HOST else "Email (Not Configured)",
        },
        "sms": {
            "configured": bool(SMS_PROVIDER_KEY),
            "status": "active" if SMS_PROVIDER_KEY else "not_configured",
            "label": "SMS Gateway" if SMS_PROVIDER_KEY else "SMS (Not Configured)",
        },
        "whatsapp": {
            "configured": bool(WHATSAPP_API_TOKEN),
            "status": "active" if WHATSAPP_API_TOKEN else "not_configured",
            "label": "WhatsApp Business API" if WHATSAPP_API_TOKEN else "WhatsApp (Not Configured)",
        },
    }
