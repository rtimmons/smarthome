FROM docker.io/library/caddy:2.11.9-alpine@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0

# QNAP supplies the dedicated numeric UID/GID at runtime. Copy the binary to
# remove any file capabilities inherited from the upstream layer.
RUN cat /usr/bin/caddy > /usr/bin/caddy.nonroot \
    && chmod 0555 /usr/bin/caddy.nonroot \
    && mv /usr/bin/caddy.nonroot /usr/bin/caddy
