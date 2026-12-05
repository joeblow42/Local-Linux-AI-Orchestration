"""Validate the versioned configuration before opening any output."""
from dataclasses import dataclass
import json
import math
from pathlib import Path
import re

GROUPS = frozenset(("cpu", "thermal", "memory", "storage", "graphics", "kernel_events"))


def fields(value, names, label):
    if not isinstance(value, dict) or value.keys() != set(names.split()):
        raise ValueError(f"{label} must contain exactly: {names}")
    return value


def positive(value, label, *, integer=False):
    if type(value) not in ((int,) if integer else (int, float)) or not value > 0:
        raise ValueError(f"{label} must be positive")
    if not integer and (value > 2**31 or not math.isfinite(value)):
        raise ValueError(f"{label} exceeds the supported timer range")
    return value


def boolean(value, label):
    if type(value) is not bool:
        raise ValueError(f"{label} must be a Boolean")
    return value


def string(value, label):
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        raise ValueError(f"{label} must be a nonempty string without control characters")
    return value


@dataclass(frozen=True)
class Rotation:
    max_segment_bytes: int
    max_segments: int
    max_total_bytes: int

    @classmethod
    def parse(cls, value):
        fields(value, "max_segment_bytes max_segments max_total_bytes", "rotation")
        for key, number in value.items():
            positive(number, key, integer=True)
        if value["max_segment_bytes"] > value["max_total_bytes"]:
            raise ValueError("Segment byte limit exceeds the total byte limit")
        return cls(**value)


@dataclass(frozen=True)
class Backup:
    host: str
    username: str | None
    port: int | None
    connect_timeout: float
    write_timeout: float
    output: Path
    sync_interval: float
    rotation: Rotation
    heartbeat_interval: float | None


@dataclass(frozen=True)
class Config:
    label: str
    groups: tuple[str, ...]
    interval: float
    duration: float
    output: Path
    sync_interval: float
    rotation: Rotation
    backup: Backup | None
    kernel_journal_via_sudo: bool = False


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def parse_backup(value):
    fields(value, "enabled ssh output_directory sync_interval_seconds rotation heartbeat", "remote_backup")
    ssh = fields(value["ssh"], "host username port connect_timeout_seconds write_timeout_seconds", "ssh")
    heartbeat = fields(value["heartbeat"], "enabled interval_seconds", "heartbeat")
    beat = positive(heartbeat["interval_seconds"], "heartbeat interval")
    beat_enabled = boolean(heartbeat["enabled"], "heartbeat enabled")
    sync = positive(value["sync_interval_seconds"], "backup sync interval")
    rotation = Rotation.parse(value["rotation"])
    connect = positive(ssh["connect_timeout_seconds"], "connect timeout")
    write = positive(ssh["write_timeout_seconds"], "write timeout")
    if not boolean(value["enabled"], "backup enabled"):
        return None
    host = string(ssh["host"], "SSH host")
    user = ssh["username"]
    port = ssh["port"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]*", host):
        raise ValueError("Invalid SSH host or alias")
    if user is not None and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", string(user, "SSH username")):
        raise ValueError("Invalid SSH username")
    if port is not None and positive(port, "SSH port", integer=True) > 65535:
        raise ValueError("SSH port exceeds 65535")
    output = Path(string(value["output_directory"], "backup output"))
    if not output.is_absolute():
        raise ValueError("Backup output must be an absolute path")
    return Backup(host, user, port, connect, write, output, sync, rotation, beat if beat_enabled else None)


def load(path):
    with path.open(encoding="utf-8") as f:
        value = json.load(f, object_pairs_hook=unique_keys)
    fields(value, "schema_version host collection remote_backup", "configuration")
    if value["schema_version"] != "1.0":
        raise ValueError("Unsupported configuration version")
    host = value["host"]
    if isinstance(host, dict) and "kernel_journal_via_sudo" not in host:
        host = {**host, "kernel_journal_via_sudo": False}
    fields(host, "label metric_groups kernel_journal_via_sudo", "host")
    groups = host["metric_groups"]
    if (not isinstance(groups, list) or any(not isinstance(g, str) or g not in GROUPS for g in groups)
            or len(set(groups)) != len(groups)):
        raise ValueError("Expected a list of distinct supported metric groups")
    c = fields(value["collection"],
               "interval_seconds duration_seconds output_directory sync_interval_seconds rotation",
               "collection")
    output = (path.absolute().parent / string(c["output_directory"], "output directory")).resolve()
    return Config(string(host["label"], "host label"), tuple(groups),
                  positive(c["interval_seconds"], "sample interval"),
                  positive(c["duration_seconds"], "duration"), output,
                  positive(c["sync_interval_seconds"], "sync interval"),
                  Rotation.parse(c["rotation"]), parse_backup(value["remote_backup"]),
                  boolean(host["kernel_journal_via_sudo"], "kernel journal via sudo"))
