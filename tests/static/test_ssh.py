# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

import os
import stat
import subprocess
from pathlib import Path

MODULE = Path(__file__).resolve().parents[2]

# stands in for OpenSSH: prints the known_hosts file the config names
FAKE_SSH = """#!/bin/bash
config=$2
known=$(awk '$1 == "UserKnownHostsFile" { print $2 }' "$config")
cat "$known"
"""


def _known_hosts(tmp_path: Path, env: dict[str, str]) -> list[str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    ssh = bin_dir / "ssh"
    ssh.write_text(FAKE_SSH)
    ssh.chmod(ssh.stat().st_mode | stat.S_IXUSR)
    result = subprocess.run(
        ["bash", str(MODULE / "node" / "ssh.sh"), "true"],
        env={"PATH": f"{bin_dir}:{os.environ['PATH']}", "SSH_USER": "ubuntu", **env},
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.splitlines()


def test_every_key_of_a_rotation_is_accepted(tmp_path):
    """A server replaced during a host key rotation is reached through the VIP's holder, which may still carry the
    previous key: both hops accept either."""
    keys = "ecdsa-sha2-nistp384 NEW\nssh-ed25519 OLD"
    lines = _known_hosts(
        tmp_path,
        {
            "HOST": "192.168.42.10",
            "HOST_KEY": keys,
            "BASTION": "203.0.113.4",
            "BASTION_KEY": keys,
            "BASTION_USER": "ubuntu",
        },
    )
    assert lines == [
        "192.168.42.10 ecdsa-sha2-nistp384 NEW",
        "192.168.42.10 ssh-ed25519 OLD",
        "203.0.113.4 ecdsa-sha2-nistp384 NEW",
        "203.0.113.4 ssh-ed25519 OLD",
    ]


def test_a_single_key_stays_one_line(tmp_path):
    lines = _known_hosts(
        tmp_path, {"HOST": "192.168.42.10", "HOST_KEY": "ecdsa-sha2-nistp384 NEW"}
    )
    assert lines == ["192.168.42.10 ecdsa-sha2-nistp384 NEW"]
