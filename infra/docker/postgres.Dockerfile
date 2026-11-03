FROM golang:1.27.3-bookworm@sha256:d9b6a1beb9474adc2a1ce842573639b44b2a0dd49b6669f51d3821baf9ec37c9 AS gosu
ENV CGO_ENABLED=0 GOTOOLCHAIN=local
# Same gosu 1.20 source as upstream; refresh its embedded Go standard library.
RUN go install -trimpath github.com/tianon/gosu@29b939aa5bd4dc588af765b8248f6e39150d2565 \
    && /go/bin/gosu --version \
    && /go/bin/gosu nobody id

FROM postgres:18.6-bookworm@sha256:5c4783a8cc3f0074912164f94dfa1be4e043438f0f707cf968d7af9a0d31a2c8
COPY --from=gosu /go/bin/gosu /usr/local/bin/gosu
RUN gosu --version && gosu postgres id
