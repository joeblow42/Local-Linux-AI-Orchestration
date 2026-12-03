# Release 1 native installation checklist

Use this tracker with the [native-install handoff](CODEX_HANDOFF_R1_NATIVE_INSTALL.md) for the HP Laptop 17t-cn300 and `localai-home 0.1.0~r1.12`. The candidate's original `readme.txt` supplies the operator commands. The owner runs those commands and performs the interactive checks. Codex prepares the host and witnesses the run from a separate session.

For each step, record the step ID, timezone-aware timestamp, actor, result, and evidence reference in the private run log. Check a box when its step passes. Use **fail**, **blocked**, or **pending** for open outcomes and record the reason and next action. Keep device identifiers, private paths, credentials, raw traces, and operator transcripts in the private run record. This repository copy is a blank tracker.

| Run field | Value |
| --- | --- |
| Run ID and date | |
| Owner and independent observer | |
| Target and pre-/post-reboot boot IDs | |
| Private run log and evidence index reference | |
| Approved scope and owner decisions reference | |

## 1. Inventory, retire G1, and qualify storage

- [ ] **1.01** Start with read-only inventory. Confirm the actual HP execution context, Bodhi 7 HWE AMD64, active boot and root source, operator login and systemd user session, scoped sudo access, and independent Codex connectivity.
- [ ] **1.02** Map devices, mount topology, and stable identifiers. Inventory G1 package state, app and Docker roots, system and user services, containers and volumes, listeners, mount units, loop devices and backing files, APT sources and package marks.
- [ ] **1.03** Locate release inputs and existing protected recovery material. Confirm both survive G1 retirement. Keep protected copies in place and create no new G1 backup, snapshot, or image. If needed, relocate only release inputs and their instructions and verify the copied payloads against `SHA256SUMS`.
- [ ] **1.04** Compare installed packages and manual/automatic marks with the verified Bodhi HWE reference and G1 provisioning records. Classify base OS, unrelated owner software, shared dependencies, and G1-only state. Include configs, locally installed runtimes, services, containers, caches, and mounts.
- [ ] **1.05** Simulate removals and review reverse dependencies and the complete removal set. Record the verified G1-only scope and the reasons for retaining shared or unrelated state.
- [ ] **1.06** Stop G1 writers and disable activation. Retire the verified G1-only package and dependency closure, units, containers, volumes, and data within the approved scope.
- [ ] **1.07** Check open handles and nested mounts. Unmount G1 storage, remove persistent activation entries, and detach verified loop mappings. Retire the backing file after confirming it holds no active dependency, release input, or protected recovery material.
- [ ] **1.08** Record removals and retained state. Reinventory for residual release state and conflicting listeners. If the candidate guard fires, diagnose the cause and keep the guard intact.
- [ ] **1.09** Resolve root and application storage to their real block devices. Verify native ext4, ancestry, mount options, persistence, and an existing application directory writable by the operator with execution permitted.
- [ ] **1.10** Record free bytes and inodes for root/APT, Docker, temporary extraction, application storage, and evidence. Check the provisional 16 GiB application floor. Budget extraction, import, package growth, and evidence separately or cumulatively according to mount layout. Set up peak usage measurement and confirm evidence storage is persistent.

**Stop conditions.** Pause for ambiguous device identity, unclassified destructive work, risk to an existing protected recovery source, or a required change to release inputs. If storage qualification requires repartitioning, formatting, or moving protected data, record the exact device and impact before proceeding. Keep release inputs and the checkout read-only during the install run.

## 2. Verify original release media

- [ ] **2.01** Confirm private access to the original `.deb`, application tar, Qwen tar, `SHA256SUMS`, and `readme.txt` together. Match candidate identity and the handoff's 5,038,894,034-byte payload total.
- [ ] **2.02** Record the source and expected hashes using the handoff's media table. Resolve the documented extracted `localai-release-install` entry point and owner working directory.
- [ ] **2.03** Capture actual checksum results, package delta, and offline dependency resolution during the witnessed preflight in step 5.02.

## 3. Prove external offline isolation

- [ ] **3.01** Inspect kernel, cgroups, systemd, active firewall, and Docker network mode. Select demonstrable local-only controls outside the release and record rules and cleanup procedure privately.
- [ ] **3.02** Cover the owner terminal and its sudo/APT/dpkg descendants, system Docker and containerd, Bifrost, and the operator's independently started Ollama, Open WebUI, and LangGraph user units. Prearm controls for contexts created during install.
- [ ] **3.03** Verify applicable host output, forwarding, and ingress paths. If a container bridge is used, check required local routes and verify it cannot forward to LAN or internet.
- [ ] **3.04** Before owner preflight, exercise harmless probes under representative identities and paths. Verify local flows, browser access to local Open WebUI when available, and blocked LAN and internet traffic across IPv4, IPv6, TCP, UDP, and DNS.
- [ ] **3.05** Test indirect egress through local resolvers, proxies, helper services, and alternate Docker paths. Confirm Codex remains connected outside the restricted contexts and capture counters or deny events where available.
- [ ] **3.06** Verify actual policy membership and routing as services and containers start. Repeat the relevant allow and deny checks after service restart and reboot in phase 6. Withhold go-ahead or pause at the next safe point if a mandatory path cannot be demonstrated.
- [ ] **3.07** Record the online-host deviation and track physical-disconnect testing as a separate condition.

## 4. Start independent witnessing

