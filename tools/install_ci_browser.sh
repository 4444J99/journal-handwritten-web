#!/usr/bin/env bash
set -euo pipefail

browser=${1:?expected chromium or webkit}
case "$browser" in
  chromium|webkit) ;;
  *) exit 2 ;;
esac

sudo tee /etc/apt/apt.conf.d/99playwright-timeout >/dev/null <<'EOF'
Acquire::http::Timeout "30";
Acquire::https::Timeout "30";
Acquire::Retries "3";
DPkg::Lock::Timeout "60";
EOF
npx_bin="$(command -v npx)"
status=0
for attempt in 1 2 3; do
  if sudo env "PATH=$PATH" NPM_CONFIG_CACHE=/tmp/npm-cache-playwright-deps \
    timeout --kill-after=30s 330s "$npx_bin" --yes playwright@1.57.0 install-deps "$browser"; then
    status=0
    break
  else
    status=$?
  fi
  echo "Install $browser deps attempt $attempt failed (exit $status)" >&2
  if [ "$attempt" -lt 3 ]; then
    sudo DEBIAN_FRONTEND=noninteractive timeout --kill-after=10s 50s dpkg --configure -a || true
    sleep 10
  fi
done
[ "$status" -eq 0 ] || exit "$status"
for attempt in 1 2 3; do
  if timeout --kill-after=30s 120s npx --yes playwright@1.57.0 install "$browser"; then
    exit 0
  else
    status=$?
  fi
  echo "Install $browser binary attempt $attempt failed (exit $status)" >&2
  if [ "$attempt" -lt 3 ]; then
    sleep 10
  fi
done
exit "$status"
