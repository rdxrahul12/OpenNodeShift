# OpenNodeShift — detection engine (AGPL-3.0-or-later)
"""Detect personal data in text, mask it with <TYPE_N> placeholders, and restore it.

Clean-room implementation of research/specs/anonymization.md (MVP scope):
- deterministic rules + checksums (emails, phones, IBAN, cards, Emirates ID,
  TRN, IPs, API keys/secrets, confidentiality markers, health context, amounts)
- an English NER model (spaCy, configurable with ONDS_NER_MODEL; falls back
  to the deterministic name/organisation heuristic when the model is missing)
- custom keyword/regex entities
- per-conversation placeholder map with alias reuse and literal escaping
- restore with unknown/malformed placeholder warnings

Rules come first, names second.
"""

from __future__ import annotations

import base64
import os
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any

# Type names from the SPEC.
T_LITERAL = "LITERAL"
T_PERSON = "PERSON"
T_ORG = "ORGANIZATION"
T_EMAIL = "EMAIL_ADDRESS"
T_PHONE = "PHONE_NUMBER"
T_EMIRATES_ID = "EMIRATES_ID"
T_IBAN = "IBAN"
T_CARD = "CARD"
T_TRN = "TRN"
T_HEALTH = "HEALTH"
T_API_KEY = "API_KEY"
T_IP = "IP"
T_CONFIDENTIAL = "CONFIDENTIAL"
T_AMOUNT = "AMOUNT"

DEFAULT_TYPES = {
    T_PERSON, T_ORG, T_EMAIL, T_PHONE, T_EMIRATES_ID, T_IBAN, T_CARD,
    T_TRN, T_HEALTH, T_API_KEY, T_IP, T_CONFIDENTIAL, T_AMOUNT,
}

PLACEHOLDER_RE = re.compile(r"<([A-Za-z][A-Za-z0-9_]*)_([1-9][0-9]*)>")
PLACEHOLDER_SHAPE_RE = re.compile(r"<([A-Za-z][A-Za-z0-9_]*_[1-9][0-9]*)>")

_ARABIC_DIGITS = {ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")}
_ARABIC_DIGITS.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})

_CONFIDENTIAL_RE = re.compile(r"\bCONFIDENTIAL\.?\s+Do not forward\.?", re.IGNORECASE)
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(
    r"(?<![\d])(?:(?:\+971|00971)[\s\-]?\d(?:[\s\-]?\d){6,10}|05\d[\s\-]?\d{3}[\s\-]?\d{4})(?![\d])"
)
_IBAN_RE = re.compile(r"(?<![A-Za-z0-9])AE\d{2}(?:[\s\-]?\d){19}(?![A-Za-z0-9])")
_EMIRATES_ID_RE = re.compile(r"(?<!\d)784[\s\-]?\d{4}[\s\-]?\d{7}[\s\-]?\d(?!\d)")
_TRN_RE = re.compile(r"(?<!\d)1\d{14}(?!\d)")
_CARD_RE = re.compile(r"(?<![\d])(?:\d[ \-]?){12,18}\d(?![\d])")
_IP_RE = re.compile(
    r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"
)
_API_KEY_RE = re.compile(
    r"(?i)\b(?:api[_-]?key|apikey|secret[_-]?key|access[_-]?token|password|token)\s*[:=]\s*"
    r"[\"']?[A-Za-z0-9_\-\.]{8,}[\"']?"
    r"|\bsk-[A-Za-z0-9_\-]{10,}\b|\bghp_[A-Za-z0-9]{16,}\b"
)
_AMOUNT_RE = re.compile(
    r"(?i)(?:\b(?:AED|USD|SAR|QAR|KWD|BHD|OMR|EUR|GBP|JPY|INR|CNY|CHF)\s?\d[\d,]*(?:\.\d{1,2})?\b"
    r"|(?:US)?[$€£¥₹]\s?-?\d[\d,]*(?:\.\d{1,2})?\b"
    r"|\b\d[\d,]*(?:\.\d{1,2})?\s?(?:AED|USD|SAR|EUR|GBP|JPY|INR|CNY|CHF|درهم|دولار|ريال|يورو|جنيه)\b)"
)
_ORG_RE = re.compile(
    r"\b(?:[A-Z][A-Za-z&\.]+(?:\s+[A-Z][A-Za-z&\.]+){0,2})\s+"
    r"(?:Holdings?|Ltd\.?|Limited|LLC|L\.L\.C|Inc\.?|Corp\.?|Corporation|Company|Group|Bank|Partners?|"
    r"Foundation|Systems|Solutions|Technologies|Industries|Enterprises|Investments|Capital|Media|Labs)\b"
)
_ARABIC_ORG_RE = re.compile(r"(?:شركة|مؤسسة|بنك)\s+[\u0621-\u064A]+(?:\s+[\u0621-\u064A]+){0,2}")

