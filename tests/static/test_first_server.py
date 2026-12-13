# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

"""A server joining a cluster takes passwd from the datastore at every rke2 start: written by rke2 in any line order,
its own copy would be refused as newer than the datastore's, at the first server's restart or any later reboot."""

import subprocess

from nodes import runcmd, runcmd_index, write_files

DROP_IN = "/etc/systemd/system/rke2-server.service.d/passwd-from-datastore.conf"
SOURCE = "/opt/rke2/passwd-from-datastore.conf"
PASSWD = "/var/lib/rancher/rke2/server/cred/passwd"


def _install(tmp_path, rendered, bootstrap):
    """Runs the step that installs the drop-in, cloud-init answering rke2_bootstrap from a stub and systemctl a no-op,
    under tmp_path: the exit code and whether the drop-in was installed."""
    commands = runcmd(rendered)
    step = commands[runcmd_index(commands, DROP_IN)]
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True)
    for name, body in (
        ("cloud-init", f"printf '%s' '{bootstrap}'"),
        ("systemctl", "exit 0"),
    ):
        stub = bin_dir / name
        stub.write_text(f"#!/bin/sh\n{body}\n")
        stub.chmod(0o755)
    source = tmp_path / "source.conf"
    source.write_text(write_files(rendered)[SOURCE])
    drop_in = tmp_path / "drop-in" / "passwd-from-datastore.conf"
    step = step.replace(SOURCE, str(source)).replace(DROP_IN, str(drop_in))
    step = step.replace(DROP_IN.rsplit("/", 1)[0], str(drop_in.parent))
    result = subprocess.run(
        ["/bin/sh", "-c", step],
        env={"PATH": f"{bin_dir}:/usr/bin:/bin"},
        capture_output=True,
    )
    return result.returncode, drop_in.exists()


def test_a_joining_server_takes_the_datastores_passwd_at_every_start(renders, tmp_path):
    """The drop-in removes passwd before every rke2 start; installed before the first one on a joining server, the
    first server's later restart included. The bootstrap server keeps its own, the datastore's first copy."""
    for profile in ("server-join", "server-first-join"):
        rendered = renders[profile]["rendered"]
        assert (
            write_files(rendered)[SOURCE]
            == f"[Service]\nExecStartPre=/bin/rm -f {PASSWD}\n"
        ), profile
        commands = runcmd(rendered)
        assert runcmd_index(commands, DROP_IN) < runcmd_index(
            commands, "systemctl start rke2-server.service"
        ), profile
        assert not [c for c in commands if c.startswith("rm") and PASSWD in c], profile
    rendered = renders["server-first-join"]["rendered"]
    assert _install(tmp_path / "join", rendered, "false") == (0, True)
    assert _install(tmp_path / "bootstrap", rendered, "true") == (0, False)
    assert _install(tmp_path / "unset", rendered, "")[0] != 0
    agent = renders["agent"]["rendered"]
    assert SOURCE not in write_files(agent)
    assert not [c for c in runcmd(agent) if DROP_IN in c]
