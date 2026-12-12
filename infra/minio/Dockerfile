# MinIO server built from source.
# The official minio/minio image is no longer published on Docker Hub (and quay.io needs auth),
# so we build the last upstream release ourselves. The repo is archived; this tag is final.
ARG MINIO_RELEASE=RELEASE.2025-10-15T17-29-55Z

FROM golang:1.24-bookworm AS build
ARG MINIO_RELEASE
RUN git clone --depth 1 --branch ${MINIO_RELEASE} https://github.com/minio/minio.git /src
WORKDIR /src
RUN CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o /out/minio .

FROM debian:bookworm-slim
ARG MINIO_RELEASE
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl \
 && rm -rf /var/lib/apt/lists/*
COPY --from=build /out/minio /usr/local/bin/minio
LABEL org.opencontainers.image.version=${MINIO_RELEASE} \
      org.opencontainers.image.source=https://github.com/cata-g/Hackstage-TourMind \
      org.opencontainers.image.description="MinIO server built from source for TourMind" \
      org.opencontainers.image.licenses=AGPL-3.0

EXPOSE 9000 9001
ENTRYPOINT ["minio"]
CMD ["server", "/data", "--console-address", ":9001"]
