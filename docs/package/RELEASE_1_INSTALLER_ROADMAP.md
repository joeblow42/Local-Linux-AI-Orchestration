# Local AI Release 1 installer and acceptance roadmap

> Historical planning record. For the owner’s later native-install decisions, see the [R1 native install handoff](CODEX_HANDOFF_R1_NATIVE_INSTALL.md).

**Status:** Planning baseline for the next implementation work, 2026-11-28 (America/Denver). G1 is operational. The fresh-host installer and formal first-article test (FAT) are open.

## Scope and decisions

- Target Bodhi Linux 7 (Ubuntu 22.04 base), AMD64, on the HP Bodhi laptop. Use a clean Bodhi boot environment on that laptop and preserve the working G1 installation for rollback. Update the controlled FAT record to replace the earlier separate-computer instruction before formal testing. The operator still needs to select the clean boot medium and test storage. If only an existing-base reinstall is possible, record exactly which prerequisites it reused and obtain owner disposition for any unmet clean-base criteria.
- Deliver a small project Debian package, one application **tar**, and one separate pinned Qwen model archive. The application tar includes offline OS prerequisites and application dependencies. Retain tar as the application delivery format. Reuse the verified Qwen archive across application updates. A registry pull during installation would require network access and is outside the offline FAT path.
- Provide one documented offline installation command. The operator selects application storage and establishes the first Open WebUI administrator credentials. Use the supported setup interface, validated against the pinned Open WebUI version, to handle account setup and delegated Pipe registration. Document any necessary operator interaction.
- Keep both Release 1 paths usable. Direct chat uses Open WebUI → Bifrost OSS → Ollama. Delegation uses Open WebUI → independent LangGraph supervisor → Bifrost OSS → Ollama. Cover a user-triggered multistep workflow with specialist roles, observable status, durable checkpoints, cancellation, recovery, and automatic delivery to the originating conversation.
- Use local Ollama inference for Release 1 with no hosted fallback or external telemetry. Retain extension points for Release 2 providers, model identifiers, separate external credentials, and policy. Live OpenAI and Anthropic integration belongs to Release 2. Persistent autonomous operation belongs to Release 3.
- Maintain access-controlled offline backup and independent restore verification. Backup encryption is deferred for Release 1. Preserve G1’s sudo-only Docker administration. Rootless Docker on the clean target is an evaluation item. Resolve deployment mode based on clean-target compatibility and owner direction before freezing the host dependency set.

## Verified starting point

| Area | Evidence and limit |
| --- | --- |
| Project package | G1 candidate `localai-home_0.1.0~g1.5_all.deb` is installed and passed package readback. SHA-256 is `6e47c4bd10dfdfa497abde104c8e1ff3debdc0f510f6b9e1e91389fa97f72c0a`. It installs project code and offline Python staging and relies on existing G1 service configuration for live activation. |
| Current private transport | `localai-g1-private-dependencies.tar` is 4,965,447,680 bytes. Recorded SHA-256 is `db384cde5a107740d3f8dc0cdfb7e87f1e6e0f84cd3480b20e09d87b37c9d413`. Preliminary rehearsal verified 304 payloads, rejected the wrong transport digest, and built both environments offline from 283 locked wheels. This transport includes Qwen and assumes the existing host Docker base. Its digest is pinned in the current staging code. Splitting it requires a compatible new package and manifest. |
| Model | Use Ollama `qwen3:4b-instruct-2507-q4_K_M`, registry manifest SHA-256 `0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0`. Fresh download is about 2.5 GB (2.33 GiB). The weights are 2,497,280,480 bytes. Use the verified Ollama manifest and complete blob closure. Record the separate archive's own hash and size at packaging. Excluding the model removes about 2.5 GB from the historical transport before adding host dependencies. |
| G1 behavior | Packaged activation worked. The owner exercised both browser journeys, and the saved delegated reply independently matched the supervisor result. Authentication and offline configuration checks were recorded. G1 evidence supports implementation and rehearsal. |
| Recovery | The private three-component backup verified 14 manifest entries and five SQLite snapshots and supported isolated authenticated readback. The isolated startup reused installed prerequisites and did not repeat inference. Clean-target restore and backend outage and live egress evidence remain open. |
| Acceptance | The candidate trace has 104 R1 rows: 18 engineering witnesses, 59 partial, 9 pending applicability or retirement, and 18 open. The 19 interface and 26 original FAT case identities and approved 104/17/15 release allocation remain traceable. All 26 formal case statuses were recorded as NOT_RUN. Controlled G-R/G-A and test criteria review, independent FAT review, and owner acceptance are open. |

See the [Codex handoff](RELEASE_1_CODEX_HANDOFF.md) for pinned project references.

## Work sequence and exit criteria

### 1. Inventory and prepare artifacts

**Lead:** Codex on the HP. **Existing work:** RP-05 prerequisite preparation and RP-13 packaging.

