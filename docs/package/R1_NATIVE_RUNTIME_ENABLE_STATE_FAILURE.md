# R1 native install failure from retained runtime enablement

## Scope and disposition

First owner-run native attempt, December 3, 2026. Candidate `localai-home 0.1.0~r1.12`, Bodhi 7 HWE AMD64 on native ext4, Docker `29.1.3-0ubuntu3~22.04.2`, containerd `2.2.1-0ubuntu1~22.04.2`. E10 passed. E11 failed with exit status 1 and no release-ready marker. The later attempt cleared this particular startup failure. Release acceptance remains open.

## Evidence and cause

1. Owner preflight verified all three original payloads, reported `OFFLINE_APT_PLAN_OK`, and exited 0. The apply transaction configured all four pinned packages. Ollama started in the restricted user slice.
2. Containerd's maintainer-script output reported that the disabled, inactive service was skipped. Docker, its socket, and containerd were installed, disabled, and inactive. No daemon start attempt appeared in the unit journals. The gateway's first Docker API request failed because the Unix socket was absent. WebUI and LangGraph had not started.
3. Debian's read-only unit-helper query returned disabled for all three runtime units. Its saved wanted-link entries were present, and the referenced links were absent. Docker's read-only init-helper policy query returned 101 for a start request. A private mount-namespace control with an empty helper-state directory returned the first-install enabled default for all three units.
4. An independent guarded start made the socket available and confirmed Docker and containerd in the restricted system slice. Docker reported the systemd cgroup driver on cgroup v2. No container ran. Both daemons and the socket were returned to disabled and inactive after the test.
5. After the owner approved a reset, the four attempt packages were removed and the exact stale helper records and masks were archived. The next original owner apply created all three enablement links, and both daemons started in the guarded slice before the separate Bifrost image lookup failure.

The host unmask step cleared the masks but missed the retained enablement records. The original installer delegates daemon activation to APT and reaches its gateway query without first reporting the runtime startup prerequisite. The section 2 shell transcript also recorded a missing leading `i` in `if`. The supplied block passed a Bash syntax check, preflight had passed, and the apply itself ran to the independent Docker socket failure.

## Fix verification

- Exercise a newly installed runtime and a remove-and-reinstall case with retained disabled helper records.
- Verify an actionable prerequisite result if runtime activation is unavailable. Preserve an intentional administrator disable unless the operator authorizes a change.
- Verify successful guarded daemon and socket readiness before Bifrost startup, while preserving offline behavior and partial-state evidence.
- Repeat owner-run apply with the governed candidate and collect the original result, diagnostics and independent runtime membership. A successful daemon probe alone does not satisfy E11.

## Private evidence on the target laptop

The table gives owner-authorized local paths. GitHub contains this sanitized record. Raw logs and credentials stay on the laptop. The archive is root-restricted.

| Evidence | Local path or SHA-256 |
| --- | --- |
| Runs and statuses | `/var/log/localair1-evidence/attempt-1-archive/localai-install-logs.QIG981/` |
| `01-preflight.log` | `7c8c3cc416f280f36961e1fb285255e349cfc344befc2b9ab1ec793640757a06` |
| `02-install.log` | `2757369479bc8bf860dbf607b3016e3c7d8d924bd60b9ba48240f1de56acb8da` |
| `03-diagnostics.log` | `ee0bd78f57c38a8d19ef4d760ddd537411cae878df4844e6f13241c2e8576f6e` |
| Independent daemon journal | `/var/log/localair1-evidence/native-run/daemon-only-probe-journal.txt` |
| Audit, storage, baseline and transcript checksum index | `/var/log/localair1-evidence/native-run/` |
| Archived helper entries | `/var/log/localair1-evidence/attempt-1-archive/helper/` |

[Failure checkpoint](https://github.com/joeblow42/Local-Linux-AI-Orchestration/commit/54edecdabeaf5d3c8825c2535f3d5a2e4d276979) · [Guarded daemon diagnostic](https://github.com/joeblow42/Local-Linux-AI-Orchestration/commit/6ef8d8c308d74886144e030c91780cfa002c5715) · [Syntax clarification](https://github.com/joeblow42/Local-Linux-AI-Orchestration/commit/4def907dca4166df36a2410d41ab8b724fe2943b) · [Reset checkpoint](https://github.com/joeblow42/Local-Linux-AI-Orchestration/commit/c4277074c55ffec11a054f03f8aab5c5176c6e70)
