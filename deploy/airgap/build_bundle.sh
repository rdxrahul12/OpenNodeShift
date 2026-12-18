#!/usr/bin/env bash
# OpenNodeShift — air-gapped bundle builder (AGPL-3.0-or-later)
# Builds the compose images, saves them as a tar archive, packages the Helm
# chart, writes an SBOM and a checksum file. Run on a connected machine, then
# copy the output folder to the offline host.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:-$ROOT/dist/airgap}"
mkdir -p "$OUT/images" "$OUT/chart" "$OUT/sbom"

echo "[airgap] building compose images"
docker compose -f "$ROOT/deploy/compose/docker-compose.yml" build

echo "[airgap] tagging images for the Helm chart"
docker tag compose-detect:latest opennodeshift/detect:0.1.0
docker tag compose-guardrails:latest opennodeshift/guardrails:0.1.0
docker tag compose-gateway:latest opennodeshift/gateway:0.1.0

echo "[airgap] saving images"
docker save \
  docker.io/library/postgres:16 \
  opennodeshift/detect:0.1.0 \
  opennodeshift/guardrails:0.1.0 \
  opennodeshift/gateway:0.1.0 \
  | gzip > "$OUT/images/onds-images.tar.gz"

echo "[airgap] packaging Helm chart"
HELM_BIN=""
if command -v helm >/dev/null 2>&1; then
  HELM_BIN="helm"
else
  for cand in \
    /c/Users/*/AppData/Local/Microsoft/WinGet/Packages/Helm.Helm_Microsoft.Winget.Source_8wekyb3d8bbwe/windows-amd64/helm.exe \
    "/usr/local/bin/helm" \
    "/usr/bin/helm"; do
    if [ -x "$cand" ]; then HELM_BIN="$cand"; break; fi
  done
fi
if [ -n "$HELM_BIN" ]; then
  "$HELM_BIN" package "$ROOT/deploy/helm/opennodeshift" -d "$OUT/chart"
else
  echo "[airgap] helm not found; copying chart source instead"
  cp -r "$ROOT/deploy/helm/opennodeshift" "$OUT/chart/"
fi

echo "[airgap] writing SBOM"
if command -v python3 >/dev/null 2>&1; then
  python3 "$ROOT/scripts/sbom.py" "$OUT/sbom/onds-sbom.json"
elif command -v python >/dev/null 2>&1; then
  python "$ROOT/scripts/sbom.py" "$OUT/sbom/onds-sbom.json"
else
  echo "[airgap] python not found; skipping SBOM" >&2
fi

echo "[airgap] writing checksums"
( cd "$OUT" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS )

cat > "$OUT/INSTALL.txt" <<'EOF'
Air-gapped install (OpenNodeShift)
1. Load images:   gunzip -c images/onds-images.tar.gz | docker load
2. Check files:   sha256sum -c SHA256SUMS
3. Compose:       docker compose -f deploy/compose/docker-compose.yml up -d --no-build
   (set ONDS_UPSTREAM_URL to a local model endpoint; no cloud calls are needed)
4. Helm:          helm install onds chart/opennodeshift-*.tgz -f your-values.yaml
5. SBOM:          sbom/onds-sbom.json (CycloneDX 1.5)
EOF

echo "[airgap] bundle ready: $OUT"