_NAME_TRIGGERS = (
    "to", "email", "from", "dear", "call", "contact", "send", "ask", "for",
    "with", "by", "mr", "mrs", "ms", "dr", "client", "colleague", "manager",
    "partner", "supplier", "customer", "vendor", "engineer", "lawyer", "friend",
)
_NAME_TRIGGER_RE = re.compile(
    r"\b(?i:" + "|".join(_NAME_TRIGGERS) + r")\.?\s+"
    r"([A-Z][a-z]{1,}(?:\s+(?:[A-Z][a-z]{1,})){0,2})\b"
)
_PERSON_PAIR_RE = re.compile(r"\b([A-Z][a-z]{1,})\s+([A-Z][a-z]{1,})\b")
_POSSESSIVE_RE = re.compile(r"\b([A-Z][a-z]{2,})'s\b")

_ARABIC_TRIGGER_RE = re.compile(
    r"(?:إلى|الى|مع|السيد|السيدة|الأستاذ|الدكتور)\s+"
    r"((?:[\u0621-\u064A]+)(?:\s+[\u0621-\u064A]+){0,2})"
)
_ARABIC_STOPWORDS = {
    "قبل", "بعد", "في", "على", "من", "إلى", "الى", "عن", "يوم", "هذا", "هذه",
    "اليوم", "غدا", "الخميس", "الأحد", "الاثنين", "الثلاثاء", "الأربعاء",
    "الجمعة", "السبت", "العقد", "إلى", "مع", "حول", "بخصوص",
}

_NAME_STOPWORDS = {
    "the", "a", "an", "this", "that", "email", "call", "contact", "send",
    "draft", "reply", "review", "keep", "pay", "pay to", "use", "our", "your",
    "server", "card", "our", "emirates", "id", "trn", "iban", "api", "key",
    "confidential", "patient", "has", "is", "are", "was", "were", "weekly",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december", "note", "summary", "meeting",
    "project", "contract", "legal", "operations", "hardware", "training",
}

_HEALTH_CONTEXT_RE = re.compile(
    r"(?i)\b(?:patient|diagnosis|diagnosed|condition|suffers?|asthma|diabetes|"
    r"hypertension|cancer|المريض|تشخيص)\b"
)
_HEALTH_CONDITIONS = {
    "asthma", "diabetes", "hypertension", "cancer", "epilepsy", "migraine",
    "depression", "anxiety", "arthritis", "anemia", "anaemia", "thalassemia",
    "ربو", "سكري", "ضغط", "سرطان",
}


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = ord(ch) - 48
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def _iban_ok(value: str) -> bool:
    raw = re.sub(r"[\s\-]", "", value).upper()
    if not raw.startswith("AE") or len(raw) != 23 or not raw[2:].isdigit():
        return False
    rear = raw[4:] + raw[:4]
    num = "".join(str(ord(c) - 55) if c.isalpha() else c for c in rear)
    return int(num) % 97 == 1


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _norm_digits(text: str) -> str:
    """Arabic-Indic digits to ASCII, same length so offsets stay valid."""
    return text.translate(_ARABIC_DIGITS)


@dataclass
class Candidate:
    start: int
    end: int
    type: str
    priority: int
    detector: str
    value: str = ""


@dataclass
class MapEntry:
    placeholder: str
    type: str
    value: str
    canonical: str
    aliases: list[str] = field(default_factory=list)


