#!/usr/bin/env python3
# OpenNodeShift — SBOM generator (AGPL-3.0-or-later)
"""Generate a CycloneDX 1.5 JSON SBOM from the compose images and Dockerfile pins.

Uses only the Python standard library. Reads:
- deploy/compose/docker-compose.yml (image: lines)
- deploy/compose/Dockerfile.* (FROM lines and pip install pins)

Writes deploy/sbom/onds-sbom.json by default.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPOSE = os.path.join(ROOT, "deploy", "compose", "docker-compose.yml")
OUT = os.path.join(ROOT, "deploy", "sbom", "onds-sbom.json")

_PIP_RE = re.compile(r'"([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?==([A-Za-z0-9_.\-]+)"')
_IMAGE_RE = re.compile(r"^\s*image:\s*\"?([^\"\s#]+)\"?", re.M)
_FROM_RE = re.compile(r"^\s*FROM\s+(\S+)", re.M)


def _component(name: str, version: str, kind: str) -> dict:
    ref = f"{name}@{version}" if version else name
    return {
        "type": "library" if kind == "pypi" else "container",
        "name": name,
        "version": version or "unknown",
        "bom-ref": f"{kind}:{ref}-{hashlib.sha256(ref.encode()).hexdigest()[:8]}",
        "purl": (f"pkg:pypi/{name.lower()}@{version}" if kind == "pypi" and version else ref),
    }


def collect() -> list[dict]:
    found: dict[str, dict] = {}
    if os.path.isfile(COMPOSE):
        text = open(COMPOSE, encoding="utf-8").read()
        for image in _IMAGE_RE.findall(text):
            if image.startswith("${"):
                continue
            base = image.split("@")[0]
            name, _, version = base.rpartition(":")
            if not name:
                name, version = base, ""
            comp = _component(name, version, "container")
            found[comp["bom-ref"]] = comp
    deploy_dir = os.path.join(ROOT, "deploy", "compose")
    if os.path.isdir(deploy_dir):
        for entry in sorted(os.listdir(deploy_dir)):
            if not entry.startswith("Dockerfile"):
                continue
            df = os.path.join(deploy_dir, entry)
            text = open(df, encoding="utf-8").read()
            for base in _FROM_RE.findall(text):
                if base.startswith("$"):
                    continue
                ref = base.split("@")[0]
                last = ref.rsplit("/", 1)[-1]
                if ":" in last:
                    name, _, version = ref.rpartition(":")
                else:
                    name, version = ref, (base.split("@", 1)[1] if "@" in base else "")
                comp = _component(name, version, "container")
                found[comp["bom-ref"]] = comp
            for pkg, ver in _PIP_RE.findall(text):
                comp = _component(pkg, ver, "pypi")
                found[comp["bom-ref"]] = comp
    return sorted(found.values(), key=lambda c: (c["name"], c["version"]))


def main() -> int:
    components = collect()
    sbom = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": "urn:uuid:" + str(uuid.uuid4()),
        "version": 1,
        "metadata": {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "tools": [{"vendor": "OpenNodeShift", "name": "scripts/sbom.py", "version": "0.1.0"}],
            "component": {
                "type": "application", "name": "opennodeshift", "version": "0.1.0",
                "licenses": [{"license": {"id": "AGPL-3.0-or-later"}}],
            },
        },
        "components": components,
    }
    out = sys.argv[1] if len(sys.argv) > 1 else OUT
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(sbom, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    sys.stderr.write(f"[sbom] wrote {len(components)} components to {out}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
