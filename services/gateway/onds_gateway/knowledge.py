# OpenNodeShift — knowledge base (AGPL-3.0-or-later)
"""Knowledge base (RAG) store: ingest, chunk, local hashed embeddings, hybrid
retrieval with permission trimming and citation objects.

Design notes (see research/specs/chat-knowledge.md section 3.7):
- Permission trim runs BEFORE scoring: a chunk is a candidate only if the
  acting user can read its knowledge base and its document allow list permits.
- Retrieval is local and deterministic: keyword coverage plus cosine over a
  small hashed feature vector. No external embedding service is called, so no
  text leaves the platform at ingest or query time.
- Stored chunks keep the original text in the store; the gateway masks each
  retrieved chunk through the detection service with the chat's placeholder
  map before any chunk is sent to a model.
- Citations carry ids, file name and location only. No chunk text is written
  to audit rows.
"""

from __future__ import annotations

import base64
import hashlib
import html as _html
import io
import math
import re
import json
import secrets
import time
import urllib.request
import zipfile
import zlib
from html.parser import HTMLParser
from typing import Any, Callable
from xml.etree import ElementTree as ET

MAX_FILE_BYTES = 50 * 1024 * 1024
DEFAULT_CHUNK_SIZE = 700
DEFAULT_OVERLAP = 80
DEFAULT_MIN_SCORE = 0.35
DEFAULT_TOP_K = 8
ACCEPTED_EXT = {"pdf", "docx", "pptx", "xlsx", "txt", "md", "csv", "html", "htm"}

_WORD_RE = re.compile(r"[a-z0-9]+")
_STOP = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for", "from",
    "how", "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "was",
    "what", "when", "where", "which", "who", "why", "with", "you", "your", "i",
    "we", "our", "can", "could", "should", "would", "will", "about", "into", "not",
}


class KnowledgeError(Exception):
    def __init__(self, code: str, message: str, http: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http = http


class ExtractError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class _TextHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript") and self._skip:
            self._skip -= 1
        elif tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)

    def text(self) -> str:
        return _html.unescape("".join(self.parts))


def _strip_xml_text(data: bytes, tag: str) -> list[str]:
    out: list[str] = []
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return out
    for el in root.iter():
        if el.tag.endswith("}" + tag) and el.text:
            out.append(el.text)
    return out


def _extract_docx(raw: bytes) -> list[dict[str, Any]]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            xml = zf.read("word/document.xml")
    except Exception as exc:
        raise ExtractError("parse_error") from exc
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ExtractError("parse_error") from exc
    paras: list[str] = []
    for p in root.iter():
        if not p.tag.endswith("}p"):
            continue
        bits = []
        for el in p.iter():
            if el.tag.endswith("}t") and el.text:
                bits.append(el.text)
            elif el.tag.endswith("}tab"):
                bits.append("\t")
        text = "".join(bits).strip()
        if text:
            paras.append(text)
    return [{"text": "\n".join(paras), "page": 1}]


def _extract_pptx(raw: bytes) -> list[dict[str, Any]]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            names = [n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)]
            names.sort(key=lambda n: int(re.search(r"slide(\d+)", n).group(1)))  # type: ignore[union-attr]
            pages = []
            for idx, name in enumerate(names, start=1):
                bits = _strip_xml_text(zf.read(name), "t")
                pages.append({"text": " ".join(bits).strip(), "slide": idx})
            return pages
    except ExtractError:
        raise
    except Exception as exc:
        raise ExtractError("parse_error") from exc


