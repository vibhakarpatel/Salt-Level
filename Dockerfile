FROM debian:trixie-slim

COPY raspberrypi-archive-keyring.pgp /usr/share/keyrings/raspberrypi-archive-keyring.pgp

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN printf '%s\n' \
        'Types: deb' \
        'URIs: http://archive.raspberrypi.com/debian/' \
        'Suites: trixie' \
        'Components: main' \
        'Signed-By: /usr/share/keyrings/raspberrypi-archive-keyring.pgp' \
        > /etc/apt/sources.list.d/raspi.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        python3 \
        python3-lgpio \
        python3-paho-mqtt \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/salt-level
COPY salt-GitHub.py /opt/salt-level/salt-GitHub.py

CMD ["python3", "/opt/salt-level/salt-GitHub.py"]
