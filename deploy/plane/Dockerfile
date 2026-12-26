# The role image of the kernel driver. Build it from the build context of the kernel (campaign/build.sh), with the
# folder `lab-ctx/` that has the lab files below. The base images have a fixed digest.
# The image has no hidden data and no key (C12). It has the pod files of the driver, and in /app/modules the public study modules of
# lab_plane/wire.py MODULES: naming.py of study G7 (the step function, the public task rows and the public scorer).
FROM docker.io/library/golang@sha256:09fb8a652cf7a990b714c46a9f0f5fd2d5bc2222d995166b91907c1c05b7d0e8 AS runner-build
WORKDIR /src
COPY go.mod go.sum ./
COPY .acquired/goproxy /acquired/goproxy
RUN --network=none GOPROXY=file:///acquired/goproxy GOSUMDB=off go mod download
COPY cmd/runner/ cmd/runner/
COPY internal/ internal/
RUN --network=none CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -trimpath -buildvcs=false -o /out/runner ./cmd/runner
FROM docker.io/library/python@sha256:7dff173021016c8829ae58d5ce112ffc388073ebe67f351aeb6ba2909e35f847 AS lab-step
COPY --from=runner-build /out/runner /runner
COPY sdk/python/ /app/sdk/python/
COPY lab-ctx/lab/__init__.py lab-ctx/lab/contract.py lab-ctx/lab/arrangements.py /app/lab/
COPY lab-ctx/lab_plane/__init__.py lab-ctx/lab_plane/wire.py lab-ctx/lab_plane/adapter.py lab-ctx/lab_plane/runbox.py lab-ctx/lab_plane/entry.py /app/lab_plane/
COPY lab-ctx/studies/g7/naming.py /app/modules/
# The base image has no compiled files, and a step cannot save them. Without this line, each step compiles its imports again.
# The checked hash makes Python compare each compiled file with its source. Without -B, the command itself saves files with no hash.
# The interpreter gives the path of its library, because compileall ignores a missing folder and still succeeds.
RUN --network=none lib=$(python3 -I -B -c 'import sysconfig; print(sysconfig.get_path("stdlib"))') && python3 -I -B -m compileall -q --invalidation-mode checked-hash "$lib" /app
USER 0:0
ENTRYPOINT ["/runner"]
