# Contexto de build dedicado, contendo somente o wheel verificado do kit.
FROM node:22-slim AS node
FROM python:3.12-slim
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm && \
    ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx && \
    apt-get update && apt-get install -y --no-install-recommends git && \
    apt-get clean
COPY quality_gates-*.whl /tmp/
RUN python -m pip install --disable-pip-version-check --no-cache-dir /tmp/quality_gates-*.whl pytest-xdist==3.8.0 && \
    python -m pip check && npx --yes -p jscpd@5.4.3 jscpd --version
ENV npm_config_offline=true PYTHONDONTWRITEBYTECODE=1
WORKDIR /work
