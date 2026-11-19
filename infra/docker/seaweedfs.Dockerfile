FROM golang:1.27.4-bookworm@sha256:4fa7c968ba93f1635670522dbb01a2c78150443e1385746924566079f36570ea AS weed
ENV CGO_ENABLED=0 GOTOOLCHAIN=local GOPROXY=https://proxy.golang.org GOSUMDB=sum.golang.org
WORKDIR /build/seaweedfs

# SeaweedFS 4.52 (984eac6a790be89e2a11de175a7413e1e3e32dd3).
# Backport x/net v0.62.0 for GO-2026-6860 before an upstream image ships the fix.
RUN --mount=type=cache,id=finsight-seaweedfs-mod,target=/go/pkg/mod,sharing=locked \
    --mount=type=cache,id=finsight-seaweedfs-build,target=/root/.cache/go-build,sharing=locked \
    module=github.com/seaweedfs/seaweedfs \
    && version=v0.0.0-20261102112406-984eac6a790b \
    && go mod download "${module}@${version}" \
    && test "$(cat "/go/pkg/mod/cache/download/${module}/@v/${version}.ziphash")" = \
        'h1:zIGjbVHBYe0zsKjRfN0QVjR8pIlHHpJ8aMS/Iorqp9I=' \
    && cp -a "/go/pkg/mod/${module}@${version}/." . \
    && chmod u+w . go.mod go.sum \
    && test "$(grep -Ec '^[[:space:]]+golang\.org/x/net v0\.61\.0$' go.mod)" -eq 1 \
    && sed -i 's|golang\.org/x/net v0\.61\.0$|golang.org/x/net v0.62.0|' go.mod \
    && printf '%s\n' \
        'golang.org/x/net v0.62.0 h1:18ELalfM5+XNRwzM2nYqXsZQ9ByS1uhj2O/U7+5jqRY=' \
        'golang.org/x/net v0.62.0/go.mod h1:WgDCOTH8iwtB66T4/GfI94AHo/hhdb7Hah9NDseQfiI=' >> go.sum \
    && go build -p 2 -mod=readonly -trimpath -buildvcs=false \
        -ldflags '-s -w -X github.com/seaweedfs/seaweedfs/weed/util/version.COMMIT=984eac6a7' \
        -o /out/weed ./weed \
    && go version -m /out/weed | awk 'NR == 1 && $NF == "go1.27.4" {fixed=1} END {exit !fixed}' \
    && go version -m /out/weed | awk '$1 == "dep" && $2 == "golang.org/x/net" && $3 == "v0.62.0" {fixed=1} END {exit !fixed}'

FROM chrislusf/seaweedfs:4.52@sha256:57877e32bb90073b37dc109b438ba66e84fd5ed9ced5f5c04f56444ef243ce59
COPY --from=weed /out/weed /usr/bin/weed