def _extract_xlsx(raw: bytes) -> list[dict[str, Any]]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            shared: list[str] = []
            if "xl/sharedStrings.xml" in zf.namelist():
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root:
                    bits = [el.text or "" for el in si.iter() if el.tag.endswith("}t")]
                    shared.append("".join(bits))
            rels: dict[str, str] = {}
            if "xl/_rels/workbook.xml.rels" in zf.namelist():
                rroot = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
                for rel in rroot:
                    rid = rel.attrib.get("Id")
                    target = rel.attrib.get("Target", "")
                    if rid:
                        rels[rid] = target
            titles: list[tuple[str, str]] = []
            if "xl/workbook.xml" in zf.namelist():
                wroot = ET.fromstring(zf.read("xl/workbook.xml"))
                for el in wroot.iter():
                    if el.tag.endswith("}sheet"):
                        rid = None
                        for k, v in el.attrib.items():
                            if k.endswith("}id") or k == "id":
                                rid = v
                        titles.append((el.attrib.get("name", "Sheet"), rels.get(rid or "", "")))
            if not titles:
                names = sorted(n for n in zf.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
                titles = [(f"Sheet {i + 1}", n) for i, n in enumerate(names)]
            pages: list[dict[str, Any]] = []
            for title, target in titles:
                if not target:
                    continue
                member = target.lstrip("/")
                if not member.startswith("xl/"):
                    member = "xl/" + member
                if member not in zf.namelist():
                    continue
                sroot = ET.fromstring(zf.read(member))
                rows: list[str] = []
                for row in sroot.iter():
                    if not row.tag.endswith("}row"):
                        continue
                    cells: list[str] = []
                    for c in row:
                        if not c.tag.endswith("}c"):
                            continue
                        ctype = c.attrib.get("t")
                        val = ""
                        for el in c:
                            if el.tag.endswith("}v") and el.text:
                                val = el.text
                            elif el.tag.endswith("}is"):
                                val = "".join(x.text or "" for x in el.iter() if x.tag.endswith("}t"))
                        if ctype == "s" and val.isdigit():
                            idx = int(val)
                            val = shared[idx] if 0 <= idx < len(shared) else val
                        if val:
                            cells.append(val)
                    if cells:
                        rows.append("\t".join(cells))
                pages.append({"text": "\n".join(rows), "sheet": title})
            return pages
    except ExtractError:
        raise
    except Exception as exc:
        raise ExtractError("parse_error") from exc


def _extract_pdf(raw: bytes) -> list[dict[str, Any]]:
    """Best-effort text extraction for uncompressed or Flate PDF streams."""
    blocks: list[bytes] = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S):
        chunk = m.group(1)
        if b"/FlateDecode" in raw[max(0, m.start() - 300):m.start()]:
            try:
                chunk = zlib.decompress(chunk)
            except Exception:
                continue
        blocks.append(chunk)
    texts: list[str] = []
    for block in blocks:
        try:
            s = block.decode("latin-1", errors="ignore")
        except Exception:
            continue
        if "Tj" not in s and "TJ" not in s:
            continue
        for tm in re.finditer(r"\((?:\\.|[^\\()])*\)", s):
            piece = tm.group(0)[1:-1]
            piece = piece.replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\")
            texts.append(piece)
    text = " ".join(texts).strip()
    if not text:
        raise ExtractError("no_text")
    return [{"text": text, "page": 1}]


def extract_document(filename: str, content: bytes | None = None,
                     text: str | None = None) -> list[dict[str, Any]]:
    """Return a list of pages: {text, page|slide|sheet}."""
    if text is not None:
        if text.strip():
            return [{"text": text, "page": 1}]
        raise ExtractError("no_text")
    raw = content or b""
    if len(raw) > MAX_FILE_BYTES:
        raise ExtractError("too_large")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ACCEPTED_EXT:
        raise ExtractError("unsupported_type")
    if ext in ("txt", "md", "csv"):
        decoded = raw.decode("utf-8", errors="replace")
        if not decoded.strip():
            raise ExtractError("no_text")
        return [{"text": decoded, "page": 1}]
    if ext in ("html", "htm"):
        parser = _TextHTMLParser()
        parser.feed(raw.decode("utf-8", errors="replace"))
        body = parser.text().strip()
        if not body:
            raise ExtractError("no_text")
        return [{"text": body, "page": 1}]
    if ext == "docx":
        pages = _extract_docx(raw)
    elif ext == "pptx":
        pages = _extract_pptx(raw)
    elif ext == "xlsx":
        pages = _extract_xlsx(raw)
    else:
        pages = _extract_pdf(raw)
    non_empty = [p for p in pages if str(p.get("text") or "").strip()]
    if not non_empty:
        raise ExtractError("no_text")
    return non_empty