class ConversationMap:
    def __init__(self) -> None:
        self.version = 0
        self.counters: dict[str, int] = {}
        self.entries: dict[str, MapEntry] = {}       # placeholder -> entry
        self.by_canonical: dict[tuple[str, str], str] = {}
        self.alias_index: dict[str, str] = {}        # alias_lower -> placeholder

    def next_placeholder(self, type_name: str) -> str:
        n = self.counters.get(type_name, 0) + 1
        self.counters[type_name] = n
        return f"<{type_name}_{n}>"

    def add_alias(self, placeholder: str, alias: str) -> None:
        key = alias.lower().strip()
        if len(key) < 3 or key in self.alias_index:
            return
        if key in _NAME_STOPWORDS:
            return
        self.alias_index[key] = placeholder


class MapStore:
    """In-memory per-conversation map store (MVP). Replace with encrypted DB later."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._maps: dict[tuple[str, str], ConversationMap] = {}

    def get(self, workspace_id: str, conversation_id: str) -> ConversationMap:
        key = (workspace_id, conversation_id)
        with self._lock:
            m = self._maps.get(key)
            if m is None:
                m = ConversationMap()
                self._maps[key] = m
            return m

    def ephemeral(self) -> ConversationMap:
        return ConversationMap()

    def save(self, workspace_id: str, conversation_id: str, cmap: ConversationMap) -> None:
        """Persist a conversation map. The base store keeps it in memory."""
        key = (workspace_id, conversation_id)
        with self._lock:
            self._maps[key] = cmap


def _map_to_dict(cmap: ConversationMap) -> dict[str, Any]:
    return {
        "version": cmap.version,
        "counters": dict(cmap.counters),
        "entries": {
            ph: {
                "placeholder": e.placeholder,
                "type": e.type,
                "value": e.value,
                "canonical": e.canonical,
                "aliases": list(e.aliases),
            }
            for ph, e in cmap.entries.items()
        },
        "by_canonical": [
            {"type": t, "canonical": c, "placeholder": ph}
            for (t, c), ph in cmap.by_canonical.items()
        ],
        "alias_index": dict(cmap.alias_index),
    }


def _map_from_dict(data: dict[str, Any]) -> ConversationMap:
    cmap = ConversationMap()
    cmap.version = int(data.get("version") or 0)
    cmap.counters = dict(data.get("counters") or {})
    for ph, raw in (data.get("entries") or {}).items():
        cmap.entries[ph] = MapEntry(
            placeholder=str(raw.get("placeholder") or ph),
            type=str(raw.get("type") or ""),
            value=str(raw.get("value") or ""),
            canonical=str(raw.get("canonical") or ""),
            aliases=list(raw.get("aliases") or []),
        )
    raw_bc = data.get("by_canonical")
    if isinstance(raw_bc, list):
        for item in raw_bc:
            t = item.get("type")
            c = item.get("canonical")
            ph = item.get("placeholder")
            if t is not None and c is not None and ph is not None:
                cmap.by_canonical[(str(t), str(c))] = str(ph)
    elif isinstance(raw_bc, dict):
        for key, ph in raw_bc.items():
            if "\x00" in key:
                t, c = key.split("\x00", 1)
                cmap.by_canonical[(t, c)] = str(ph)
    cmap.alias_index = dict(data.get("alias_index") or {})
    return cmap


def _load_map_key(key: str | None) -> bytes:
    """Load the AES-256 key from a base64 string (32 bytes after decode)."""
    raw = key if key is not None else os.environ.get("ONDS_DETECTION_MAP_KEY")
    if not raw:
        raise RuntimeError("ONDS_DETECTION_MAP_KEY is required for encrypted map storage")
    try:
        padded = raw.strip() + "=" * (-len(raw.strip()) % 4)
        decoded = base64.urlsafe_b64decode(padded.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("ONDS_DETECTION_MAP_KEY must be base64") from exc
    if len(decoded) != 32:
        raise RuntimeError("ONDS_DETECTION_MAP_KEY must decode to 32 bytes")
    return decoded


def _map_aad(workspace_id: str, conversation_id: str) -> bytes:
    return (workspace_id + "\x00" + conversation_id).encode("utf-8")


def encrypt_map_payload(
    plaintext: str, key: bytes, workspace_id: str, conversation_id: str
) -> str:
    """Encrypt a map JSON string with AES-256-GCM. Output is base64(nonce + ct)."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), _map_aad(workspace_id, conversation_id))
    return base64.urlsafe_b64encode(nonce + ct).decode("ascii")


