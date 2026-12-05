# Alpine, not python:*-slim (Debian): Workday's Cloudflare bot check challenges Debian's and
# Fedora's Python on the first request but lets Alpine's through (tested 5 Dec 2026). Workday
# requests go through curl anyway (tracker/http.py), so this is a second line of defence.
FROM python:3.12-alpine

# bash runs docker/run.sh. tzdata is required by tracker/snapshot.py
# (ZoneInfo("Australia/Sydney")). curl makes Workday's requests and the healthcheck pings.
# git and openssh-client support autonomous sync.
RUN apk add --no-cache \
        bash \
        ca-certificates \
        curl \
        git \
        openssh-client \
        tzdata

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Australia/Sydney

WORKDIR /repo

COPY docker/run.sh /usr/local/bin/tracker-run
RUN chmod +x /usr/local/bin/tracker-run

ENTRYPOINT ["/usr/local/bin/tracker-run"]
