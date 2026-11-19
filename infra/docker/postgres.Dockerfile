FROM python:3.14.10-slim-bookworm@sha256:516b51cb9db2ef061e465c803e50f64361b82cefd91e525b889b967b83e83527 AS certificates
FROM golang:1.27.4-bookworm@sha256:4fa7c968ba93f1635670522dbb01a2c78150443e1385746924566079f36570ea AS gosu
ENV CGO_ENABLED=0 GOTOOLCHAIN=local
# Same gosu 1.20 source as upstream; refresh its embedded Go standard library.
RUN go install -trimpath github.com/tianon/gosu@29b939aa5bd4dc588af765b8248f6e39150d2565 \
    && go version -m /go/bin/gosu | awk 'NR == 1 && $NF == "go1.27.4" {fixed=1} END {exit !fixed}' \
    && /go/bin/gosu --version \
    && /go/bin/gosu nobody id

FROM postgres:18.6-bookworm@sha256:5c4783a8cc3f0074912164f94dfa1be4e043438f0f707cf968d7af9a0d31a2c8
COPY --from=certificates /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
# CVE-2026-109518: bootstrap over HTTPS and pin the Debian security update.
RUN sed -i 's|http://|https://|g' /etc/apt/sources.list.d/* \
    && apt-get update --error-on=any \
    && apt-get install --yes --no-install-recommends --only-upgrade apt=2.6.2 libapt-pkg6.0=2.6.2 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=gosu /go/bin/gosu /usr/local/bin/gosu
RUN gosu --version && gosu postgres id
