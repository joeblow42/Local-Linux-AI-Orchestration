# Host Vitals Monitor

Use the monitor from the LocalAI repository on Linux with Python 3.10 or newer. Start with a copy of the [example configuration](host-vitals-config.example.json) in your results workspace and keep `remote_backup.enabled` false for local capture. Relative local output paths resolve from the configuration file's directory.

```sh
./vitals collect --config /path/to/host-vitals-config.json
./vitals summarize /path/to/results/RUN_ID
./vitals summarize /path/to/results/RUN_ID --backup /path/to/backup/RUN_ID
```

Collection prints the run directory. Ctrl+C requests a graceful stop. The summary reads complete records after interruptions and reports any partial final record. It also reports whether the header is still retained after rotation and the last sequence the receiver acknowledged. A successful final remote acknowledgment means the receiver synced the retained files. While a run is active, individual acknowledgments indicate an append and may precede a durable sync.

The source groups use local procfs and sysfs. The monitor can use journal access already granted to the operator. On a host with passwordless sudo, set `host.kernel_journal_via_sudo` to true to run only the kernel journal reader through `sudo -n`. The monitor and SSH sender continue as the operator. The default is false, and the run records whether kernel events are readable. Only selected event categories and timestamps go into the log. Samples record GPU frequency and connector state. They cannot inspect the pixels on a display or identify a faulty panel.

## Passive SSH Backup

Before enabling backup, ensure the same `host_vitals` package is importable by `python3 -B -m host_vitals receive` in a noninteractive SSH session on the receiver. Use an operator-owned installation, such as the receiving account's Python user site. The launcher uses the existing SSH alias and authentication with strict host-key checking, and the destination directory must exist and allow the receiving account to create a run subdirectory. Keep the basement receiver passive. The monitored laptop initiates the session and optional heartbeats.

The example points to `bodhi-basement@basement` and `/mnt/backups`. In an operating copy of the JSON, set `remote_backup.enabled` and `remote_backup.heartbeat.enabled` to true to use both features. The default heartbeat interval is ten seconds. A disposable SSH receiver passed with synthetic data during development. The configuration retains separate local and remote rotation limits.

## Development

```sh
python3 -B -m unittest discover -s tests -v
```

The [software design and checkpoints](HOST_VITALS_SOFTWARE_DESIGN.md) track verified scope and remaining checks.
