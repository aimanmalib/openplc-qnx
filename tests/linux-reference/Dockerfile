# SPDX-License-Identifier: GPL-3.0-only
# Linux reference image: upstream OpenPLC Runtime test dependencies on Debian, no QNX software.
# Built and run by scripts/linux-reference.sh. The upstream tree is not baked in; it is streamed
# into a tmpfs at run time from the pinned commit, so the image only holds toolchains and wheels.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends g++ gcc make libc6-dev \
 && rm -rf /var/lib/apt/lists/*

# requirements/ is assembled by scripts/linux-reference.sh from the pinned upstream commit:
# requirements.txt plus every core/src/drivers/plugins/python/*/requirements.txt (as upstream CI does).
COPY requirements/ /tmp/requirements/
RUN pip install --no-cache-dir --disable-pip-version-check \
      $(for f in /tmp/requirements/*.txt; do printf -- '-r %s ' "$f"; done) \
      pytest pytest-asyncio pytest-timeout \
 && rm -rf /tmp/requirements

COPY run-baselines.sh suites.conf /opt/linux-reference/
ENTRYPOINT ["bash", "/opt/linux-reference/run-baselines.sh"]
