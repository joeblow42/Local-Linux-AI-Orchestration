# Release 1 migration to operator-owned Docker

The owner directs that the root-only Docker deployment be retired and replaced with Docker running under the operator account. Evaluate the rootless Docker daemon as the implementation. Keep the migration separate from E15 and retain the working deployment until cutover is authorized.

1. Inventory the system Docker consumers and socket activation, the R1 launcher and its Docker context, the pinned Bifrost image and bind mount, and the current Docker and containerd dependencies.
2. Set up a rehearsal using the operator's Docker context, user service, socket, and separate data directory. Verify how the candidate's image lookup and loopback connection to Ollama behave in rootless networking. Exercise the pinned image, writable gateway data, expected loopback listeners and user-service startup after reboot.
3. Verify the migration against direct and delegated chat, persistence, and restart. Record rollback steps and demonstrate them in rehearsal.
4. Obtain cutover authorization. Preserve the existing configuration and data for rollback. Retire the system Docker service and socket after confirming the operator daemon works and any other Docker consumers have been accounted for.

This proposal changes documentation only. Installation, service retirement, and cutover require a later execution change.
