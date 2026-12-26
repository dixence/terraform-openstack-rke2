# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

"""A prebuilt image already carries the packages and mounts ext4 with dioread_lock: its nodes drop both parts of the
user_data, and only those."""

import pytest
import yaml

PACKAGE_KEYS = {
    "package_update",
    "package_upgrade",
    "package_reboot_if_required",
    "packages",
}


def _without_ext4(user_data: dict) -> dict:
    kept = {
        section: [e for e in user_data[section] if "ext4-volumes" not in str(e)]
        for section in ("write_files", "runcmd")
    }
    kept["bootcmd"] = [c for c in user_data["bootcmd"] if "dioread_lock" not in c]
    for file in kept["write_files"]:
        if file["path"] == "/etc/systemd/system/mnt.mount":
            file["content"] = file["content"].replace(",dioread_lock", "")
    return {**user_data, **kept}


@pytest.mark.parametrize(
    "stock, prebuilt",
    [("server-bootstrap", "server-prebuilt"), ("agent", "agent-prebuilt")],
)
def test_prebuilt_only_drops_the_packages_and_ext4_parts(renders, stock, prebuilt):
    full = yaml.safe_load(renders[stock]["rendered"])
    launch = yaml.safe_load(renders[prebuilt]["rendered"])
    assert PACKAGE_KEYS <= full.keys()
    assert not PACKAGE_KEYS & launch.keys()
    assert "dioread_lock" not in renders[prebuilt]["rendered"]
    # each render makes its own host key
    dropped = PACKAGE_KEYS | {"ssh_keys"}
    assert {k: v for k, v in _without_ext4(full).items() if k not in dropped} == {
        k: v for k, v in launch.items() if k != "ssh_keys"
    }
