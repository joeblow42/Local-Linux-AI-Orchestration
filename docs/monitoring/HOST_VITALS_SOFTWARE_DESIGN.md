# Host Vitals Monitor Software Development and Design

**Design checkpoint · December 5, 2026 · Implementation and verification pending**

## Purpose and authority

Capture enough evidence to investigate freezes and display corruption during LocalAI tests on the Bodhi Linux 7 HP laptop. Use a low-overhead, foreground Python 3.10+ tool with bounded logs that can be read after an interrupted run. The engineering plan explains the measurements and operating context. This specification defines the first implementation boundary, behavior, and verification. Use this document as the single work and verification record for the first increment. [Engineering plan](HOST_VITALS_MONITOR_ENGINEERING_PLAN.txt)

On December 5 the owner directed that the v3.0 Standard and Guide lead this work until revised. Both references are pinned to Git commit `006138630c20b9ceb6fd20da6b0d0d537ea5ec51`. Apply Standard §18.4 and Guide §§13.2 and 14.3 to keep requirements, design, and verification together in this record. [Governance Standard v3.0](https://github.com/joeblow42/Local-Linux-AI-Orchestration/blob/006138630c20b9ceb6fd20da6b0d0d537ea5ec51/docs/governance/AI_Assisted_Software_Engineering_Governance_Standard_v3_0_DRAFT.odt) · [Roadmap Guide v3.0](https://github.com/joeblow42/Local-Linux-AI-Orchestration/blob/006138630c20b9ceb6fd20da6b0d0d537ea5ec51/docs/governance/Software_Development_Roadmap_Planning_and_Execution_Guide_v3_0_DRAFT.odt)

The owner agreed to JSON configuration, separate rotation at each destination, a passive basement receiver, and an optional laptop-sent heartbeat. The outbound log transfer changes the data flow, so apply the Standard's **material-change** controls to that part of the design. Start with a local-only, operator-run increment on Bodhi 7. The material boundary is the first transmission of real logs to the configured basement endpoint. The owner selected `bodhi-basement@basement` and `/mnt/backups` and reported passwordless access through `ssh basement`. Use a disposable receiver to qualify the protocol before sending real logs. LBT integration and R1 FAT remain separate decisions.

## Requirements and verification

These clauses translate the approved scope into implementation and test predicates. The checkpoints below record developer verification and identify what remains open for independent review. Use the plan and JSON example for metric selection, deadlines, and limits.

| ID | Proposed requirement | Verification |
| --- | --- | --- |
| HVM-01 | Validate the versioned JSON before starting collection or SSH. Honor the selected metric groups, sampling interval, duration, paths, and rotation settings. Validate remote connection fields only when the backup is enabled. | Valid local-only and remote fixtures start in their intended modes. Unknown keys, invalid bounds, and an enabled backup with an unresolved destination are rejected before writes or network activity. |
| HVM-02 | Sample supported CPU, thermal, memory, storage, and graphics counters at monotonic deadlines. Distinguish disabled, unavailable, and failed readings. Record optional selected kernel events separately from sensor execution. | Known counter and timing fixtures produce expected units and deltas. A reset never produces a negative rate. A slow read records a missed tick without triggering a catch-up burst. Missing DRM or journal access leaves other metrics operating. |
| HVM-03 | Append complete JSON Lines records and enforce size, count, and total-byte rotation limits independently at each destination. Summarize complete records after interruption. | Confirm that a segment fits at the exact byte limit and rotates before the next record would exceed it. Both retention limits apply to the active segment. An oversized record produces an explicit error. Unrelated files survive rotation. A killed writer leaves earlier complete records readable. |
| HVM-04 | When enabled, stream a log copy over one outbound SSH session to a passive receiver. Slow or failed remote writes must leave local sampling operational. | A disposable receiver retains ordered records with source sequence numbers. A blocked, disconnected, or unwritable receiver produces an explicit local backup failure. The receiver initiates no return connection. |
| HVM-05 | When enabled, send a heartbeat over the same SSH stream on a timer independent of sensor reads. The receiver records the time of receipt. | Stall a sensor read and observe heartbeats continuing at the configured cadence. Disabled heartbeats produce zero heartbeat records. A broken stream leaves a last received record and an explicit local backup failure where the laptop can record it. |
| HVM-06 | Run as the operator and measure overhead before relying on the monitor during E16. | Compare matched runs with and without monitoring. Record collector CPU time, peak memory, bytes written, deadline misses, and inference elapsed time. Check that live R1 services and settings were untouched. |

## Components and interfaces

- **Configuration and commands.** Start with `vitals collect --config FILE` and `vitals summarize RUN_DIR [--backup BACKUP_RUN_DIR]`. Use the existing JSON example as the input contract. Resolve local relative paths from the configuration file's directory. The JSON example includes the owner-selected basement settings and leaves remote backup disabled by default. Use existing SSH authentication and host-key verification. [JSON example](host-vitals-config.example.json)
- **Collector.** Read procfs and sysfs through fixture-testable readers. Use the LBT sensor discovery and pressure parsing as reference implementations. Read per-package throttle counters without summing duplicate per-CPU copies. Label GPU frequency and DRM connector state explicitly. Capture selected kernel events with a bounded event rate. Where the operator cannot read them, an explicit JSON opt-in permits only current-boot kernel journal commands through existing passwordless sudo. The collector and backup sender retain the operator identity. [LBT sensor and CPU readers](https://github.com/joeblow42/linux-benchmark-toolkit/blob/main/lbt_g5/sustained_workloads.py#L39) · [LBT pressure reader](https://github.com/joeblow42/linux-benchmark-toolkit/blob/main/lbt_g5/core_workloads.py#L61)
- **Run writer and reader.** Use one run directory per destination and numbered UTF-8 JSON Lines segments. Use one ordered stream for samples, rate-limited events, heartbeats, and status records so the backup can correlate every record using the same sequence number. Bound event intake independently so bursts cannot crowd out samples. Give records a schema version, kind, run ID, boot ID, sequence number, UTC timestamp, monotonic offset, and type-specific payload. Preserve source fields at the basement receiver and add receive UTC. Store effective nonsecret settings in a run header and write an outcome record on graceful stop. The reader distinguishes a missing outcome record, a partial final line, and malformed interior data. Rotation applies to the active and retained segments within one run. Protect unrelated entries by rotating only segments created for that run.
- **Backup sender and receiver.** Put network I/O behind a bounded queue with connect and write deadlines. Offer locally appended records to the queue, including heartbeats generated independently of sensor reads. On timeout or queue exhaustion, close that backup stream and record the reason locally. Disabling backup restores local-only operation with the same collection command. The receiver only validates, appends, rotates, and closes on EOF or deadline. A retained heartbeat confirms receipt over SSH. A gap can reflect the sender, connection, or host and cannot establish a hardware fault.

## Implementation sequence and checkpoint

1. **Local capture.** Implement JSON validation, CPU utilization and pressure readers, timed sampling, bounded local writing, and report-only recovery. Close the scoped HVM-01 through HVM-03 checks with fixture results, including a counter reset, a rotation boundary, and a killed disposable process. Hold work on further collectors if the local format or recovery behavior remains unresolved.
2. **Remaining collectors and backup.** Add thermal, memory, I/O, and i915/DRM readings, then optional journal capture and SSH mirroring. Test HVM-04 and HVM-05 on a disposable receiver. Before real basement transfer, verify the effective SSH login, writable target, and receiver behavior against the configured destination. If backup is unreliable, run with it disabled and preserve the local evidence.
3. **HP qualification.** Measure HVM-06 with matched idle and inference comparisons. Use the plan's proposed limits of under 0.5% of one logical CPU on average and under 32 MiB resident memory as candidate thresholds. Record measurement method, interval, workload, variation, and optional feature costs. Confirm the applicable limits before treating the result as accepted.

**Independent check.** Before relying on material results, derive expectations from the configuration and fixture inputs independently of the implementation output. For example, write down which numbered segments survive each append and the forbidden deletion of a file outside the run. Record the source revision, expected and forbidden outcomes, who derived and reviewed them, what implementation evidence the reviewer saw, the challenge exercised, and the disposition. The project owner holds acceptance authority. Reviewer and executed evidence remain pending.

**Checkpoint record.** Each increment below links the input revision to the committed change, scenario, actual outcome, limitations, and next action.

## Implementation checkpoints

**Increment 1 · Local capture · December 5, 2026.** The v3.0 design at
`84498fb` was the input. This commit adds configuration validation, CPU and
pressure sampling, bounded local segments and report-only readback. Five
checks passed with `python3 -B -m unittest discover -s tests -v`. The fixtures
expect 30% busy and 10% I/O wait from hand-computed counter deltas, a fresh
baseline after reset, the expected retained sequence range after rotation,
and readable records after a disposable process kill. The fixtures also cover
invalid configuration, a partial final line and interior corruption. This is
developer verification for scoped HVM-01 through HVM-03. Independent review and
the remaining cases are open. Next action is to add the thermal, memory,
storage and graphics readers.

**Increment 2 · Host sensor readers · December 5, 2026.** Baseline `4a93f34`.
Seven tests passed. New fixture expectations include byte conversion, swap
rates of 2 and 3 pages per second with a reset, one throttle reading for two
CPUs in one package, a 47.25 °C package sensor, and a test i915 device at
`card3` with connector disappearance. A read-only HP sample returned CPU,
thermal, memory, storage, and graphics data, including i915 frequency and
eDP/HDMI connector states. This advances HVM-02. Journal capture, failure
isolation for stalled sampling, and measured overhead are pending.
Next action is the local event stream and passive SSH backup.

**Increment 3 · Journal and passive backup · December 5, 2026.** Baseline
`af42c8e`. Twelve tests passed. A stalled sensor produced continuing
heartbeats and no sample, a blocked receiver left local sample writes
operational, and a truncated stream preserved its last complete record.
The fixtures checked disabled heartbeats, SSH host-key checking options,
missing remote output, and sanitized journal categorization. Passwordless
SSH to `bodhi-basement@basement` with the existing host key passed. A real
SSH run to a disposable receiver retained eight synthetic samples and three
heartbeats with matching run ID, final acknowledged sequence, and no gaps.
The initially specified singular path `/mnt/backup` was absent at
this checkpoint. Receiver installation and use of the intended mount were
outside the disposable run. Next action was to qualify local host overhead
and resolve the destination. [Operator guide](README.md)

**Increment 4 · HP and basement qualification · December 5, 2026.**
Baseline `b089678`. The owner corrected the destination to `/mnt/backups`.
Verified the mounted ext4 directory was writable by `bodhi-basement` and
installed the receiver from `b089678` into that account's Python user site.
No services or mount settings changed. One 12-second run using the original
three-second write and acknowledgment deadline timed out after sequence 4.
The remote summary confirmed receipt through sequence 5 and the local capture
completed. A 30-second retry at that deadline completed. The example now uses
a ten-second deadline to tolerate intermittent acknowledgments while the
local writer continues independently. In a 65.16-second run, the basement
retained all 13 samples, six heartbeats, and the outcome through sequence 22.
The local final acknowledgment matched sequence 22 with zero gaps.
Monitor and SSH used 0.645% of one logical CPU and 14,720 KiB peak RSS.
The verified basement run was `/mnt/backups/5cf842797c574c0496ae4c2bc4850fc9`.

The HP-only comparison used five-second sampling with three warm, sequential
Ollama inference calls in each arm. Baseline elapsed times were 0.247, 0.250,
and 0.244 seconds. Monitored elapsed times were 0.216, 0.234, and 0.238 seconds.
Each request generated two tokens. The 75.06-second local run used 0.23 CPU
seconds (0.306% of one logical CPU) and 15,092 KiB peak RSS. It recorded 15
samples and 53,891 bytes with zero missed ticks. This short comparison met
the proposed local overhead limits. Its few short calls cannot establish an
inference speed effect or one-hour performance. The operator could not read
kernel events, which the monitor reported as unavailable. All four live R1
health endpoints returned HTTP 200 and no R1 user unit restarted during the
comparison.

All 12 development tests passed. The local and passive backup paths have
short-run operational evidence. A one-hour qualification and independent
review remain open. Use the operator guide for foreground collection during
a suitable test. Keep the JSON example opt-in for backup and heartbeat.


**Increment 5 · Opt-in kernel journal access · December 5, 2026.** Baseline
`27d6c20`. The owner requested confirmation of root access and identified
existing passwordless sudo. Only the current-boot kernel journal reader
uses noninteractive sudo when explicitly enabled in JSON. The operator
retains the collector and backup sender processes. The receiver wire
protocol and filtered event payload are unchanged. Verified current-boot
kernel read access, including i915 or DRM lines. The privileged follower
started and stopped from the unprivileged account. All 14 tests passed,
including backward-compatible configuration and exact sudo command scope.
Next action is a bounded operating run with journal access, backup, and
heartbeat enabled.

**Increment 6 · Active basement capture · December 5, 2026.** Baseline
`dcbf63c`. Started a one-hour foreground capture under a transient user
unit. The local operating JSON enables five-second samples, passive SSH
backup to `bodhi-basement@basement:/mnt/backups`, ten-second laptop
heartbeats, and the opt-in kernel journal reader. At the initial health
check the operator owned the collector and SSH client, and only the
journal reader used sudo. The run reported kernel events as available.
The passive receiver held three samples and one heartbeat with the same
run ID and no sequence gaps. All four live R1 health endpoints returned
HTTP 200. This verifies startup and initial delivery. Completion and
one-hour qualification remain pending until the final records are checked.
The operating JSON and raw runtime logs are retained on the owner hosts.
