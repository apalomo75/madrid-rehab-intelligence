#!/usr/bin/env bash
# Run from the repository root with the local Python and Node environments ready.
set -euo pipefail
export MRI_REPORT="${MRI_REPORT:-reports/session_75c}"
export MRI_ORIGINS=https://127.0.0.1:3001 MRI_ENV=production
export MRI_PUBLIC_SHA256=419801b02f7d40cc8b185198c4ab20dd0a5fe8bd6dde245fa3d0046618cce495
export NEXT_PUBLIC_API_URL=https://127.0.0.1:8001 NEXT_TELEMETRY_DISABLED=1 MRI_BETA=1
tmp=$(mktemp -d)
export MRI_CERT="$tmp/cert.pem" MRI_KEY="$tmp/key.pem"
cleanup() {
  if [[ -n ${frontend:-} ]]; then kill "$frontend" 2>/dev/null || true; fi
  if [[ -n ${backend:-} ]]; then kill "$backend" 2>/dev/null || true; fi
  rm -rf "$tmp"
}
trap cleanup EXIT
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -keyout "$MRI_KEY" -out "$MRI_CERT" -subj /CN=localhost -addext "subjectAltName=IP:127.0.0.1,DNS:localhost" 2>/dev/null
LOCAL_SPKI=$(openssl x509 -in "$MRI_CERT" -pubkey -noout |openssl pkey -pubin -outform DER|openssl dgst -sha256 -binary|openssl base64)
export LOCAL_SPKI
cp -r web/{app,package*.json,next.config.mjs,tsconfig.json,next-env.d.ts} "$tmp/"
ln -s "$PWD/web/node_modules" "$tmp/node_modules"
cat >"$tmp/local.cjs" <<'JS'
const fs=require('fs'),https=require('https'),app=require('next')({dev:false})
app.prepare().then(()=>https.createServer({key:fs.readFileSync(process.env.MRI_KEY),cert:fs.readFileSync(process.env.MRI_CERT)},app.getRequestHandler()).listen(3001,'127.0.0.1'))
JS
(cd "$tmp" && npm run build && npm run check)
api_python="${API_PYTHON:-$PWD/.venv/bin/python}"
(cd "$MRI_REPORT/beta" && export PYTHONPATH=src MRI_PUBLIC_DIR=catalogue && exec "$api_python" -B -m uvicorn api.main:app --no-access-log --port 8001 --ssl-keyfile "$MRI_KEY" --ssl-certfile "$MRI_CERT") &
backend=$!
(cd "$tmp" && exec node local.cjs) &
frontend=$!
for url in "$MRI_ORIGINS" "$NEXT_PUBLIC_API_URL/health"; do
  curl -fsS --retry 8 --retry-delay 1 --retry-connrefused --cacert "$MRI_CERT" "$url" >/dev/null
done
PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-/tmp/browser75}" PYTHONPATH=src .venv/bin/python tests/validate_session75c.py