- [ ] **4.01** Create private persistent evidence storage outside the repository and retirement footprint. Identify the run, host, boot, observer configuration, coverage limits, and artifact hashes. Save the retirement inventory separately and capture a post-cleanup, pre-preflight baseline.
- [ ] **4.02** Baseline package versions and install marks, mounts and capacity, relevant configs and units, enablement, listeners, container metadata and digests, and firewall state.
- [ ] **4.03** Baseline filesystem paths, types, ownership, modes, sizes, and applicable hashes or metadata deltas for app and staging roots, system/package config, user state, Docker storage, logs, and temporary locations.
- [ ] **4.04** Start host-side filesystem tracing. Validate reads/opens, writes, creates, renames, deletes, and ownership or permission changes with synthetic events. Verify process attribution and coverage of privileged descendants, system and user managers, containers and overlay mounts, and short-lived paths.
- [ ] **4.05** Monitor trace losses, overflow, downtime, and capacity. Keep the observer running locally across a temporary Codex disconnect. Correlate events with state diffs and record visibility gaps.
- [ ] **4.06** Prepare to follow the printed `LOCALAI_LOGS` path independently. Correlate output-only transcripts with APT/dpkg, system and user journals, Docker events, filesystem changes, storage peaks, and network decisions. Restrict raw evidence, keep credentials and keystrokes out of capture, and redact sensitive data before sharing.

## 5. Owner-run preflight, apply, and diagnostics

- [ ] **5.01** Confirm the prepared terminal, private candidate directory, native storage path, proven isolation, and validated observation coverage. Owner runs original `readme.txt` section 1 in that terminal.
- [ ] **5.02** Capture `01-preflight.log` and `01-preflight.status`. Confirm all three checksums pass, offline dependency resolution reports `OFFLINE_APT_PLAN_OK`, exit status is 0, and boot, storage, isolation, and observation gates pass before apply.
- [ ] **5.03** Owner uses the same terminal and original section 2 logged apply, handles sudo/APT prompts, and creates the first Open WebUI administrator at `http://127.0.0.1:3000`.
- [ ] **5.04** Follow `02-install.log` and `02-install.status` independently. Record APT apply, Docker import and container start, user service registration, and application readiness. Require `LOCALAI_RELEASE_READY` and exit status 0.
- [ ] **5.05** Owner runs original section 3 diagnostics before reboot on either outcome. Preserve `03-diagnostics.log`, independent state and trace, capacity peaks, and the last confirmed step.
- [ ] **5.06** If apply fails or is interrupted, log the earliest observed divergence, exact error and status, and effects. Retain staging and partial package, service, and container state. Diagnose before retrying or planning remediation. The candidate has no automatic resume or rollback. If apply succeeds, record that failure handling was not exercised in this run.

## 6. Verify operation, restart, and recovery

- [ ] **6.01** Check APT/dpkg consistency, active Docker and containerd, and running `localai-release1-bifrost`. Check active and documented enablement state for `localai-r1-ollama.service`, `localai-r1-webui.service`, and `localai-r1-langgraph.service`.
- [ ] **6.02** Verify loopback binds and effective policy for Open WebUI 3000, LangGraph 8010, Bifrost 8080, and Ollama 11434. Record Ollama 0.40.13, pinned `qwen3:4b-instruct-2507-q4_K_M`, and Built-in Tools disabled for the 4,096-token context.
- [ ] **6.03** Owner signs in and verifies direct Qwen chat. In a separate Local AI Delegated chat, verify the final response appears in the original conversation and correlate the delegated stages through the stack.
- [ ] **6.04** Preserve initial evidence. Verify service and container restart, including Bifrost's `unless-stopped` policy. Recheck isolation under the restarted identities and paths.
- [ ] **6.05** Coordinate reboot with the owner. Record the boot ID, reconnect Codex, verify persistent native ext4 mounts and startup after operator login, repeat functional and isolation checks, and save separate post-reboot diagnostics.
- [ ] **6.06** In a separately approved recovery scope, confirm the existing protected source and destination before restoring. Record the procedure, restored state, direct and delegated checks, and applicable restart results. Preserve the working deployment and checkpoint. If unavailable, record the blocker and leave restore open.
- [ ] **6.07** Exercise interruption handling only in an approved separate test context. Record the applicable result and evidence or leave it pending.

## 7. Close the evidence record

- [ ] **7.01** Index evidence by phase. Include artifact hashes, host and boot identifiers, cleanup and storage findings, installer status and transcript references, package/service/container and filesystem deltas, isolation probes and deny results, and owner test results.
- [ ] **7.02** Link the private run log to the independent trace and coverage gaps. Record any reproducible failure and its next action.
- [ ] **7.03** Assign each outcome below a result and evidence reference. Keep native results tied to the applicable run. Record the online-host deviation and obtain owner disposition against the approved FAT cases and required restore evidence.

| Outcome | Result | Evidence reference | Blocker or next action |
| --- | --- | --- | --- |
| Native installation | Pending | | |
| R1 local-only enforcement | Pending | | |
| Physical-disconnect condition | Pending | | |
| Direct Qwen chat | Pending | | |
| Delegated chat | Pending | | |
| Service and container restart | Pending | | |
| Post-reboot operation and isolation | Pending | | |
| Interruption handling | Pending | | |
| Independent restore | Pending | | |
| Formal FAT disposition | Pending | | |

## Private run log template

| Step | Timestamp and timezone | Actor | Result | Evidence reference | Finding or next action |
| --- | --- | --- | --- | --- | --- |
| | | | | | |