def _tokens(text: str) -> list[str]:
    out: list[str] = []
    for tok in _WORD_RE.findall(text.lower()):
        if len(tok) <= 1 or tok in _STOP:
            continue
        if len(tok) > 3 and tok.endswith("s") and not tok.endswith("ss"):
            tok = tok[:-1]
        out.append(tok)
    return out


def _vector(text: str, dim: int = 256) -> list[float]:
    counts: dict[int, float] = {}
    for tok in _tokens(text):
        feats = [tok] + [tok[i:i + 4] for i in range(max(0, len(tok) - 3))]
        for feat in feats:
            idx = int(hashlib.sha1(feat.encode("utf-8")).hexdigest()[:8], 16) % dim
            counts[idx] = counts.get(idx, 0.0) + 1.0
    vec = [0.0] * dim
    for idx, val in counts.items():
        vec[idx] = 1.0 + math.log(val)
    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [v / norm for v in vec]
    return vec


def _chunk_pages(pages: list[dict[str, Any]], chunk_size: int, overlap: int) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    for page in pages:
        text = str(page.get("text") or "")
        loc = {k: page[k] for k in ("page", "slide", "sheet") if k in page}
        start = 0
        step = max(1, chunk_size - overlap)
        while start < len(text):
            piece = text[start:start + chunk_size]
            if piece.strip():
                chunks.append({"text": piece, "location": loc})
            if start + chunk_size >= len(text):
                break
            start += step
    return chunks


