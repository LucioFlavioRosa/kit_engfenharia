#!/bin/sh
# Execute a partir da raiz da cópia do kit, com Python e Node selecionados no CI.
set -eu
folder=$(mktemp -d)
python -m pip wheel --no-deps ./gates -w "$folder"
cp workstation/containers/Dockerfile "$folder/"
image="kit-gates:ci-$(python -c 'import uuid; print(uuid.uuid4().hex)')"
docker build --tag "$image" "$folder"
trap 'docker image rm "$image"' EXIT
KIT_DOCKER_TESTS=1 KIT_TEST_IMAGE="$image" python -m pytest -q workstation/tests/test_runtime.py workstation/tests/test_gate_runtime.py
python -I workstation/tests/ci_consulting.py
KIT_DOCKER_TESTS=1 python -I workstation/tests/ci_links.py

docker pull postgres:17-alpine
docker pull mcr.microsoft.com/azure-storage/azurite:3.33.0
KIT_RC4_SERVICES=1 KIT_TEST_IMAGE="$image" python -m pytest -q workstation/tests/test_pilot_rc4.py -k disposable_integration
KIT_TEST_CHROME=1 python -I workstation/tests/ci_browser.py
KIT_TEST_CHROME=1 KIT_TEST_PNPM=1 python -I workstation/tests/ci_browser.py

# Provar coleta real, recuperação e estabilidade sem clonar código de cliente.
KIT_TEST_IMAGE="$image" python -I workstation/tests/ci_recovery6.py
npm install --prefix "$folder/front-tools" --ignore-scripts --no-audit --no-fund pnpm@10.34.11
PATH="$folder/front-tools/node_modules/.bin:$PATH" python -I workstation/tests/ci_front6.py pnpm --trust
