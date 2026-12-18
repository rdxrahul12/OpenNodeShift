# Air-gapped bundle (AGPL-3.0-or-later)

`build_bundle.sh` runs on a connected machine. It builds the Compose images,
saves them to a tar archive, packages the Helm chart, writes a CycloneDX SBOM
and writes checksums. Copy the output folder to the offline host.

On the offline host:

1. `gunzip -c images/onds-images.tar.gz | docker load`
2. `sha256sum -c SHA256SUMS`
3. `docker compose -f deploy/compose/docker-compose.yml up -d --no-build`
4. Set `ONDS_UPSTREAM_URL` and `ONDS_WHISPER_URL` to local model endpoints.
   No cloud service is needed. Check that no proxy or telemetry is configured.

The gateway does not send telemetry. Outbound calls happen only to configured
URLs (provider, detection, guardrails, Whisper, connectors). Connector egress
uses a host allow list and blocks private IPs unless `ONDS_ALLOW_LOCAL_CONNECTORS=1`.
