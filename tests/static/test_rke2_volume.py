# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

"""The disk a node takes for its rke2 volume: never by the name the kernel gave it, which changes from one boot to the
next, and never a disk that holds anything."""

import pytest
import yaml

VOLUME = "/dev/disk/rke2-volume"
# the disks as files: lsblk lists them as the kernel would, in the order given, and blkid really reads them
NODE = """
mkdir -p /dev/disk/by-label /disks
printf '#!/bin/sh\\n' > /usr/local/bin/udevadm
printf '#!/bin/sh\\ncat /disks/list\\n' > /usr/local/bin/lsblk
chmod +x /usr/local/bin/udevadm /usr/local/bin/lsblk
touch /disks/list
disk() {{ truncate -s "$2" "/disks/$1"; echo "/disks/$1 $(stat -c %s "/disks/$1") $3" >> /disks/list; }}
holding() {{ mkswap -q "/disks/$1"; }}
{disks}
sh /bootcmd/rke2-volume || echo "exit $?"
readlink {volume} || echo none
"""


def _found(tools, tmp_path, rendered, disks) -> list[str]:
    """What bootcmd says on a node with these disks, then the disk it leaves to fs_setup, or none."""
    [step] = [c for c in yaml.safe_load(rendered)["bootcmd"] if VOLUME in c]
    (tmp_path / "rke2-volume").write_text(step)
    script = NODE.format(disks=disks, volume=VOLUME)
    return tools(script, {tmp_path: "/bootcmd"}).stdout.splitlines()


@pytest.mark.parametrize(
    "disks",
    [
        "disk sda 10G disk; holding sda; disk sdb 10G disk",
        "disk sda 10G disk; disk sdb 10G disk; holding sdb",
    ],
    ids=["boot disk first", "boot disk second"],
)
def test_the_blank_disk_is_the_volume_whatever_its_name(
    renders, tools, tmp_path, disks
):
    """The boot disk may be as large as the volume."""
    blank = "/disks/sda" if "holding sdb" in disks else "/disks/sdb"
    found = _found(tools, tmp_path, renders["agent"]["rendered"], disks)
    assert found == [blank]


def test_other_disks_are_passed_over(renders, tools, tmp_path):
    """A flavor's local disk of another size, a CD drive; an encrypted volume is short of its size."""
    disks = "disk nvme0n1 400G disk; disk sr0 10G rom; disk sda 10720641024 disk"
    found = _found(tools, tmp_path, renders["agent"]["rendered"], disks)
    assert found == ["/disks/sda"]


def test_a_volume_that_has_its_label_is_taken_as_it_is(renders, tools, tmp_path):
    """A single server rebuilt on its volume, another blank disk beside it."""
    disks = (
        "disk sda 10G disk; disk sdb 20G disk; holding sdb;"
        "ln -s /disks/sdb /dev/disk/by-label/rke2_data"
    )
    found = _found(tools, tmp_path, renders["server-bootstrap"]["rendered"], disks)
    assert found == ["/disks/sdb"]


@pytest.mark.parametrize(
    "disks",
    [
        "disk sda 10G disk; holding sda; disk sdb 10G disk; holding sdb",
        "disk sda 10G disk; disk sdb 10G disk",
    ],
    ids=["none blank", "two blank"],
)
def test_without_one_candidate_the_node_stops_and_says_so(
    renders, tools, tmp_path, disks
):
    found = _found(tools, tmp_path, renders["agent"]["rendered"], disks)
    assert found[0].startswith("FATAL: the rke2 volume is the one blank disk of 10 GiB")
    assert found[-2:] == ["exit 1", "none"]


def test_fs_setup_formats_the_disk_found_and_keeps_one_that_holds_a_filesystem(renders):
    for name, render in renders.items():
        [setup] = yaml.safe_load(render["rendered"])["fs_setup"]
        assert setup == {
            "label": "rke2_data",
            "filesystem": "ext4",
            "device": VOLUME,
        }, name
