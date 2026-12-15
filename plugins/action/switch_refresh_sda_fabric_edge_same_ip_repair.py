# Copyright (c) 2026 Cisco Systems
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""Prepare a separate local snapshot for the same-IP role's serial corrections."""

import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory

import yaml
from ansible.errors import AnsibleFilterError
from ansible.plugins.action import ActionBase

from ansible_collections.cisco.catalystcenter.plugins.filter.switch_refresh_sda_fabric_edge_same_ip import (
    edge_same_ip_manifest,
    edge_same_ip_repair_manifests,
)


RECEIPT = ".serial-corrections.json"


def _directory(value, label, required=True):
    path = Path(value)
    if not path.is_absolute() or path.is_symlink():
        raise ValueError(f"{label} must be an absolute directory path without a symlink at its destination")
    resolved = path.resolve()
    if resolved == Path(resolved.anchor) or ((required or resolved.exists()) and not resolved.is_dir()):
        raise ValueError(f"{label} must be a snapshot directory")
    return resolved


def _read_json(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"snapshot file must be a regular file at {path}")
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def _read_manifest(root, name):
    batch_dir = _directory(root / name, f"snapshot directory for batch {name}")
    return _read_json(batch_dir / "manifest.json")


def _write_file(path, contents):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as output:
        output.write(contents)


def _publish_snapshot(destination, manifests, receipt):
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".same-ip-repair-", dir=destination.parent) as staging_dir:
        staging = Path(staging_dir) / "snapshot"
        staging.mkdir(mode=0o700)
        for name, manifest in manifests.items():
            batch_dir = staging / name
            batch_dir.mkdir(mode=0o700)
            native_manifest = json.loads(json.dumps(manifest))
            exports = dict(native_manifest["payloads"])
            if native_manifest.get("onboarding", {}).get("method") == "lan_automation":
                exports["lan_automation"] = native_manifest["onboarding"]["config"]
            for component, payload in exports.items():
                _write_file(batch_dir / f"{component}.yml", yaml.safe_dump({"config": payload}))
            _write_file(batch_dir / "manifest.json", json.dumps(native_manifest, indent=2, sort_keys=True) + "\n")
        _write_file(staging / RECEIPT, json.dumps(receipt, indent=2, sort_keys=True) + "\n")
        if destination.exists() or destination.is_symlink():
            raise ValueError("The recovery directory was created concurrently. Retry with the same inputs.")
        staging.rename(destination)


class ActionModule(ActionBase):
    """Internal action invoked while the source snapshot is locked by the role."""

    def run(self, tmp=None, task_vars=None):
        result = super().run(tmp, task_vars)
        try:
            result.update(self._repair(**self._task.args))
        except (AnsibleFilterError, OSError, ValueError) as error:
            result.update(failed=True, repair_error=str(error))
        return result

    @staticmethod
    def _repair(source, destination, batches, plans, corrections, controller, swim_enabled):
        source = _directory(source, "original snapshot directory")
        destination = _directory(destination, "recovery snapshot directory", required=False)
        if source == destination or source in destination.parents or destination in source.parents:
            raise ValueError("the original and recovery snapshot directories must be separate and must not contain one another")

        originals = {plan["name"]: _read_manifest(source, plan["name"]) for plan in plans}
        repaired, targets = edge_same_ip_repair_manifests(batches, plans, corrections, originals, controller, swim_enabled)
        receipt = {
            "source": str(source),
            "batches": {
                name: {"source_checksum": original["capture_checksum"], "source_stage": original["stage"],
                       "repaired_checksum": repaired[name]["capture_checksum"]}
                for name, original in originals.items()
            },
        }
        if destination.exists():
            if not (destination / RECEIPT).is_file() or _read_json(destination / RECEIPT) != receipt:
                raise ValueError("The recovery directory already exists for a different correction. Use a new path.")
            for plan in plans:
                name = plan["name"]
                current = edge_same_ip_manifest(_read_manifest(destination, name), plan, controller)
                if (current["capture_checksum"] != repaired[name]["capture_checksum"]
                        or current["stage_index"] < repaired[name]["stage_index"]):
                    raise ValueError(f"recovery snapshot for batch {name} no longer matches its capture or checkpoint")
            changed = False
        else:
            _publish_snapshot(destination, repaired, receipt)
            changed = True
        return {"changed": changed, "snapshot_dir": str(destination), "targets": targets}
