"""Hybrid AI Complaint Intelligence Engine.

Combines:
1. Multilingual NLU (English, Telugu script/transliterated, Hindi script/transliterated).
2. Optional Live LLM REST API (Gemini / OpenAI) with clearly labelled local demo fallback.
3. Deterministic safety override rules (LLM can NEVER downgrade an emergency/safety hazard).
4. Semantic duplicate detection using scikit-learn TF-IDF + char n-gram cosine similarity.
5. Recurring hostel issue insights generated strictly from real database records.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity

    _HAS_SKLEARN = True
except ImportError:
    _HAS_SKLEARN = False

from config import (
    COMPLAINT_CATEGORIES,
    GEMINI_API_KEY,
    GEMINI_MODEL,
    OPENAI_API_KEY,
    OPENAI_MODEL,
    get_ai_provider_status,
)

PRIORITY_RANK = {"Low": 1, "Medium": 2, "High": 3, "Critical": 4}

# Multilingual keyword lexicon -> (category, subcategory, base_priority, dept_override)
CATEGORY_PATTERNS: List[Dict[str, Any]] = [
    # E. Electricity (critical hazards first)
    {
        "category": "electricity",
        "subcategory": "Sparks or burning smell",
        "priority": "Critical",
        "keywords": [
            "spark", "sparks", "burning smell", "short circuit", "smoke from switch",
            "fire", "electric shock", "current shock", "wire burning", "మెరుపులు",
            "కాలి వాసన", "షార్ట్ సర్క్యూట్", "चिंगारी", "जलने की बदबू", "शॉर्ट सर्किट",
            "shock laga", "aag", "burning",
        ],
    },
    {
        "category": "electricity",
        "subcategory": "Exposed electrical wires",
        "priority": "Critical",
        "keywords": [
            "exposed wire", "exposed electrical", "live wire", "open wire", "bare wire",
            "hanging wire", "naked wire", "తెరిచిన వైర్", "లైవ్ వైర్", "खुले तार",
            "खुला तार", "khula taar", "live taar",
        ],
    },
    {
        "category": "electricity",
        "subcategory": "Damaged switchboard",
        "priority": "High",
        "keywords": [
            "switchboard", "switch board", "broken socket", "socket", "plug point",
            "mcb", "breaker", "power fluctuation", "voltage", "స్విచ్", "సాకెట్",
            "स्विचबोर्ड", "सॉकेट", "voltage problem",
        ],
    },
    {
        "category": "electricity",
        "subcategory": "Power fluctuations",
        "priority": "Medium",
        "keywords": [
            "fluctuation", "voltage", "tripping", "power cut", "no electricity", "no power",
            "current ledu", "కరెంట్ లేదు", "बिजली नहीं", "bijli nahi", "power outage",
        ],
    },
    {
        "category": "electricity",
        "subcategory": "Fan not working",
        "priority": "Medium",
        "keywords": [
            "fan", "ceiling fan", "regulator", "ఫ్యాన్", "पंखा", "pankha", "fan not working",
            "fan panicheyatledu", "pankha kharab",
        ],
    },
    {
        "category": "electricity",
        "subcategory": "Light not working",
        "priority": "Low",
        "keywords": [
            "tube light", "tubelight", "bulb", "light not working", "room light", "lamp",
            "లైట్", "బల్బ్", "लाइट", "बल्ब", "bulb fused", "light panicheyatledu",
        ],
    },
    # G. Personal & Roommate Issues (strictly confidential -> Warden)
    {
        "category": "personal_roommate",
        "subcategory": "Ragging",
        "priority": "Critical",
        "keywords": [
            "ragging", "ragged", "senior forcing", "seniors harassing", "ర్యాగింగ్",
            "रैगिंग", "ragging ho rahi", "seniors ragging",
        ],
    },
    {
        "category": "personal_roommate",
        "subcategory": "Harassment or bullying",
        "priority": "Critical",
        "keywords": [
            "harassment", "harass", "bully", "bullying", "threaten", "threatening",
            "abuse", "assault", "stalking", "blackmail", "వేధింపులు", "బెదిరింపు",
            "उत्पीड़न", "धमकी", "बदमाशी", "mental torture",
        ],
    },
    {
        "category": "personal_roommate",
        "subcategory": "Personal safety concerns",
        "priority": "Critical",
        "keywords": [
            "unsafe", "personal safety", "scared", "afraid", "fear", "intruder",
            "not safe", "సురక్షితం కాదు", "భయంగా", "असुरक्षित", "डर लग रहा",
        ],
    },
    {
        "category": "personal_roommate",
        "subcategory": "Room change request",
        "priority": "Medium",
        "keywords": [
            "room change", "change room", "shift room", "transfer room", "new roommate",
            "రూమ్ మార్చండి", "कमरा बदलना", "room shift",
        ],
    },
    {
        "category": "personal_roommate",
        "subcategory": "Privacy concerns",
        "priority": "High",
        "keywords": [
            "privacy", "recording", "photo without permission", "camera", "peeping",
            "గోప్యత", "निजता", "without consent",
        ],
    },
    {
        "category": "personal_roommate",
        "subcategory": "Uncomfortable around roommates",
        "priority": "High",
        "keywords": [
            "roommate", "uncomfortable", "fight with roommate", "hostile", "disturbance from roommate",
            "రూమ్ మేట్", "रूममेट", "confidential", "personal issue",
        ],
    },
    # B. Mess and Food
    {
        "category": "mess_food",
        "subcategory": "Insects found in food",
        "priority": "Critical",
        "keywords": [
            "insect", "insects", "worm", "worms", "cockroach", "hair in food", "lizard",
            "contaminated", "food poison", "vomiting", "పురుగు", "పురుగులు", "कीड़ा",
            "कीड़े", "कॉकरोच", "keeda", "purugu",
        ],
    },
    {
        "category": "mess_food",
        "subcategory": "Unsafe drinking water",
        "priority": "Critical",
        "keywords": [
            "unsafe drinking water", "dirty drinking water", "muddy drinking", "smelly drinking water",
            "ro water", "contaminated water", "తాగునీరు కలుషితం", "गंदा पीने का पानी",
        ],
    },
    {
        "category": "mess_food",
        "subcategory": "Dirty dining tables",
        "priority": "Medium",
        "keywords": [
            "dining table", "dirty table", "mess table", "plates dirty", "utensil", "dining hall",
            "డైనింగ్ టేబుల్", "डाइनिंग टेबल", "plates not clean",
        ],
    },
    {
        "category": "mess_food",
        "subcategory": "Insufficient food quantity",
        "priority": "Medium",
        "keywords": [
            "food over", "not enough food", "insufficient", "less food", "empty tray",
            "ran out of food", "భోజనం సరిపోలేదు", "खाना कम", "khana khatam",
        ],
    },
    {
        "category": "mess_food",
        "subcategory": "Cold food",
        "priority": "Low",
        "keywords": [
            "cold food", "food is cold", "not hot", "stale", "చల్లని ఆహారం",
            "ठंडा खाना", "thanda khana", "cool rice",
        ],
    },
    {
        "category": "mess_food",
        "subcategory": "Poor food quality",
        "priority": "High",
        "keywords": [
            "poor food", "bad food", "food quality", "uncooked", "tasteless", "oily",
            "mess food", "sambar", "chapati", "food bagaledu", "ఆహారం బాగాలేదు",
            "భోజనం", "खाना खराब", "khana kharab", "mess",
        ],
    },
    # A. Washing Machine
    {
        "category": "washing_machine",
        "subcategory": "Clothes stuck inside",
        "priority": "High",
        "keywords": [
            "clothes stuck", "door jammed", "door locked", "laundry stuck", "kapde phans",
            "బట్టలు చిక్కుకున్నాయి", "कपड़े फंस",
        ],
    },
    {
        "category": "washing_machine",
        "subcategory": "Water not draining",
        "priority": "Medium",
        "keywords": [
            "washing machine drain", "not draining", "water stuck in machine", "spin cycle",
            "వాషింగ్ మెషీన్", "వాటర్ డ్రెయిన్", "वॉशिंग मशीन पानी",
        ],
    },
    {
        "category": "washing_machine",
        "subcategory": "Unusual noise",
        "priority": "Medium",
        "keywords": [
            "washing machine noise", "loud sound", "vibrating", "unusual noise", "drum shaking",
        ],
    },
    {
        "category": "washing_machine",
        "subcategory": "Washing machine not working",
        "priority": "Medium",
        "keywords": [
            "washing machine", "laundry machine", "washer", "machine not starting",
            "machine not working", "వాషింగ్ మెషీన్ పని చేయడం లేదు", "वॉशिंग मशीन खराब",
            "washing",
        ],
    },
    # D. Water and Plumbing
    {
        "category": "water_plumbing",
        "subcategory": "No water supply",
        "priority": "High",
        "keywords": [
            "no water", "water supply", "tank empty", "water stopped", "no water in tap",
            "నీరు రావడం లేదు", "నీళ్ళు లేవు", "पानी नहीं आ रहा", "paani nahi", "neellu levu",
        ],
    },
    {
        "category": "water_plumbing",
        "subcategory": "Water leakage",
        "priority": "High",
        "keywords": [
            "water leak", "leaking", "leakage", "pipe leak", "pipe burst", "water dripping",
            "collecting near", "flood", "puddle", "overflowing", "seepage", "నీరు కారుతోంది",
            "లీకేజీ", "పైప్ లీక్", "पानी टपक", "लीकेज", "पाइप लीक", "paani leak", "neeru leak",
        ],
    },
    {
        "category": "water_plumbing",
        "subcategory": "Blocked drainage",
        "priority": "High",
        "keywords": [
            "blocked drain", "drainage blocked", "clogged", "drain overflow", "sink blocked",
            "commode blocked", "toilet blocked", "డ్రైనేజీ", "नाली जाम", "blocked",
        ],
    },
    {
        "category": "water_plumbing",
        "subcategory": "Broken taps or showers",
        "priority": "Medium",
        "keywords": [
            "broken tap", "tap broken", "shower", "faucet", "flush", "health faucet",
            "ట్యాప్", "షవర్", "नल टूटा", "शावर", "nal",
        ],
    },
    {
        "category": "water_plumbing",
        "subcategory": "Low water pressure",
        "priority": "Low",
        "keywords": [
            "low pressure", "water pressure", "slow water", "weak flow", "తక్కువ నీటి ఒత్తిడి",
            "पानी का प्रेशर कम",
        ],
    },
    # C. Room Cleaning and Housekeeping
    {
        "category": "housekeeping",
        "subcategory": "Pests or mosquitoes",
        "priority": "High",
        "keywords": [
            "mosquito", "mosquitoes", "pest", "cockroach", "rat", "mice", "bedbug", "bed bug",
            "ants", "termite", "దోమలు", "ఎలుక", "मच्छर", "चूहा", "machar", "domalu",
        ],
    },
    {
        "category": "housekeeping",
        "subcategory": "Bathroom not cleaned",
        "priority": "Medium",
        "keywords": [
            "bathroom not clean", "washroom dirty", "toilet dirty", "dirty bathroom",
            "bathroom cleaning", "బాత్‌రూమ్", "బాత్రూమ్", "बाथरूम गंदा", "washroom",
        ],
    },
    {
        "category": "housekeeping",
        "subcategory": "Dustbins not emptied",
        "priority": "Medium",
        "keywords": [
            "dustbin", "garbage", "trash", "bin full", "bin overflow", "waste",
            "చెత్తబుట్ట", "చెత్త", "कूड़ेदान", "कचरा", "kachra",
        ],
    },
    {
        "category": "housekeeping",
        "subcategory": "Bad smell",
        "priority": "Medium",
        "keywords": [
            "bad smell", "foul smell", "stinking", "stink", "odour", "odor", "chedda vasana",
            "దుర్వాసన", "बदबू", "badbu",
        ],
    },
    {
        "category": "housekeeping",
        "subcategory": "Corridor cleaning issues",
        "priority": "Low",
        "keywords": [
            "corridor dirty", "corridor not clean", "hallway dirty", "stairs dirty", "mopping",
            "కారిడార్", "गलियारा गंदा",
        ],
    },
    {
        "category": "housekeeping",
        "subcategory": "Room not cleaned",
        "priority": "Low",
        "keywords": [
            "room not cleaned", "not cleaned", "sweeping", "cleaning", "housekeeping", "dirty room",
            "రూమ్ క్లీన్", "శుభ్రం", "कमरा साफ नहीं", "safai",
        ],
    },
    # F. Wi-Fi and Internet
    {
        "category": "wifi_internet",
        "subcategory": "No signal in certain rooms",
        "priority": "Medium",
        "keywords": [
            "no signal", "dead zone", "weak signal", "wifi range", "no wifi in room",
            "సిగ్నల్ లేదు", "सिग्नल नहीं",
        ],
    },
    {
        "category": "wifi_internet",
        "subcategory": "Frequent disconnections",
        "priority": "Medium",
        "keywords": [
            "disconnect", "dropping", "keeps disconnecting", "unstable wifi", "intermittent",
            "డిస్కనెక్ట్", "बार-बार बंद",
        ],
    },
    {
        "category": "wifi_internet",
        "subcategory": "Slow internet",
        "priority": "Low",
        "keywords": [
            "slow internet", "slow wifi", "buffering", "high ping", "low speed", "speed",
            "నెమ్మదిగా", "धीमा इंटरनेट", "net slow",
        ],
    },
    {
        "category": "wifi_internet",
        "subcategory": "Cannot connect",
        "priority": "Medium",
        "keywords": [
            "wifi", "wi-fi", "internet", "router", "lan port", "ethernet", "cannot connect",
            "not connecting", "వైఫై", "ఇంటర్నెట్", "वाईफाई", "इंटरनेट", "net nahi", "wifi nahi",
        ],
    },
    # H. Outpass (if mentioned conversationally)
    {
        "category": "outpass_gatepass",
        "subcategory": "Day outpass",
        "priority": "Low",
        "keywords": ["outpass", "gatepass", "gate pass", "leave permission", "overnight leave", "అవుట్ పాస్", "आउटपास"],
    },
    # I. Other Hostel Issues
    {
        "category": "other",
        "subcategory": "Lift problems",
        "priority": "High",
        "keywords": ["lift", "elevator", "lift stuck", "lift not working", "trapped in lift", "లిఫ్ట్", "लिफ्ट"],
    },
    {
        "category": "other",
        "subcategory": "Water cooler problems",
        "priority": "Medium",
        "keywords": ["water cooler", "cooler not cooling", "cooler", "dispenser", "వాటర్ కూలర్", "वाटर कूलर"],
    },
    {
        "category": "other",
        "subcategory": "Corridor lights",
        "priority": "Medium",
        "keywords": ["corridor light", "hallway light", "staircase light", "dark corridor", "streetlight"],
    },
    {
        "category": "other",
        "subcategory": "Security concerns",
        "priority": "High",
        "keywords": [
            "security", "stranger", "unauthorised entry", "unauthorized", "theft", "stolen",
            "missing item", "cctv", "gate open", "guard", "సెక్యూరిటీ", "దొంగతనం", "चोरी", "सुरक्षा",
        ],
    },
    {
        "category": "other",
        "subcategory": "Noise complaints",
        "priority": "Low",
        "keywords": ["noise", "loud music", "shouting", "party", "disturbing", "శబ్దం", "शोर"],
    },
    {
        "category": "other",
        "subcategory": "Furniture damage",
        "priority": "Low",
        "keywords": [
            "furniture", "chair", "table", "bed", "cot", "cupboard", "wardrobe", "almirah",
            "door lock", "window glass", "hinge", "మంచం", "కుర్చీ", "दरवाजा", "कुर्सी", "मेज",
        ],
    },
]

# Deterministic Safety Override Rules (NEVER overridden by LLM)
SAFETY_RULES: List[Dict[str, Any]] = [
    {
        "id": "electrical_fire_hazard",
        "min_priority": "Critical",
        "alert_warden": True,
        "requires_human_review": True,
        "category": "electricity",
        "keywords": [
            "spark", "sparks", "burning smell", "short circuit", "exposed wire",
            "exposed electrical", "live wire", "bare wire", "electric shock",
            "current shock", "wire burning", "fire", "smoke", "షార్ట్ సర్క్యూట్",
            "కాలి వాసన", "चिंगारी", "खुला तार", "खुले तार", "aag",
        ],
        "reason": "Potential electrical fire/shock hazard detected by deterministic safety rule.",
    },
    {
        "id": "gas_or_medical_emergency",
        "min_priority": "Critical",
        "alert_warden": True,
        "requires_human_review": True,
        "keywords": [
            "gas leak", "lpg leak", "gas smell", "medical emergency", "unconscious",
            "bleeding", "fainted", "seizure", "chest pain", "suicide", "self harm",
        ],
        "reason": "Life-safety or medical emergency phrase detected; immediate warden alert enforced.",
    },
    {
        "id": "lift_trapping",
        "min_priority": "Critical",
        "alert_warden": True,
        "requires_human_review": True,
        "category": "other",
        "keywords": ["trapped in lift", "stuck in lift", "lift trapped", "stuck inside elevator"],
        "reason": "Lift entrapment detected; escalated to Critical with immediate warden alert.",
    },
    {
        "id": "ragging_harassment_safety",
        "min_priority": "Critical",
        "alert_warden": True,
        "requires_human_review": True,
        "category": "personal_roommate",
        "confidential": True,
        "keywords": [
            "ragging", "harassment", "bullying", "physical assault", "attacked",
            "threatened", "stalking", "sexual harassment", "blackmail", "ర్యాగింగ్",
            "వేధింపులు", "रैगिंग", "उत्पीड़न", "threat",
        ],
        "reason": "Sensitive safety/ragging/harassment concern locked to Critical & Confidential Warden review.",
    },
    {
        "id": "food_contamination",
        "min_priority": "High",
        "alert_warden": True,
        "requires_human_review": True,
        "category": "mess_food",
        "keywords": [
            "insect", "insects", "worm", "cockroach", "lizard", "food poison",
            "unsafe drinking water", "contaminated water", "పురుగు", "कीड़ा",
        ],
        "reason": "Food/water hygiene hazard locked to minimum High severity with Warden notification.",
    },
    {
        "id": "major_flooding",
        "min_priority": "High",
        "alert_warden": True,
        "keywords": [
            "flooding", "flood", "pipe burst", "water everywhere", "major leak",
            "entering rooms", "heavy leakage",
        ],
        "reason": "Major water flooding hazard escalated to minimum High severity.",
    },
]

STOPWORDS = {
    "the", "is", "are", "was", "were", "in", "on", "at", "to", "for", "of", "a", "an",
    "and", "or", "my", "our", "near", "from", "since", "has", "have", "been", "there",
    "this", "that", "very", "please", "help", "room", "block", "floor", "hostel",
    "not", "no", "it", "be", "with", "into", "outside", "inside",
}


def detect_language(text: str) -> str:
    """Detect English, Telugu (script or transliterated), or Hindi (Devanagari or Hinglish)."""
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    if re.search(r"[\u0900-\u097F]", text):
        return "hi"

    lower = f" {text.lower()} "
    telugu_markers = ["ledu", "undi", "neeru", "neellu", "panicheyatledu", "bagaledu", "domalu", "purugu", "vasana"]
    hindi_markers = ["nahi", "kharab", "paani", "pankha", "bijli", "khana", "ganda", "bahut", "ho rahi", "kamra", "badbu", "machar", "taar"]
    if any(f" {m} " in lower or m in lower for m in telugu_markers):
        return "te"
    if any(f" {m} " in lower or m in lower for m in hindi_markers):
        return "hi"
    return "en"


def extract_location(text: str, default_block: str = "", default_floor: str = "", default_room: str = "") -> Dict[str, str]:
    """Extract block, floor, and room mentions from natural language."""
    block = ""
    floor = ""
    room = ""

    m_block = re.search(r"\bblock[\s\-]*([A-Za-z0-9])\b", text, re.IGNORECASE)
    if not m_block:
        m_block = re.search(r"\b([A-D])[\s\-]*block\b", text, re.IGNORECASE)
    if m_block:
        block = f"Block {m_block.group(1).upper()}"

    m_floor = re.search(r"\b(\d+)(?:st|nd|rd|th)?[\s\-]*floor\b", text, re.IGNORECASE)
    if not m_floor:
        word_floors = {"ground": "0", "first": "1", "second": "2", "third": "3", "fourth": "4", "fifth": "5"}
        for word, num in word_floors.items():
            if re.search(rf"\b{word}[\s\-]*floor\b", text, re.IGNORECASE):
                floor = num
                break
    else:
        floor = m_floor.group(1)

    m_room = re.search(r"\b(?:room|rm|no\.?)[\s\-]*([A-Za-z]?\d{2,4})\b", text, re.IGNORECASE)
    if not m_room:
        # Handle "outside 204" or "near 204"
        m_room = re.search(r"\b(?:near|outside|in front of|opp(?:osite)?)\s+([A-Za-z]?\d{3})\b", text, re.IGNORECASE)
    if m_room:
        room = m_room.group(1).upper()
        if not floor and room and room[-3:-2].isdigit() and len(room) >= 3:
            # Infer floor from room number like 204 -> floor 2
            digit_prefix = re.match(r"^[A-Za-z]?(\d)", room)
            if digit_prefix:
                floor = digit_prefix.group(1)

    return {
        "hostel_block": block or default_block,
        "floor_number": floor or default_floor,
        "room_number": room or default_room,
        "extracted_from_text": bool(block or floor or room),
    }


def _apply_safety_rules(text: str, category: str, priority: str, is_confidential: bool) -> Dict[str, Any]:
    """Deterministic safety guardrail. Never downgrades severity."""
    lower = text.lower()
    triggered_rules: List[Dict[str, Any]] = []
    final_priority = priority
    alert_warden = False
    requires_human_review = False
    forced_confidential = is_confidential
    forced_category = category

    for rule in SAFETY_RULES:
        matched_kw = [kw for kw in rule["keywords"] if kw in lower]
        if matched_kw:
            triggered_rules.append({"id": rule["id"], "matched": matched_kw[:3], "reason": rule["reason"]})
            if PRIORITY_RANK.get(rule["min_priority"], 1) > PRIORITY_RANK.get(final_priority, 1):
                final_priority = rule["min_priority"]
            if rule.get("alert_warden"):
                alert_warden = True
            if rule.get("requires_human_review"):
                requires_human_review = True
            if rule.get("confidential"):
                forced_confidential = True
            if rule.get("category") and rule["id"] in {"ragging_harassment_safety", "electrical_fire_hazard", "lift_trapping"}:
                forced_category = rule["category"]

    # Always elevate confidentiality for personal_roommate category
    if forced_category == "personal_roommate":
        forced_confidential = True
        alert_warden = True
        requires_human_review = True

    return {
        "triggered": bool(triggered_rules),
        "rules": triggered_rules,
        "final_priority": final_priority,
        "final_category": forced_category,
        "alert_warden": alert_warden,
        "requires_human_review": requires_human_review,
        "is_confidential": forced_confidential,
        "reason": "; ".join(r["reason"] for r in triggered_rules),
    }


def _local_classify(text: str, hint_category: str = "", hint_subcategory: str = "") -> Dict[str, Any]:
    lower = text.lower()
    best_score = 0
    best_match: Optional[Dict[str, Any]] = None

    for pattern in CATEGORY_PATTERNS:
        hits = sum(len(kw.split()) + 1 for kw in pattern["keywords"] if kw in lower)
        if hits > best_score:
            best_score = hits
            best_match = pattern

    if best_match:
        cat = best_match["category"]
        sub = best_match["subcategory"]
        prio = best_match["priority"]
        confidence = min(0.96, 0.58 + best_score * 0.09)
    elif hint_category in COMPLAINT_CATEGORIES:
        cat = hint_category
        sub = hint_subcategory or COMPLAINT_CATEGORIES[cat]["subcategories"][0]
        prio = "Medium"
        confidence = 0.62
    else:
        cat = "other"
        sub = hint_subcategory or "Furniture damage"
        prio = "Low"
        confidence = 0.45

    # Respect explicit student severity cues (e.g., "urgent", "since 3 days", "severe")
    if any(w in lower for w in ["urgent", "emergency", "immediately", "severe", "dangerous", "huge"]):
        if prio == "Low":
            prio = "Medium"
        elif prio == "Medium":
            prio = "High"
    elif any(w in lower for w in ["yesterday", "since 2 days", "since 3 days", "whole week", "again"]):
        if prio == "Low":
            prio = "Medium"

    # Intelligent routing for category I ("Other Hostel Issues")
    dept_slug = COMPLAINT_CATEGORIES[cat]["default_department"]
    if cat == "other":
        if sub in {"Noise complaints", "Security concerns"}:
            dept_slug = "security"
        elif sub == "Corridor lights":
            dept_slug = "electrical"
        else:
            dept_slug = "maintenance"

    return {
        "category": cat,
        "subcategory": sub,
        "priority": prio,
        "department_slug": dept_slug,
        "confidence": round(confidence, 2),
        "reasoning": (
            f"Matched multilingual domain patterns for {COMPLAINT_CATEGORIES[cat]['label']} "
            f"({sub}) with recommended department '{dept_slug}'."
        ),
    }


def _try_live_llm_classify(text: str, location_hint: Dict[str, str]) -> Optional[Dict[str, Any]]:
    """Call configured Gemini or OpenAI REST endpoint if API key is present."""
    status = get_ai_provider_status()
    if status["mode"] != "live_llm":
        return None

    categories_spec = {k: v["subcategories"] for k, v in COMPLAINT_CATEGORIES.items()}
    prompt = (
        "You are an AI complaint triage assistant for a university hostel.\n"
        "Analyze the student complaint (may be English, Telugu, or Hindi) and return ONLY strict JSON with keys:\n"
        "category (one of: " + ", ".join(COMPLAINT_CATEGORIES.keys()) + "),\n"
        "subcategory (closest match from allowed list),\n"
        "priority (Low|Medium|High|Critical),\n"
        "department_slug (maintenance|housekeeping|mess|it_network|electrical|security|warden_office),\n"
        "confidence (0.0 to 1.0),\n"
        "reasoning (1 concise sentence, non-judgmental, no disciplinary decisions).\n\n"
        f"Allowed subcategories: {json.dumps(categories_spec)}\n"
        f"Location hint: {json.dumps(location_hint)}\n"
        f"Complaint text: {text}\n"
    )

    try:
        if GEMINI_API_KEY:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
            resp = requests.post(
                url,
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0.1}},
                timeout=8,
            )
            resp.raise_for_status()
            raw = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        else:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": OPENAI_MODEL,
                    "temperature": 0.1,
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                },
                timeout=8,
            )
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"]

        # Strip markdown fences if returned
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.IGNORECASE)
        parsed = json.loads(raw)
        if parsed.get("category") not in COMPLAINT_CATEGORIES:
            return None
        if parsed.get("priority") not in PRIORITY_RANK:
            parsed["priority"] = "Medium"
        return {
            "category": parsed["category"],
            "subcategory": str(parsed.get("subcategory", "")),
            "priority": parsed["priority"],
            "department_slug": str(parsed.get("department_slug", COMPLAINT_CATEGORIES[parsed["category"]]["default_department"])),
            "confidence": round(float(parsed.get("confidence", 0.85)), 2),
            "reasoning": str(parsed.get("reasoning", "Classified by live LLM provider."))[:300],
        }
    except Exception:
        # Fall back cleanly to local engine without pretending live LLM succeeded
        return None


def analyze_complaint(
    description: str,
    title: str = "",
    hint_category: str = "",
    hint_subcategory: str = "",
    student_block: str = "",
    student_floor: str = "",
    student_room: str = "",
    explicit_confidential: bool = False,
) -> Dict[str, Any]:
    """Run NLU + classification + deterministic safety guardrails."""
    combined = f"{title} {description}".strip()
    detected_lang = detect_language(combined)
    location = extract_location(combined, student_block, student_floor, student_room)

    provider_info = get_ai_provider_status()
    llm_result = _try_live_llm_classify(combined, location)
    if llm_result:
        base_result = llm_result
        used_mode = "live_llm"
        used_provider = f"{provider_info['provider']} ({provider_info['model']})"
    else:
        base_result = _local_classify(combined, hint_category, hint_subcategory)
        used_mode = "demo_local"
        used_provider = "Local Hybrid NLU Engine (Demo Mode)"

    # If user explicitly picked a category and text had weak match, keep user's category
    if hint_category in COMPLAINT_CATEGORIES and base_result["confidence"] < 0.65:
        base_result["category"] = hint_category
        if hint_subcategory:
            base_result["subcategory"] = hint_subcategory
        base_result["department_slug"] = COMPLAINT_CATEGORIES[hint_category]["default_department"]

    # Deterministic Safety Guardrail (cannot be overridden by LLM)
    safety = _apply_safety_rules(
        combined,
        category=base_result["category"],
        priority=base_result["priority"],
        is_confidential=explicit_confidential or COMPLAINT_CATEGORIES[base_result["category"]]["confidential"],
    )

    final_category = safety["final_category"]
    final_dept = base_result["department_slug"]
    if final_category == "personal_roommate" or safety["is_confidential"]:
        final_dept = "warden_office"
    elif final_category == "electricity" and safety["triggered"]:
        final_dept = "electrical"
    elif final_category != base_result["category"]:
        final_dept = COMPLAINT_CATEGORIES[final_category]["default_department"]

    disclaimer = ""
    if safety["is_confidential"] or final_category == "personal_roommate":
        disclaimer = (
            "Human review required. AI does not make disciplinary decisions, medical diagnoses, "
            "or final judgments on sensitive complaints."
        )

    return {
        "mode": used_mode,
        "provider": used_provider,
        "detected_language": detected_lang,
        "predicted_category": base_result["category"],
        "final_category": final_category,
        "category_label": COMPLAINT_CATEGORIES[final_category]["label"],
        "subcategory": base_result["subcategory"],
        "predicted_priority": base_result["priority"],
        "final_priority": safety["final_priority"],
        "severity_score": PRIORITY_RANK[safety["final_priority"]],
        "predicted_department_slug": final_dept,
        "location": location,
        "confidence": base_result["confidence"],
        "is_confidential": safety["is_confidential"],
        "safety_override_triggered": safety["triggered"],
        "safety_override_reason": safety["reason"],
        "safety_rules": safety["rules"],
        "warden_alerted": safety["alert_warden"],
        "requires_human_review": safety["requires_human_review"],
        "reasoning_summary": base_result["reasoning"],
        "disclaimer": disclaimer,
    }


def _word_ngrams(text: str) -> Counter:
    toks = text.split()
    grams: List[str] = list(toks)
    grams.extend(f"{toks[i]} {toks[i + 1]}" for i in range(len(toks) - 1))
    return Counter(grams)


def _char_ngrams(text: str) -> Counter:
    grams: List[str] = []
    for tok in text.split():
        padded = f" {tok} "
        for n in (3, 4, 5):
            if len(padded) >= n:
                grams.extend(padded[i : i + n] for i in range(len(padded) - n + 1))
    return Counter(grams)


def _pure_tfidf_cosine(tokenizer, corpus: List[str]) -> List[float]:
    n_docs = len(corpus)
    tfs = [tokenizer(doc) for doc in corpus]
    df: Counter = Counter()
    for tf in tfs:
        for term in tf:
            df[term] += 1
    idf = {term: math.log((1 + n_docs) / (1 + count)) + 1.0 for term, count in df.items()}

    def vectorize(tf: Counter) -> Tuple[Dict[str, float], float]:
        vec = {term: freq * idf[term] for term, freq in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return vec, norm

    q_vec, q_norm = vectorize(tfs[0])
    sims: List[float] = []
    for tf in tfs[1:]:
        d_vec, d_norm = vectorize(tf)
        dot = sum(val * d_vec.get(term, 0.0) for term, val in q_vec.items())
        sims.append(dot / (q_norm * d_norm))
    return sims


def _normalize_for_similarity(text: str) -> str:
    clean = re.sub(r"[^a-z0-9\u0900-\u097F\u0C00-\u0C7F\s]", " ", text.lower())
    tokens = [t for t in clean.split() if len(t) > 1 and t not in STOPWORDS]
    # Add light domain synonym folding so "pipe leakage" & "water leaking" align tightly
    folds = {
        "leaking": "leak",
        "leakage": "leak",
        "dripping": "leak",
        "collecting": "leak",
        "pipe": "water",
        "pipes": "water",
        "tap": "water",
        "bathroom": "washroom",
        "toilet": "washroom",
        "corridor": "hallway",
        "broken": "damaged",
        "slow": "weak",
        "internet": "wifi",
        "network": "wifi",
        "disconnecting": "disconnect",
        "fan": "fan",
        "pankha": "fan",
        "paani": "water",
        "neeru": "water",
    }
    folded = [folds.get(t, t) for t in tokens]
    return " ".join(folded)


def find_similar_complaints(
    conn: sqlite3.Connection,
    description: str,
    title: str,
    category: str,
    hostel_block: str,
    floor_number: str,
    room_number: str,
    is_confidential: bool,
    exclude_complaint_id: str = "",
) -> List[Dict[str, Any]]:
    """Find semantically related open complaints using TF-IDF + char n-gram cosine similarity.

    Never compares or exposes confidential personal complaints across students.
    """
    if is_confidential:
        return []

    cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
    rows = conn.execute(
        """
        SELECT c.id, c.ticket_code, c.title, c.description, c.category, c.subcategory,
               c.hostel_block, c.floor_number, c.room_number, c.status, c.priority,
               c.created_at,
               (SELECT icl.incident_id FROM incident_complaint_links icl
                WHERE icl.complaint_id = c.id AND icl.link_status != 'dismissed'
                ORDER BY icl.created_at DESC LIMIT 1) AS incident_id
        FROM complaints c
        WHERE c.is_confidential = 0
          AND c.status NOT IN ('Closed')
          AND c.created_at >= ?
          AND c.id != ?
        ORDER BY c.created_at DESC
        LIMIT 80
        """,
        (cutoff, exclude_complaint_id),
    ).fetchall()

    if not rows:
        return []

    query_text = _normalize_for_similarity(f"{title} {description}")
    if not query_text.strip():
        return []

    docs = [_normalize_for_similarity(f"{r['title']} {r['description']} {r['subcategory']}") for r in rows]
    corpus = [query_text] + docs

    try:
        if _HAS_SKLEARN:
            word_vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
            w_mat = word_vec.fit_transform(corpus)
            word_sims = [float(x) for x in cosine_similarity(w_mat[0:1], w_mat[1:]).flatten()]

            char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1)
            c_mat = char_vec.fit_transform(corpus)
            char_sims = [float(x) for x in cosine_similarity(c_mat[0:1], c_mat[1:]).flatten()]
        else:
            # Lightweight pure-Python TF-IDF + char n-gram cosine similarity (serverless-friendly)
            word_sims = _pure_tfidf_cosine(_word_ngrams, corpus)
            char_sims = _pure_tfidf_cosine(_char_ngrams, corpus)
    except Exception:
        return []

    matches: List[Dict[str, Any]] = []
    for idx, r in enumerate(rows):
        base_sim = float(0.62 * word_sims[idx] + 0.38 * char_sims[idx])
        bonus = 0.0
        reasons: List[str] = []

        if r["category"] == category:
            bonus += 0.14
            reasons.append("same category")
        if hostel_block and r["hostel_block"] and r["hostel_block"].lower() == hostel_block.lower():
            bonus += 0.10
            reasons.append(f"same block ({hostel_block})")
        if floor_number and r["floor_number"] and str(r["floor_number"]) == str(floor_number):
            bonus += 0.08
            reasons.append(f"same floor ({floor_number})")
        if room_number and r["room_number"] and r["room_number"].lower() == room_number.lower():
            bonus += 0.10
            reasons.append(f"same room ({room_number})")

        score = min(0.99, base_sim + bonus)
        if score >= 0.38:
            match_tier = "probable" if score >= 0.62 else "pending_review"
            matches.append(
                {
                    "complaint_id": r["id"],
                    "ticket_code": r["ticket_code"],
                    "title": r["title"],
                    "category": r["category"],
                    "hostel_block": r["hostel_block"],
                    "floor_number": r["floor_number"],
                    "room_number": r["room_number"],
                    "status": r["status"],
                    "incident_id": r["incident_id"],
                    "similarity_score": round(score, 3),
                    "match_tier": match_tier,
                    "match_reason": f"Semantic text similarity ({int(base_sim * 100)}%) + "
                    + (", ".join(reasons) if reasons else "cross-location pattern"),
                }
            )

    matches.sort(key=lambda m: m["similarity_score"], reverse=True)
    return matches[:5]


def generate_hostel_insights(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Generate actionable recurring issue insights from real database records."""
    insights: List[Dict[str, Any]] = []

    rows = conn.execute(
        """
        SELECT c.id, c.category, c.subcategory, c.hostel_block, c.floor_number, c.priority,
               c.status, c.is_overdue, c.is_confidential, d.short_name AS dept_name
        FROM complaints c
        LEFT JOIN departments d ON d.id = c.assigned_department_id
        WHERE c.is_confidential = 0
        """
    ).fetchall()

    if not rows:
        return insights

    # 1. Block + Category hotspots
    block_cat = Counter()
    block_floor_cat = Counter()
    overdue_by_dept = Counter()
    open_by_cat = Counter()
    for r in rows:
        cat_label = COMPLAINT_CATEGORIES.get(r["category"], {}).get("label", r["category"])
        if r["hostel_block"]:
            block_cat[(r["hostel_block"], cat_label)] += 1
        if r["hostel_block"] and r["floor_number"]:
            block_floor_cat[(r["hostel_block"], r["floor_number"], cat_label)] += 1
        if r["is_overdue"] and r["dept_name"]:
            overdue_by_dept[r["dept_name"]] += 1
        if r["status"] not in ("Resolved", "Closed"):
            open_by_cat[cat_label] += 1

    for (block, floor, cat_label), count in block_floor_cat.most_common(3):
        if count >= 2:
            insights.append(
                {
                    "id": f"hotspot_{block}_{floor}_{cat_label}",
                    "type": "recurring_cluster",
                    "severity": "warning" if count < 4 else "critical",
                    "title": f"Recurring {cat_label} issue in {block}, Floor {floor}",
                    "description": f"{count} complaints logged for {cat_label} around {block} Floor {floor}. Recommend preventive inspection rather than isolated fixes.",
                    "metric": f"{count} reports",
                }
            )

    for (block, cat_label), count in block_cat.most_common(3):
        if count >= 3 and not any(block in i["title"] and cat_label in i["title"] for i in insights):
            insights.append(
                {
                    "id": f"block_{block}_{cat_label}",
                    "type": "block_pattern",
                    "severity": "warning",
                    "title": f"Elevated {cat_label} volume in {block}",
                    "description": f"{block} accounts for {count} {cat_label} complaints across floors.",
                    "metric": f"{count} reports",
                }
            )

    for dept_name, count in overdue_by_dept.most_common(2):
        if count >= 1:
            insights.append(
                {
                    "id": f"sla_{dept_name}",
                    "type": "sla_bottleneck",
                    "severity": "critical",
                    "title": f"SLA attention needed: {dept_name}",
                    "description": f"{dept_name} currently has {count} overdue complaint(s) requiring escalation or reallocation.",
                    "metric": f"{count} overdue",
                }
            )

    # 3. Shared incident clusters
    inc_rows = conn.execute(
        """
        SELECT incident_code, title, hostel_block, floor_number, complaint_count, status
        FROM incidents
        WHERE complaint_count >= 2 AND status != 'Closed'
        ORDER BY complaint_count DESC
        LIMIT 2
        """
    ).fetchall()
    for inc in inc_rows:
        insights.append(
            {
                "id": f"inc_{inc['incident_code']}",
                "type": "shared_incident",
                "severity": "info",
                "title": f"Linked Incident {inc['incident_code']}: {inc['title']}",
                "description": f"{inc['complaint_count']} individual student reports are linked under this shared root incident so staff can coordinate a single fix while tracking every student.",
                "metric": f"{inc['complaint_count']} linked",
            }
        )

    # 4. Top active category
    if open_by_cat:
        top_cat, top_count = open_by_cat.most_common(1)[0]
        insights.append(
            {
                "id": f"top_open_{top_cat}",
                "type": "workload_trend",
                "severity": "info",
                "title": f"Highest active category: {top_cat}",
                "description": f"{top_count} open complaint(s) are currently active in {top_cat}.",
                "metric": f"{top_count} open",
            }
        )

    return insights[:6]
