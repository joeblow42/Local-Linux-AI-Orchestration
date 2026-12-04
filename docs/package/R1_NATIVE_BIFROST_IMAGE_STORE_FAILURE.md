# R1 native install failure at Bifrost image lookup

## Scope and disposition

Second owner-run native attempt, December 3, 2026. Candidate `localai-home 0.1.0~r1.12`, Bodhi 7 HWE AMD64 on native ext4, Docker `29.1.3-0ubuntu3~22.04.2`, containerd `2.2.1-0ubuntu1~22.04.2`. E10 passed. E11 failed with exit status 1 and no release-ready marker. The separate classic-store probe passed the exact image lookup. Full installation, runtime, and FAT remain open.

## Evidence and cause

1. Owner preflight passed all three checksums and the four-package offline plan. During apply the four packages configured, and Docker and containerd started in the restricted system slice. The earlier retained-enablement failure did not recur.
2. Docker reported the loaded image as `sha256:a1c90607dcfd13c1fb2f9476ceb3bb24407a50ade7fdf3e61a59fb42b09e5c57`. The original gateway script queried `docker image inspect` using `sha256:cb9097951aae40c85068d4b595086dc5e67352dc1736395241e1c2d2090926b8`. The active store returned no such image for that lookup. No Bifrost container started.
3. The independent daemon query identified the containerd snapshotter. Read-only archive inspection and blob hashing traced the reported OCI index through the AMD64 manifest `sha256:153e3fb5ce82b76825275a0f6d02332bb4847aaf1d9a432980a042ee410fbf24` to the exact pinned config digest. The platform was Linux AMD64. [Docker documentation on the fresh-install default](https://docs.docker.com/engine/storage/containerd/)
4. A temporary daemon using the exact packaged Docker version ran in the guarded slice with a private socket, data directory and containerd namespace. With `features.containerd-snapshotter=false` it selected classic `overlay2`. It loaded the unchanged archive and resolved the exact pinned config digest as Linux AMD64. No container was started. The test image was removed from its temporary store and the probe daemon stopped.
5. The owner authorized archiving this attempt and configuring the R1-only daemon to use the verified classic store. The pinned binary validated the config. A fresh owner-run installation is required to verify this deployment setting end to end.

The installer pins the image config digest and assumes it can use that digest for a Docker image lookup. The Docker 29 fresh-install store exposes the imported index for this archive. Both digests identify verified components of the same supplied artifact.

## Fix verification

- Load the same authenticated archive offline into freshly initialized classic and containerd image stores using the pinned Docker build.
- Validate the approved config, manifest and Linux AMD64 platform relationship before starting Bifrost. Exercise missing image, wrong platform and unexpected config rejection. Keep the no-pull control.
- If the release explicitly supports only the classic store, check and report that requirement during preflight before package or application state changes.
- Independently verify Bifrost start, cgroup placement, loopback health, no egress, and owner-run ready marker and exit status. A successful diagnostic image lookup alone does not satisfy E11.

## Private evidence on the target laptop

The table gives owner-authorized local paths. GitHub contains this sanitized record. Raw logs and credentials stay on the laptop. The archive is root-restricted.

| Evidence | Local path or SHA-256 |
| --- | --- |
| Runs and statuses | `/var/log/localair1-evidence/attempt-2-archive/localai-install-logs.oMGrlN/` |
| `01-preflight.log` | `11df443ba2d6d596f752c336f2f1f8089818d0c7f2a8bc7d68ae887cfad15d62` |
| `02-install.log` | `541a997c76dc2f8094b0de2ab19837b96e2ef206e2b786ff19827d760ae04623` |
| `03-diagnostics.log` | `7448bb7256dd192cd55facf2481d9e3384bc3a5ec496ffee6d1a7be1d01d68e2` |
| Audit, storage and independent baseline | `/var/log/localair1-evidence/retry-run/` |
| Classic image-store diagnostic | `/var/log/localair1-evidence/retry-run/classic-image-probe/` |
| Transcript checksum index and before/after daemon configurations | `/var/log/localair1-evidence/attempt-2-archive/` |

[Failure checkpoint](https://github.com/joeblow42/Local-Linux-AI-Orchestration/commit/069859f43dd2faa75f1723168cb6896122fd7aa7) · [Isolated diagnostic](https://github.com/joeblow42/Local-Linux-AI-Orchestration/commit/06b1d6358455c2be21b15884624d69e78da9c652) · [Reset and compatibility configuration](https://github.com/joeblow42/Local-Linux-AI-Orchestration/commit/8f8f76984bb9b66ea967edc8cae81f35a6ee77bc)