def decrypt_map_payload(
    token: str, key: bytes, workspace_id: str, conversation_id: str
) -> str:
    """Decrypt base64(nonce + ct). Raises on wrong key, bad tag, or tampering."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    raw = base64.urlsafe_b64decode(token.encode("ascii"))
    if len(raw) < 13:
        raise ValueError("encrypted map payload is too short")
    nonce, ct = raw[:12], raw[12:]
    return AESGCM(key).decrypt(nonce, ct, _map_aad(workspace_id, conversation_id)).decode("utf-8")


class PostgresMapStore(MapStore):
    """MapStore backed by Postgres with AES-256-GCM encryption at rest.

    The encryption key comes from ONDS_DETECTION_MAP_KEY (base64, 32 bytes).
    Rows store only ciphertext; the conversation map is never written as plain JSON.
    """

    def __init__(
        self,
        database_url: str,
        key: str | None = None,
        table: str = "onds_detection_maps",
    ) -> None:
        super().__init__()
        self.database_url = database_url
        self.key = _load_map_key(key)
        self.table = table
        self._ensure_schema()

    def _connect(self):
        import psycopg

        return psycopg.connect(self.database_url, autocommit=True, connect_timeout=5)

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""CREATE TABLE IF NOT EXISTS {self.table} (
                        workspace_id TEXT NOT NULL,
                        conversation_id TEXT NOT NULL,
                        version INTEGER NOT NULL DEFAULT 0,
                        data JSONB,
                        ciphertext TEXT,
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        PRIMARY KEY (workspace_id, conversation_id)
                    )"""
                )
                # Upgrade an older plaintext table in place.
                cur.execute(
                    f"ALTER TABLE {self.table} ADD COLUMN IF NOT EXISTS ciphertext TEXT"
                )
                cur.execute(
                    f"ALTER TABLE {self.table} ALTER COLUMN data DROP NOT NULL"
                )

    def _load(self, workspace_id: str, conversation_id: str) -> ConversationMap | None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT ciphertext, data FROM {self.table} WHERE workspace_id = %s AND conversation_id = %s",
                    (workspace_id, conversation_id),
                )
                row = cur.fetchone()
        if row is None:
            return None
        ciphertext, plaintext = row[0], row[1]
        import json

        if ciphertext:
            raw = json.loads(
                decrypt_map_payload(ciphertext, self.key, workspace_id, conversation_id)
            )
        elif plaintext is not None:
            # Legacy plaintext row: read it once, then re-save encrypted.
            raw = plaintext if isinstance(plaintext, dict) else json.loads(plaintext)
            cmap = _map_from_dict(raw or {})
            self.save(workspace_id, conversation_id, cmap)
            return cmap
        else:
            return None
        return _map_from_dict(raw or {})

    def get(self, workspace_id: str, conversation_id: str) -> ConversationMap:
        key = (workspace_id, conversation_id)
        with self._lock:
            cached = self._maps.get(key)
        if cached is not None:
            return cached
        cmap = self._load(workspace_id, conversation_id)
        if cmap is None:
            cmap = ConversationMap()
        with self._lock:
            self._maps[key] = cmap
        return cmap

    def save(self, workspace_id: str, conversation_id: str, cmap: ConversationMap) -> None:
        data = _map_to_dict(cmap)
        import json

        payload = json.dumps(data, ensure_ascii=False)
        ciphertext = encrypt_map_payload(payload, self.key, workspace_id, conversation_id)
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""INSERT INTO {self.table}
                        (workspace_id, conversation_id, version, data, ciphertext, updated_at)
                        VALUES (%s, %s, %s, NULL, %s, now())
                        ON CONFLICT (workspace_id, conversation_id) DO UPDATE SET
                        version = EXCLUDED.version,
                        data = NULL,
                        ciphertext = EXCLUDED.ciphertext,
                        updated_at = now()""",
                    (workspace_id, conversation_id, cmap.version, ciphertext),
                )
        with self._lock:
            self._maps[(workspace_id, conversation_id)] = cmap


@dataclass
class MaskResult:
    masked_text: str
    entities: list[dict[str, Any]]
    placeholder_map_version: int
    counts_by_type: dict[str, int]
    latency_ms: float
    mapping: dict[str, str] | None = None  # lab only


_NER_STATE: dict[str, Any] | None = None
_NER_LOCK = threading.Lock()


def _get_ner() -> tuple[Any, str | None]:
    """Load the local NER model once. Returns (nlp, model_name) or (None, None)."""
    global _NER_STATE
    if _NER_STATE is not None:
        return _NER_STATE.get("nlp"), _NER_STATE.get("model")
    with _NER_LOCK:
        if _NER_STATE is not None:
            return _NER_STATE.get("nlp"), _NER_STATE.get("model")
        model = os.environ.get("ONDS_NER_MODEL", "en_core_web_sm").strip()
        nlp = None
        name: str | None = None
        if model and model.lower() not in ("off", "none", "0", "false"):
            try:
                import spacy  # type: ignore

                nlp = spacy.load(model)
                name = model
            except Exception:
                nlp = None
                name = None
        _NER_STATE = {"nlp": nlp, "model": name}
        return nlp, name


def ner_status() -> dict[str, Any]:
    nlp, name = _get_ner()
    return {"loaded": nlp is not None, "model": name}


def _ner_candidates(text: str) -> list[Candidate]:
    nlp, _ = _get_ner()
    if nlp is None or not text.strip():
        return []
    out: list[Candidate] = []
    try:
        doc = nlp(text)
    except Exception:
        return []
    for ent in doc.ents:
        span = ent.text.strip()
        if not span:
            continue
        # The bundled model is English-only. Skip non-Latin spans (for example
        # Arabic names) so the deterministic rules handle those samples.
        if re.search(r"[\u0600-\u06FF]", span) or not re.search(r"[A-Za-z]", span):
            continue
        # Short all-caps tokens such as TRN, IBAN or ID are type keywords, not names.
        if span.isupper() and len(span) <= 4 and span.isalpha():
            continue
        if ent.label_ == "PERSON":
            # Lower priority than the trigger/possessive heuristics so that
            # phrases like "Email Sarah Malik" keep the tighter name span.
            out.append(Candidate(ent.start_char, ent.end_char, T_PERSON, 10, "ner_person", ent.text))
        elif ent.label_ == "ORG":
            out.append(Candidate(ent.start_char, ent.end_char, T_ORG, 11, "ner_org", ent.text))
    return out


def _heuristic_names(text: str, norm: str) -> list[Candidate]:
    out: list[Candidate] = []
    # Organizations first (they own their spans).
    org_spans: list[tuple[int, int]] = []
    for m in _ORG_RE.finditer(norm):
        value = text[m.start():m.end()]
        out.append(Candidate(m.start(), m.end(), T_ORG, 12, "heuristic_org", value))
        org_spans.append((m.start(), m.end()))
    for m in _ARABIC_ORG_RE.finditer(norm):
        value = text[m.start():m.end()]
        out.append(Candidate(m.start(), m.end(), T_ORG, 12, "heuristic_org", value))
        org_spans.append((m.start(), m.end()))

    def overlaps_org(s: int, e: int) -> bool:
        return any(not (e <= a or s >= b) for a, b in org_spans)

    # Names after a trigger word or the word "client" etc.
    for m in _NAME_TRIGGER_RE.finditer(norm):
        group = m.group(1)
        gs = m.start(1)
        tokens = group.split()
        # Cut trailing stopword-like tokens.
        while tokens and tokens[-1].lower() in _NAME_STOPWORDS:
            tokens.pop()
        if not tokens:
            continue
        value = " ".join(tokens)
        s = gs
        e = gs + len(value)
        if overlaps_org(s, e):
            continue
        if all(t.lower() in _NAME_STOPWORDS for t in tokens):
            continue
        out.append(Candidate(s, e, T_PERSON, 11, "heuristic_person", text[s:e]))

    # Standalone two-word capitalised names (for example "Marta Kowalczyk signed").
    for m in _PERSON_PAIR_RE.finditer(norm):
        a, b = m.group(1), m.group(2)
        if a.lower() in _NAME_STOPWORDS or b.lower() in _NAME_STOPWORDS:
            continue
        if overlaps_org(m.start(), m.end()):
            continue
        out.append(Candidate(m.start(), m.end(), T_PERSON, 11, "heuristic_person", text[m.start():m.end()]))

    # Possessive single names ("Sarah's contract").
    for m in _POSSESSIVE_RE.finditer(norm):
        name = m.group(1)
        if name.lower() in _NAME_STOPWORDS:
            continue
        out.append(Candidate(m.start(1), m.end(1), T_PERSON, 11, "heuristic_person", text[m.start(1):m.end(1)]))

    # Arabic names after common triggers, cut at stopwords.
    for m in _ARABIC_TRIGGER_RE.finditer(norm):
        tokens = m.group(1).split()
        kept: list[str] = []
        for t in tokens:
            if t in _ARABIC_STOPWORDS:
                break
            kept.append(t)
        if not kept:
            continue
        value = " ".join(kept)
        s = m.start(1)
        e = s + len(value)
        out.append(Candidate(s, e, T_PERSON, 11, "heuristic_person_ar", text[s:e]))
    return out


def _detect(text: str, options: dict[str, Any] | None) -> list[Candidate]:
    options = options or {}
    enabled: set[str] = set(DEFAULT_TYPES)
    for t in options.get("types_disabled", []):
        enabled.discard(t)
    if options.get("types_enabled"):
        enabled &= set(options["types_enabled"])
    strictness = int(options.get("strictness", 50))

    norm = _norm_digits(text)
    cands: list[Candidate] = []

    # Literal placeholder-shaped text in user input is protected first.
    for m in PLACEHOLDER_SHAPE_RE.finditer(text):
        cands.append(Candidate(m.start(), m.end(), T_LITERAL, 40, "literal", text[m.start():m.end()]))

    # Custom entities (highest priority after literal).
    for ent in options.get("custom_entities", []) or []:
        if not ent.get("enabled", True):
            continue
        name = str(ent.get("name", "custom")).strip()
        slug = re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")
        if not slug:
            continue
        type_name = "CUSTOM_" + slug
        kind = ent.get("kind", "keyword")
        if kind == "keyword":
            for kw in ent.get("values", []) or []:
                if not kw:
                    continue
                pat = re.compile(r"(?<!\w)" + re.escape(kw) + r"(?!\w)", re.IGNORECASE)
                for m in pat.finditer(text if not re.search(r"[\u0600-\u06FF]", kw) else norm):
                    cands.append(Candidate(m.start(), m.end(), type_name, 30, "custom_keyword", text[m.start():m.end()]))
        elif kind == "regex":
            pattern = ent.get("pattern", "")
            if not pattern or len(pattern) > 500:
                continue
            try:
                pat = re.compile(pattern)
            except re.error:
                continue
            for m in pat.finditer(norm):
                if m.end() > m.start():
                    cands.append(Candidate(m.start(), m.end(), type_name, 30, "custom_regex", text[m.start():m.end()]))

    if T_CONFIDENTIAL in enabled:
        for m in _CONFIDENTIAL_RE.finditer(text):
            cands.append(Candidate(m.start(), m.end(), T_CONFIDENTIAL, 22, "rule", text[m.start():m.end()]))

    if T_EMAIL in enabled:
        for m in _EMAIL_RE.finditer(text):
            cands.append(Candidate(m.start(), m.end(), T_EMAIL, 21, "rule", text[m.start():m.end()]))

    if T_API_KEY in enabled:
        for m in _API_KEY_RE.finditer(text):
            cands.append(Candidate(m.start(), m.end(), T_API_KEY, 21, "rule", text[m.start():m.end()]))

    if T_IBAN in enabled:
        for m in _IBAN_RE.finditer(norm):
            value = text[m.start():m.end()]
            if _iban_ok(value):
                cands.append(Candidate(m.start(), m.end(), T_IBAN, 20, "rule", value))

    if T_EMIRATES_ID in enabled:
        for m in _EMIRATES_ID_RE.finditer(norm):
            value = text[m.start():m.end()]
            window = norm[max(0, m.start() - 30):m.end() + 30].lower()
            has_context = any(w in window for w in ("emirates id", "emirates", "id", "الهوية", "هوية"))
            has_sep = bool(re.search(r"[\s\-]", value))
            if has_sep or has_context:
                cands.append(Candidate(m.start(), m.end(), T_EMIRATES_ID, 20, "rule", value))

    if T_TRN in enabled:
        for m in _TRN_RE.finditer(norm):
            window = norm[max(0, m.start() - 30):m.end() + 30].lower()
            if any(w in window for w in ("trn", "tax", "ضريبة", "الضريبي")):
                cands.append(Candidate(m.start(), m.end(), T_TRN, 20, "rule", text[m.start():m.end()]))

    if T_PHONE in enabled:
        for m in _PHONE_RE.finditer(norm):
            digits = _digits(m.group(0))
            local = digits[3:] if digits.startswith("971") else digits[1:]
            if 7 <= len(local) <= 9:
                cands.append(Candidate(m.start(), m.end(), T_PHONE, 18, "rule", text[m.start():m.end()]))

    if T_CARD in enabled:
        for m in _CARD_RE.finditer(norm):
            raw = m.group(0)
            digits = _digits(raw)
            if 13 <= len(digits) <= 19 and _luhn_ok(digits):
                cands.append(Candidate(m.start(), m.end(), T_CARD, 17, "rule", text[m.start():m.end()]))

    if T_IP in enabled:
        for m in _IP_RE.finditer(norm):
            cands.append(Candidate(m.start(), m.end(), T_IP, 16, "rule", text[m.start():m.end()]))

    if T_HEALTH in enabled:
        if _HEALTH_CONTEXT_RE.search(norm) and strictness <= 90:
            for m in re.finditer(r"[\u0621-\u064A]+|[A-Za-z]+", norm):
                if m.group(0).lower() in _HEALTH_CONDITIONS:
                    cands.append(Candidate(m.start(), m.end(), T_HEALTH, 15, "rule_context", text[m.start():m.end()]))

    if T_AMOUNT in enabled:
        for m in _AMOUNT_RE.finditer(text):
            cands.append(Candidate(m.start(), m.end(), T_AMOUNT, 14, "rule", text[m.start():m.end()]))

    if T_PERSON in enabled or T_ORG in enabled:
        for c in _ner_candidates(text):
            if c.type == T_PERSON and T_PERSON not in enabled:
                continue
            if c.type == T_ORG and T_ORG not in enabled:
                continue
            cands.append(c)
        for c in _heuristic_names(text, norm):
            if c.type == T_PERSON and T_PERSON not in enabled:
                continue
            if c.type == T_ORG and T_ORG not in enabled:
                continue
            cands.append(c)

    return cands


def _select(cands: list[Candidate]) -> list[Candidate]:
    ordered = sorted(cands, key=lambda c: (-c.priority, -(c.end - c.start), c.start))
    chosen: list[Candidate] = []
    for c in ordered:
        if c.end <= c.start:
            continue
        if any(not (c.end <= o.start or c.start >= o.end) for o in chosen):
            continue
        chosen.append(c)
    return sorted(chosen, key=lambda c: c.start)


def mask_text(
    store: MapStore | None,
    workspace_id: str,
    conversation_id: str,
    text: str,
    options: dict[str, Any] | None = None,
    *,
    ephemeral: bool = False,
) -> MaskResult:
    """Mask text and update the conversation map.

    Raises on any internal error; callers must fail closed.
    """
    started = time.perf_counter()
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if len(text) > 200_000:
        raise ValueError("text too long")
    if ephemeral or store is None:
        cmap = store.ephemeral() if store is not None else ConversationMap()
    else:
        cmap = store.get(workspace_id, conversation_id)
    cands = _detect(text, options)
    chosen = _select(cands)

    cmap.version += 1
    entities: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    pieces: list[str] = []
    last = 0
    for c in chosen:
        pieces.append(text[last:c.start])
        value = text[c.start:c.end]
        placeholder = _placeholder_for(cmap, c.type, value)
        pieces.append(placeholder)
        entities.append({
            "placeholder": placeholder,
            "type": c.type,
            "start": c.start,
            "end": c.end,
            "detector": c.detector,
        })
        counts[c.type] = counts.get(c.type, 0) + 1
        last = c.end
    pieces.append(text[last:])
    masked = "".join(pieces)
    elapsed = (time.perf_counter() - started) * 1000.0
    result = MaskResult(
        masked_text=masked,
        entities=entities,
        placeholder_map_version=cmap.version,
        counts_by_type=counts,
        latency_ms=round(elapsed, 2),
    )
    if not ephemeral and store is not None and hasattr(store, "save"):
        store.save(workspace_id, conversation_id, cmap)
    if ephemeral or store is None:
        result.mapping = {e["placeholder"]: entry_value(cmap, e["placeholder"]) for e in entities}
    return result


def entry_value(cmap: ConversationMap, placeholder: str) -> str:
    e = cmap.entries.get(placeholder)
    return e.value if e else ""


def _placeholder_for(cmap: ConversationMap, type_name: str, value: str) -> str:
    if type_name == T_LITERAL:
        # Literal user text is keyed by its exact characters (case-sensitive).
        canonical_value = value
    else:
        canonical_value = re.sub(r"\s+", " ", value.strip()).lower()
    # Reuse existing alias for names / orgs (short names, possessives).
    if type_name in (T_PERSON, T_ORG):
        alias_key = canonical_value.rstrip("'s")
        existing = cmap.alias_index.get(alias_key)
        if existing:
            return existing
    key = (type_name, canonical_value)
    if key in cmap.by_canonical:
        return cmap.by_canonical[key]
    placeholder = cmap.next_placeholder(type_name)
    entry = MapEntry(placeholder=placeholder, type=type_name, value=value, canonical=canonical_value)
    cmap.entries[placeholder] = entry
    cmap.by_canonical[key] = placeholder
    if type_name in (T_PERSON, T_ORG):
        cmap.add_alias(placeholder, canonical_value)
        for tok in canonical_value.split():
            cmap.add_alias(placeholder, tok)
    return placeholder


def restore_text(
    store: MapStore | None,
    workspace_id: str,
    conversation_id: str,
    text: str,
    version: int | None = None,
    *,
    ephemeral_map: ConversationMap | None = None,
) -> dict[str, Any]:
    """Restore placeholders in a model reply. Unknown placeholders stay as-is."""
    cmap = ephemeral_map if ephemeral_map is not None else (
        store.ephemeral() if store is None else store.get(workspace_id, conversation_id)
    )
    if version is not None and version != cmap.version and ephemeral_map is None:
        raise ValueError("placeholder_map_version_mismatch")
    restored_items: list[dict[str, str]] = []
    warnings: list[str] = []

    def repl(m: re.Match) -> str:
        ph = m.group(0)
        # case-insensitive lookup on the placeholder text
        entry = cmap.entries.get(ph)
        if entry is None:
            for k, v in cmap.entries.items():
                if k.lower() == ph.lower():
                    entry = v
                    break
        if entry is None:
            warnings.append("unknown_placeholder")
            return ph
        restored_items.append({"placeholder": ph, "surface": entry.value})
        return entry.value

    restored = PLACEHOLDER_RE.sub(repl, text)
    # Warn when a known placeholder type appears with broken brackets, for
    # example "PERSON_1" or "< PERSON_1 >". Do not restore those.
    known_types = sorted({e.type for e in cmap.entries.values()}, key=len, reverse=True)
    if known_types:
        broken = re.compile(
            r"(?<!<)\b(?:" + "|".join(re.escape(t) for t in known_types) + r")_[1-9][0-9]*\b(?!>)"
        )
        if broken.search(restored):
            warnings.append("malformed_placeholder")
    return {"restored_text": restored, "restored": restored_items, "warnings": warnings}
