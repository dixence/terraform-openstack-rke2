# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

"""Ubuntu's security updates leave rke2 running, wait for a new node to be set up, and take one server at a time."""

import subprocess
from pathlib import Path

import pytest
import yaml

SYSTEMD = "etc/systemd/system"
NEEDRESTART = "etc/needrestart/conf.d/rke2.conf"
SERVICE = f"{SYSTEMD}/apt-daily-upgrade.service.d/50-rke2.conf"
TIMER = f"{SYSTEMD}/apt-daily-upgrade.timer.d/50-rke2.conf"


def settings(rendered: str, root: Path) -> dict[str, str]:
    """The files bootcmd's step leaves, written under root instead of the node's /etc."""
    [step] = [c for c in yaml.safe_load(rendered)["bootcmd"] if "/etc/needrestart" in c]
    assert step.endswith("systemctl daemon-reload\n")
    script = "systemctl() { :; }\n" + step.replace("/etc/", f"{root}/etc/")
    subprocess.run(["sh", "-euc", script], check=True)
    return {
        str(f.relative_to(root)): f.read_text() for f in root.rglob("*") if f.is_file()
    }


@pytest.mark.parametrize(
    "profile", ["server-join", "server-prebuilt", "agent", "agent-prebuilt"]
)
def test_updates_never_restart_rke2_and_wait_for_the_setup(renders, profile, tmp_path):
    files = settings(renders[profile]["rendered"], tmp_path)
    assert files[NEEDRESTART] == (
        "$nrconf{override_rc}{qr(^rke2-(server|agent)\\.service$)} = 0;\n"
    )
    assert files[SERVICE] == "[Unit]\nAfter=cloud-final.service\n"


def test_a_server_updates_at_its_own_hour_only(renders, tmp_path):
    files = settings(renders["server-join"]["rendered"], tmp_path)
    assert files[TIMER] == (
        "[Timer]\nOnCalendar=\nOnCalendar=*-*-* 07:00\n"
        "RandomizedDelaySec=0\nPersistent=false\n"
    )


def test_an_agent_keeps_ubuntus_schedule(renders, tmp_path):
    assert TIMER not in settings(renders["agent"]["rendered"], tmp_path)
