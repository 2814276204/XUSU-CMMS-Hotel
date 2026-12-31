#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TLS_DIR="${TLS_DIR:-$ROOT_DIR/certs/tls}"
TLS_HOSTNAME="${TLS_HOSTNAME:-$(hostname -f 2>/dev/null || hostname)}"
TLS_DAYS="${TLS_DAYS:-825}"

mkdir -p "$TLS_DIR"
chmod 700 "$TLS_DIR"

if [[ -f "$TLS_DIR/fullchain.pem" && -f "$TLS_DIR/privkey.pem" && "${FORCE:-false}" != "true" ]]; then
  echo "TLS certificate already exists in $TLS_DIR; set FORCE=true to regenerate"
  exit 0
fi

san="DNS:${TLS_HOSTNAME},DNS:localhost,IP:127.0.0.1"
if [[ -n "${TLS_EXTRA_SAN:-}" ]]; then
  san="${san},${TLS_EXTRA_SAN}"
fi

openssl req -x509 -newkey rsa:4096 -sha256 -days "$TLS_DAYS" -nodes \
  -keyout "$TLS_DIR/privkey.pem" \
  -out "$TLS_DIR/fullchain.pem" \
  -subj "/CN=${TLS_HOSTNAME}" \
  -addext "subjectAltName=${san}"

chmod 600 "$TLS_DIR/privkey.pem"
chmod 644 "$TLS_DIR/fullchain.pem"
echo "Generated self-signed certificate for ${TLS_HOSTNAME} in $TLS_DIR"
echo "Replace it with a trusted certificate (fullchain.pem + privkey.pem) before external production use."
