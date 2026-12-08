FROM docker.io/goacme/lego:v5.8.2@sha256:35bc1a435059c2404229a97485668e74c1152dd0233fbe896bfc18c3961e6392 AS lego
FROM docker.io/library/python:3.14-alpine@sha256:601e99e090cb08c2784a42395487709500bc39930307fe72f3f11a8f3c430762
ARG BUILD_VERSION=dev
ARG BUILD_ARCH
LABEL io.hass.version="${BUILD_VERSION}" io.hass.type="app" io.hass.arch="${BUILD_ARCH}"
RUN apk add --no-cache ca-certificates openssl
COPY --from=lego /lego /usr/local/bin/lego
COPY app/run.py /usr/local/bin/home-acme.py
RUN python3 -m py_compile /usr/local/bin/home-acme.py && lego run --help | grep -q -- --renew-force
CMD ["python3", "-u", "/usr/local/bin/home-acme.py"]
