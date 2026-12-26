# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

"""On a stock image, no ext4 filesystem of the node keeps ext4's defaults, which lose data since Linux 7.0: the image's own,
the rke2 volume, the pods' volumes."""

import pytest
import yaml

from nodes import rke2_start, runcmd, runcmd_index, write_files


@pytest.fixture(params=["server-bootstrap", "server-join", "agent", "agent-gpu"])
def rendered(renders, request) -> str:
    return renders[request.param]["rendered"]


def test_the_images_filesystems_have_it_before_anything_else(rendered):
    first = yaml.safe_load(rendered)["bootcmd"][0]
    assert "remount,dioread_lock" in first
    assert first.endswith("|| exit 1")


def test_the_rke2_volume_is_mounted_with_it(rendered):
    mount = write_files(rendered)["/etc/systemd/system/mnt.mount"]
    assert "Options=defaults,dioread_lock\n" in mount


def test_the_pods_volumes_are_watched_before_rke2_starts(rendered):
    files, commands = write_files(rendered), runcmd(rendered)
    unit = files["/etc/systemd/system/ext4-volumes.service"]
    assert "ExecStart=/usr/local/bin/ext4-volumes\n" in unit
    assert files["/usr/local/bin/ext4-volumes"].startswith("#!/bin/sh\n")
    watched = runcmd_index(commands, "enable --now ext4-volumes.service")
    assert watched < rke2_start(commands)