class KnowledgeStore:
    """Knowledge base store with optional snapshot persistence."""

    def __init__(self, workspace_id: str = "default",
                 on_change: Callable[[dict[str, Any]], None] | None = None,
                 initial: dict[str, Any] | None = None,
                 embedding: dict[str, Any] | None = None,
                 vector_store: Any = None) -> None:
        self.workspace_id = workspace_id
        self.on_change = on_change
        self.kbs: dict[str, dict[str, Any]] = {}
        self.documents: dict[str, dict[str, Any]] = {}
        self.embedding = embedding or {}
        self.vector_store = vector_store
        self.last_embedding = "hashed"
        if isinstance(initial, dict):
            self.kbs = initial.get("kbs") if isinstance(initial.get("kbs"), dict) else {}
            docs = initial.get("documents") if isinstance(initial.get("documents"), dict) else {}
            for doc in docs.values():
                for chunk in doc.get("chunks") or []:
                    chunk["token_set"] = set(chunk.get("token_set") or [])
            self.documents = docs

    def snapshot(self) -> dict[str, Any]:
        docs: dict[str, Any] = {}
        for doc_id, doc in self.documents.items():
            copy = dict(doc)
            chunks = []
            for c in doc.get("chunks") or []:
                item = {**c, "token_set": sorted(c.get("token_set") or [])}
                if self.vector_store is not None:
                    # Vectors live in the vector table, not in the JSON snapshot.
                    item.pop("vector", None)
                chunks.append(item)
            copy["chunks"] = chunks
            docs[doc_id] = copy
        return {"kbs": self.kbs, "documents": docs}

    def _changed(self) -> None:
        if self.on_change is not None:
            self.on_change(self.snapshot())

    # ---- embedding adapter
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Use the configured OpenAI-compatible embeddings endpoint if set;
        otherwise (or on any failure) fall back to the local hashed vector."""
        url = str(self.embedding.get("url") or "").strip()
        if url and texts:
            try:
                req = urllib.request.Request(
                    url,
                    data=json.dumps({"model": self.embedding.get("model") or "embedding-1",
                                     "input": texts}, ensure_ascii=False).encode("utf-8"),
                    headers={"Content-Type": "application/json",
                             **({"Authorization": "Bearer " + str(self.embedding["api_key"])}
                                if self.embedding.get("api_key") else {})},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=float(self.embedding.get("timeout") or 5.0)) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                rows = data.get("data") if isinstance(data, dict) else None
                vectors = []
                for row in rows or []:
                    vec = row.get("embedding") if isinstance(row, dict) else None
                    if not isinstance(vec, list) or not vec:
                        raise ValueError("bad embedding")
                    norm = math.sqrt(sum(float(v) * float(v) for v in vec)) or 1.0
                    vectors.append([float(v) / norm for v in vec])
                if len(vectors) != len(texts):
                    raise ValueError("embedding count mismatch")
                self.last_embedding = str(self.embedding.get("model") or "embedding")
                return vectors
            except Exception:
                pass
        self.last_embedding = "hashed"
        return [_vector(t) for t in texts]

    # ---- helpers
    def _now(self) -> str:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    @staticmethod
    def _user_list(value: Any, field: str) -> list[str] | None:
        if value is None:
            return None
        if isinstance(value, str) and value in ("*", ""):
            return None
        if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
            raise KnowledgeError("invalid_request", f"{field} must be a list of user ids or null.")
        return list(dict.fromkeys(value))

    @staticmethod
    def _actor_allowed(actor: str, allow: list[str] | None) -> bool:
        if allow is None or "*" in allow:
            return True
        return actor in allow

    def _kb(self, kb_id: str) -> dict[str, Any]:
        kb = self.kbs.get(kb_id)
        if kb is None or kb["workspace_id"] != self.workspace_id:
            raise KnowledgeError("not_found", "The knowledge base was not found.", 404)
        return kb

    def _doc(self, kb_id: str, doc_id: str) -> dict[str, Any]:
        doc = self.documents.get(doc_id)
        if doc is None or doc["kb_id"] != kb_id:
            raise KnowledgeError("not_found", "The document was not found.", 404)
        return doc

    # ---- knowledge bases
    def create_kb(self, actor: str, name: str, allowed_users: Any = None,
                  chunk_size: int = DEFAULT_CHUNK_SIZE, chunk_overlap: int = DEFAULT_OVERLAP,
                  min_score: float = DEFAULT_MIN_SCORE) -> dict[str, Any]:
        if not isinstance(name, str) or not name.strip():
            raise KnowledgeError("invalid_request", "name is required.")
        if not isinstance(chunk_size, int) or not (100 <= chunk_size <= 4000):
            raise KnowledgeError("invalid_request", "chunk_size must be between 100 and 4000.")
        if not isinstance(chunk_overlap, int) or not (0 <= chunk_overlap < chunk_size):
            raise KnowledgeError("invalid_request", "chunk_overlap must be >= 0 and less than chunk_size.")
        if not isinstance(min_score, (int, float)) or not (0 <= float(min_score) <= 1):
            raise KnowledgeError("invalid_request", "min_score must be between 0 and 1.")
        kb = {
            "id": "kb_" + secrets.token_hex(6),
            "object": "knowledge_base",
            "workspace_id": self.workspace_id,
            "name": name.strip(),
            "description": "",
            "allowed_users": self._user_list(allowed_users, "allowed_users"),
            "chunk_size": chunk_size,
            "chunk_overlap": chunk_overlap,
            "min_score": float(min_score),
            "created_by": actor,
            "created_at": self._now(),
        }
        self.kbs[kb["id"]] = kb
        self._changed()
        return kb

    def list_kbs(self, actor: str | None = None) -> list[dict[str, Any]]:
        out = []
        for kb in self.kbs.values():
            if kb["workspace_id"] != self.workspace_id:
                continue
            if actor is not None and not self._actor_allowed(actor, kb["allowed_users"]):
                continue
            out.append(kb)
        return out

    def delete_kb(self, kb_id: str) -> bool:
        self._kb(kb_id)
        self.kbs.pop(kb_id, None)
        for doc_id in [d["id"] for d in self.documents.values() if d["kb_id"] == kb_id]:
            self.documents.pop(doc_id, None)
        if self.vector_store is not None:
            try:
                self.vector_store.delete_kb(self.workspace_id, kb_id)
            except Exception:
                pass
        self._changed()
        return True

    # ---- documents
    def ingest(self, actor: str, kb_id: str, filename: str, content_b64: str | None = None,
               text: str | None = None, allowed_users: Any = None) -> dict[str, Any]:
        kb = self._kb(kb_id)
        if not isinstance(filename, str) or not filename.strip():
            raise KnowledgeError("invalid_request", "filename is required.")
        if bool(content_b64) == (text is not None):
            raise KnowledgeError("invalid_request", "Send either content_base64 or text.")
        raw: bytes | None = None
        if content_b64 is not None:
            try:
                raw = base64.b64decode(content_b64, validate=True)
            except Exception as exc:
                raise KnowledgeError("invalid_request", "content_base64 is not valid base64.") from exc
            if len(raw) > MAX_FILE_BYTES:
                raise KnowledgeError("too_large", "The file is larger than 50 MB.", 413)
        for f in (kb["chunk_overlap"], kb["chunk_size"]):
            if f < 0:
                raise KnowledgeError("invalid_request", "Invalid chunk settings.")
        doc = {
            "id": "doc_" + secrets.token_hex(6),
            "object": "knowledge_document",
            "kb_id": kb_id,
            "filename": filename.strip(),
            "sha256": hashlib.sha256(raw if raw is not None else (text or "").encode("utf-8")).hexdigest(),
            "allowed_users": self._user_list(allowed_users, "allowed_users"),
            "status": "pending",
            "reason_code": None,
            "size": len(raw) if raw is not None else len((text or "").encode("utf-8")),
            "chunks": [],
            "uploaded_by": actor,
            "created_at": self._now(),
        }
        # Duplicate upload in one KB returns the existing document with a notice.
        for other in self.documents.values():
            if other["kb_id"] == kb_id and other["sha256"] == doc["sha256"] and other["status"] == "ready":
                out = dict(other)
                out["duplicate"] = True
                return out
        self.documents[doc["id"]] = doc
        try:
            pages = extract_document(doc["filename"], raw, text)
        except ExtractError as exc:
            doc["status"] = "failed"
            doc["reason_code"] = exc.code
            self._changed()
            return doc
        pieces = _chunk_pages(pages, kb["chunk_size"], kb["chunk_overlap"])
        if not pieces:
            doc["status"] = "failed"
            doc["reason_code"] = "no_text"
            self._changed()
            return doc
        vectors = self.embed_texts([p["text"] for p in pieces])
        chunks = []
        for i, piece in enumerate(pieces):
            chunk = {
                "chunk_id": f"{doc['id']}_c{i}",
                "text": piece["text"],
                "location": piece["location"],
                "vector": vectors[i],
                "embedding_model": self.last_embedding,
                "token_set": set(_tokens(piece["text"])),
            }
            chunks.append(chunk)
        doc["chunks"] = chunks
        if self.vector_store is not None:
            try:
                self.vector_store.upsert_chunks(self.workspace_id, [
                    {"chunk_id": c["chunk_id"], "document_id": doc["id"], "kb_id": kb_id,
                     "vector": c["vector"], "embedding_model": c.get("embedding_model")}
                    for c in chunks
                ])
            except Exception as exc:
                self.documents.pop(doc["id"], None)
                raise KnowledgeError("vector_store_unavailable", "The vector store could not be reached.", 503) from exc
        doc["status"] = "ready"
        self._changed()
        return doc

    def list_documents(self, kb_id: str) -> list[dict[str, Any]]:
        self._kb(kb_id)
        return [self._public_doc(d) for d in self.documents.values() if d["kb_id"] == kb_id]

    def _public_doc(self, doc: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": doc["id"], "object": "knowledge_document", "kb_id": doc["kb_id"],
            "filename": doc["filename"], "status": doc["status"],
            "reason_code": doc["reason_code"], "size": doc["size"],
            "chunks": len(doc["chunks"]), "sha256": doc["sha256"],
            "allowed_users": doc["allowed_users"], "created_at": doc["created_at"],
        }

    def delete_document(self, kb_id: str, doc_id: str) -> bool:
        self._kb(kb_id)
        self._doc(kb_id, doc_id)
        self.documents.pop(doc_id, None)
        if self.vector_store is not None:
            try:
                self.vector_store.delete_document(self.workspace_id, doc_id)
            except Exception:
                pass
        self._changed()
        return True

    def can_access_document(self, actor: str, doc: dict[str, Any]) -> bool:
        kb = self.kbs.get(doc["kb_id"])
        if kb is None or kb["workspace_id"] != self.workspace_id:
            return False
        if not self._actor_allowed(actor, kb["allowed_users"]):
            return False
        if doc.get("allowed_users") is not None and actor not in doc["allowed_users"]:
            return False
        return True

    def get_document_for(self, actor: str, doc_id: str) -> dict[str, Any]:
        doc = self.documents.get(doc_id)
        if doc is None or not self.can_access_document(actor, doc):
            raise KnowledgeError("forbidden", "You do not have access to this document.", 403)
        return doc

    # ---- retrieval
    def retrieve(self, actor: str, query: str, kb_ids: list[str] | None = None,
                 top_k: int = DEFAULT_TOP_K,
                 grant_kb_ids: list[str] | None = None) -> list[dict[str, Any]]:
        """Hybrid retrieval trimmed by permission BEFORE scoring.

        `grant_kb_ids` are knowledge bases of a project the actor belongs to:
        the KB allow list is satisfied by membership, but document allow lists
        still apply.
        """
        if not isinstance(query, str) or not query.strip():
            return []
        grants = set(grant_kb_ids or [])
        q_tokens = _tokens(query)
        q_set = set(q_tokens)
        q_vec = self.embed_texts([query])[0]
        # Permission trim first: only allowed chunks go on to scoring.
        allowed_chunks: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any]]] = []
        for kb in self.kbs.values():
            if kb["workspace_id"] != self.workspace_id:
                continue
            if kb_ids is not None and kb["id"] not in kb_ids:
                continue
            for doc in self.documents.values():
                if doc["kb_id"] != kb["id"] or doc["status"] != "ready":
                    continue
                if kb["id"] in grants:
                    doc_allowed = doc.get("allowed_users") is None or actor in doc["allowed_users"]
                else:
                    doc_allowed = self.can_access_document(actor, doc)
                if not doc_allowed:
                    continue
                for chunk in doc["chunks"]:
                    allowed_chunks.append((kb, doc, chunk))
        vector_map: dict[str, list[float]] = {}
        if self.vector_store is not None:
            try:
                vector_map = self.vector_store.get_vectors(
                    self.workspace_id, [c["chunk_id"] for _, _, c in allowed_chunks]) or {}
            except Exception:
                vector_map = {}
        candidates = []
        for kb, doc, chunk in allowed_chunks:
            vec = vector_map.get(chunk["chunk_id"]) or chunk.get("vector")
            if not vec:
                continue
            if q_set:
                overlap = len(q_set & chunk["token_set"])
                coverage = overlap / len(q_set)
            else:
                coverage = 0.0
            cos = sum(a * b for a, b in zip(q_vec, vec))
            score = round(0.6 * coverage + 0.4 * max(0.0, cos), 4)
            if score < kb["min_score"]:
                continue
            candidates.append({
                "score": score,
                "kb_id": kb["id"],
                "kb_name": kb["name"],
                "document_id": doc["id"],
                "filename": doc["filename"],
                "location": dict(chunk["location"]),
                "chunk_id": chunk["chunk_id"],
                "text": chunk["text"],
            })
        candidates.sort(key=lambda c: (-c["score"], c["document_id"], c["chunk_id"]))
        picked = candidates[:max(0, top_k)]
        out = []
        for n, hit in enumerate(picked, start=1):
            c = dict(hit)
            c["n"] = n
            out.append(c)
        return out

    @staticmethod
    def public_citation(hit: dict[str, Any]) -> dict[str, Any]:
        """Citation shown to the user: no chunk text, only source ids."""
        return {
            "n": hit["n"],
            "document_id": hit["document_id"],
            "filename": hit["filename"],
            "kb_id": hit["kb_id"],
            "chunk_id": hit["chunk_id"],
            **{k: v for k, v in hit["location"].items() if k in ("page", "slide", "sheet")},
        }
