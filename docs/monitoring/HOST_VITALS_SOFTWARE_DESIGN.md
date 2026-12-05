# Host Vitals Monitor Software Development and Design

**Design checkpoint · December 5, 2026 · Implementation and verification pending**

## Purpose and authority

Capture enough evidence to investigate freezes and display corruption during LocalAI tests on the Bodhi Linux 7 HP laptop. Use a low-overhead, foreground Python 3.10+ tool with bounded logs that can be read after an interrupted run. The engineering plan explains the measurements and operating context. This specification defines the first implementation boundary, behavior, and verification. Use this document as the single work and verification record for the first increment. [Engineering plan](HOST_VITALS_MONITOR_ENGINEERING_PLAN.txt)

On December 5 the owner directed that the v3.0 Standard and Guide lead this work until revised. Both references are pinned to Git commit `006138630c20b9ceb6fd20da6b0d0d537ea5ec51`. Apply Standard §18.4 and Guide §§13.2 and 14.3 to keep requirements, design, and verification together in this record. [Governance Standard v3.0](https://github.com/joeblow42/Local-Linux-AI-Orchestration/blob/006138630c20b9ceb6fd20da6b0d0d537ea5ec51/docs/governance/AI_Assisted_Software_Engineering_Governance_Standard_v3_0_DRAFT.odt) · [Roadmap Guide v3.0](https://github.com/joeblow42/Local-Linux-AI-Orchestration/blob/006138630c20b9ceb6fd20da6b0d0d537ea5ec51/docs/governance/Software_Development_Roadmap_Planning_and_Execution_Guide_v3_0_DRAFT.odt)

The owner agreed to JSON configuration, separate rotation at each destination, a passive basement receiver, and an optional laptop-sent heartbeat. The outbound log transfer changes the data flow, so apply the Standard's **material-change** controls to that part of the design. Start with a local-only, operator-run increment on Bodhi 7. The material boundary is the first transmission of real logs to the configured basement endpoint. The owner selected `bodhi-basement@basement` and `/mnt/backup` and reported passwordless access through `ssh basement`. Use a disposable receiver to qualify the protocol before sending real logs. LBT integration and R1 FAT remain separate decisions.

## Requirements and verification

These clauses translate the current plan into proposed implementation and test predicates. Every case below is **NOT RUN**. The plan and checked-in JSON example provide the source for metric selection, deadlines, and configured limits.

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
- **Collector.** Read procfs and sysfs through fixture-testable readers. Use the LBT sensor discovery and pressure parsing as reference implementations. Read per-package throttle counters without summing duplicate per-CPU copies. Label GPU frequency and DRM connector state explicitly. Capture selected kernel events in a later increment with a bounded event rate. [LBT sensor and CPU readers](https://github.com/joeblow42/linux-benchmark-toolkit/blob/main/lbt_g5/sustained_workloads.py#L39) · [LBT pressure reader](https://github.com/joeblow42/linux-benchmark-toolkit/blob/main/lbt_g5/core_workloads.py#L61)
- **Run writer and reader.** Use one run directory per destination and numbered UTF-8 JSON Lines segments. Use one ordered stream for samples, rate-limited events, heartbeats, and status records so the backup can correlate every record using the same sequence number. Bound event intake independently so bursts cannot crowd out samples. Give records a schema version, kind, run ID, boot ID, sequence number, UTC timestamp, monotonic offset, and type-specific payload. Preserve source fields at the basement receiver and add receive UTC. Store effective nonsecret settings in a run header and write an outcome record on graceful stop. The reader distinguishes a missing outcome record, a partial final line, and malformed interior data. Rotation applies to the active and retained segments within one run. Protect unrelated entries by rotating only segments created for that run.
- **Backup sender and receiver.** Put network I/O behind a bounded queue with connect and write deadlines. Offer locally appended records to the queue, including heartbeats generated independently of sensor reads. On timeout or queue exhaustion, close that backup stream and record the reason locally. Disabling backup restores local-only operation with the same collection command. The receiver only validates, appends, rotates, and closes on EOF or deadline. A retained heartbeat confirms receipt over SSH. A gap can reflect the sender, connection, or host and cannot establish a hardware fault.

## Implementation sequence and checkpoint

1. **Local capture.** Implement JSON validation, CPU utilization and pressure readers, timed sampling, bounded local writing, and report-only recovery. Close the scoped HVM-01 through HVM-03 checks with fixture results, including a counter reset, a rotation boundary, and a killed disposable process. Hold work on further collectors if the local format or recovery behavior remains unresolved.
2. **Remaining collectors and backup.** Add thermal, memory, I/O, and i915/DRM readings, then optional journal capture and SSH mirroring. Test HVM-04 and HVM-05 on a disposable receiver. Before real basement transfer, verify the effective SSH login, writable target, and receiver behavior against the configured destination. If backup is unreliable, run with it disabled and preserve the local evidence.
3. **HP qualification.** Measure HVM-06 with matched idle and inference comparisons. Use the plan's proposed limits of under 0.5% of one logical CPU on average and under 32 MiB resident memory as candidate thresholds. Record measurement method, interval, workload, variation, and optional feature costs. Confirm the applicable limits before treating the result as accepted.

**Independent check.** Before relying on material results, derive expectations from the configuration and fixture inputs independently of the implementation output. For example, write down which numbered segments survive each append and the forbidden deletion of a file outside the run. Record the source revision, expected and forbidden outcomes, who derived and reviewed them, what implementation evidence the reviewer saw, the challenge exercised, and the disposition. The project owner holds acceptance authority. Reviewer and executed evidence remain pending.

**Next safe action.** Begin the local-only increment on this branch. At its checkpoint, update this record with the exact implementation revision, fixture and result links, actual case outcomes, defects, and the next safe action. Basement connection and path verification belong to the later backup increment.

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
The configured `/mnt/backup` is absent on the basement host. Durable
receiver installation and operational backup were outside that disposable
run. Leave production backup disabled. Next action is measured local host
qualification. [Operator guide](README.md)
