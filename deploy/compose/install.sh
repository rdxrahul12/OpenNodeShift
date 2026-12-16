#!/usr/bin/env sh
# OpenNodeShift — MVP core install script (AGPL-3.0-or-later)
# POSIX sh. Creates .env with a random API key, then starts the stack.
set -eu

cd "$(dirname "$0")"

if [ ! -f .env ]; then
  cp .env.example .env
  chmod 600 .env 2>/dev/null || true
  KEY="onds_sk_$(python3 -c 'import secrets;print(secrets.token_hex(20))' 2>/dev/null || openssl rand -hex 20)"
  # Replace the placeholder key only.
  if sed --version >/dev/null 2>&1; then
    sed -i "s|^ONDS_API_KEYS=.*|ONDS_API_KEYS=$KEY|" .env
  else
    sed -i '' "s|^ONDS_API_KEYS=.*|ONDS_API_KEYS=$KEY|" .env
  fi
  echo "Created .env with a random API key."
  echo "Your API key: $KEY"
  echo "Store it now. It is shown once here and kept in .env (chmod 600)."
else
  echo ".env already exists; keeping it."
fi

echo "Starting OpenNodeShift MVP core (detect + gateway)..."
docker compose up -d --build
echo
echo "Health:  curl -s http://127.0.0.1:8080/healthz"
echo "Models:  curl -s http://127.0.0.1:8080/v1/models -H \"Authorization: Bearer \$ONDS_API_KEY\""
