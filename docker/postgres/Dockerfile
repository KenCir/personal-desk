FROM postgres:18.7-alpine3.25@sha256:8b91ad9fee480dd9c050dd82285299bd6922db2a7cf19afb00fdb936ec561ce5 AS os-base
# The Alpine BusyBox fix is not yet available on every platform. Keep the
# official entrypoint, replacing its shell utilities without shipping wget.
# Install the shell before removing BusyBox, which provides add-shell.
RUN apk --no-cache add oils-for-unix \
    && apk --no-cache add --upgrade '!busybox' oils-for-unix-binsh util-linux-misc musl-locales \
        coreutils findutils gawk grep gzip sed xz 'krb5-libs>=1.22.4-r0' \
    && test ! -e /bin/busybox

FROM os-base AS runtime
