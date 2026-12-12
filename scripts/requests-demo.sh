#!/bin/sh
# Rebuild the Requests demo from scratch: same commit, its own test env, fresh records, map.
set -e
cd "$(dirname "$0")/.."
COMMIT=76dfda3dbbe33933fa68700320ad889a3b97aa6a
if [ ! -d examples/requests ]; then
  git clone -q https://github.com/psf/requests.git examples/requests
fi
git -C examples/requests fetch -q --depth 1 origin "$COMMIT" 2>/dev/null || true
git -C examples/requests checkout -q "$COMMIT"
[ -d .venv ] || { uv venv -q .venv --python 3.12 && uv pip install -q --python .venv/bin/python -r requirements.txt pytest; }
if [ ! -d examples/.venv-requests ]; then
  uv venv -q examples/.venv-requests --python 3.12
  uv pip install -q --python examples/.venv-requests/bin/python -e 'examples/requests[socks]' \
    'pytest-httpbin==2.1.0' 'httpbin~=0.10.0' pytest-cov pytest-mock trustme pytest
fi
mkdir -p records out
# the only step that runs code: Requests' own tests, in Requests' own environment
examples/.venv-requests/bin/python pymap/collect.py examples/requests -o records/requests.json -- tests
.venv/bin/python -m pymap examples/requests -r records/requests.json --exclude docs --exclude ext \
  --title "Requests (psf/requests @76dfda3)" -o out/requests-map.html
echo "열기: open out/requests-map.html"