1. Identify the proposed clean Bodhi image and boot medium. Record architecture, OS and image identity, base package versions, available bytes and inodes, application filesystem behavior, and ports. Keep the working G1 disk and data outside the clean install target. Before any test requiring reboot or service interruption, coordinate with the owner.
2. Resolve the exact missing Debian package dependency closure against that clean baseline with the selected Docker mode. Pin compatible packages and create the offline APT source and metadata. Record the acquisition sources, versions, hashes, license notices, and total download size before acquiring large files. Reuse verified inputs where possible and schedule authorized downloads around the data allowance.
3. Retain the pinned Bifrost image, Ollama runtime, Python runtime and locked wheels in the application tar. Extract or reuse the verified Qwen archive as a distinct artifact. Generate deterministic inventories and record checksums, byte counts, architecture, provenance, and permitted distribution for all three artifacts. Keep private binaries and secret-bearing evidence out of the public repo.
4. Verify the clean-baseline APT dependency solution using only the offline source, check archive contents and model closure, and verify version pairing with the candidate package. Measure peak storage in rehearsal as it becomes possible. The earlier G1 application mount showed 8.5 GiB free and the old stager requires at least 5 GiB for Python staging alone. Include archives, unpacking, images, model, state, rollback and separate restore in the new estimate.

**Exit:** Clean-target inventory, dependency and license manifests, tested offline APT resolution, and three candidate artifacts or an exact blocker for each pending item.

### 2. Implement the offline preflight and installer entry point

**Lead:** Codex. **Review:** ChatGPT before provisioning.

- Use one entry point to coordinate APT, package installation, and application setup. Define how to start on a machine without the project package. Keep host orchestration, multi-gigabyte staging, and operator interaction in explicit installer steps that can be resumed safely.
- Validate Bodhi 7 and AMD64, host package-manager state, the supported Docker mode, artifact readability, checksums and version pairing, offline APT dependency closure, target ownership and executable storage, peak free bytes and inodes, and required loopback ports. Detect existing installations and stop before replacing them.
- Test missing, wrong, or unreadable artifacts, wrong target, insufficient space, busy ports, and existing state. Record evidence that these failures stop the installer before it changes the host. Exercise the entry point using the actual three-artifact layout.
- Review the artifact boundary, retry and rollback behavior, and same-laptop FAT plan against current requirements and interface evidence before proceeding to clean-host provisioning.

**Exit:** One documented command with a verified read-only preflight, tested failure paths, and reviewed candidate provisioning and FAT criteria.

### 3. Automate provisioning and rehearse

**Lead:** Codex. **Existing work:** RP-05, RP-09, RP-11 through RP-14.

- Install approved host packages from offline APT and import the pinned Bifrost image without a pull. Install Ollama and import the verified Qwen model from its separate archive. Confirm the manifest digest, availability, and selected model identity.
- Build both Python environments from hash-locked local wheels. Create new service units and protected data and credential locations, verify mount guards and loopback bindings, and start dependencies in order. Configure the Bifrost route and virtual key, Open WebUI connection and operator account, LangGraph supervisor, and delegated Pipe. Verify offline and telemetry settings.
- Give each stage a completion check and a clear failure message. Inject an interruption during rehearsal and verify safe retry without changing established credentials or duplicating registrations. Final readiness must exercise the real direct and delegated paths.
- Verify and rehearse G1 rollback before any session affecting it. Retain a verified backup and the current artifacts outside the application mount. Capture unit overrides, mount setup, Docker and Ollama configuration, and prior runtime paths needed for a full rollback. Record how to return to G1 after the test. Check for shared Docker and Ollama consumers before changing dependencies.

**Exit:** Reproducible offline clean-target rehearsal, reviewed installation instructions, known storage high-water marks, and independently readable backup evidence.

### 4. FAT and release acceptance on the HP

**Lead:** Owner and Codex on the HP. **Review:** Independent evidence review after execution.

1. Confirm and record the revised HP clean-boot method and approved G-R/G-A and FAT criteria. Identify the exact candidate artifact hashes and the clean starting baseline. Keep the host offline during install and the relevant operation checks while preserving loopback access.
2. The owner initiates the documented installation from the three release artifacts. Capture dependency resolution and installation, model identity, process ownership and readiness. The owner exercises fresh direct chat and delegated task delivery. Verify chat save and readback, task status and durable checkpoint recovery, cancellation and result delivery to the original conversation.
3. Run the approved failure and recovery cases, including backend outage and recovery, applicable authorization and mount-guard checks, and live egress evidence. Map each result to the approved FAT case and record failures or blocked coverage explicitly.
4. Run restore as a separate test from a verified, access-controlled checkpoint copy. Verify restored WebUI conversation, LangGraph task and checkpoint state, Bifrost route, local model inference, and service restart as required by the approved criteria.
5. Review outcome and evidence independently. Record owner acceptance after unresolved blockers and any approved dispositions are captured. Deliver the tested Debian package, application tar, model archive, verified manifests, install and recovery guide, and accepted FAT evidence.

**Exit:** Approved FAT evidence and owner acceptance against the exact delivered artifacts.

## Working agreement

Codex owns implementation, packaging, on-host diagnostics, and evidence capture in the project repository. ChatGPT reviews the proposed installer and FAT design before provisioning and reviews the evidence before acceptance. The owner controls boot medium, downtime, disruptive host changes, and final acceptance. The four increments consolidate remaining work under the existing approved 42-increment dispositions. Preserve requirement, interface, and test identities and distinguish engineering evidence from formal acceptance.
