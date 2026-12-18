# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

"""The cloud and Cinder controllers' configuration: pushed by tofu to each server with its other secrets, never in
user_data nor in the manifests, and read by the controllers from the server they run on."""

import pytest
import yaml

from nodes import write_files


def _chart_values(renders, name) -> dict:
    """The valuesContent of a HelmChart among the first server's manifests."""
    [chart] = [
        doc
        for file, content in renders["server-bootstrap"]["manifests"].items()
        if not file.startswith("patches/")
        for doc in yaml.safe_load_all(content)
        if doc is not None and doc["metadata"]["name"] == name
    ]
    return yaml.safe_load(chart["spec"]["valuesContent"])


def test_cloud_credentials_stay_out_of_the_manifests(renders):
    """etcd and its snapshots keep a HelmChart's values as written; the servers' manifests come with user_data."""
    for name, content in renders["server-bootstrap"]["manifests"].items():
        assert "fixture-app-secret" not in content, name


def test_the_cloud_controller_reads_the_servers_file_alone(renders):
    """No Secret: the file tofu pushed to the server the controller runs on, which must be there for the pod to start,
    read by the user the push gives it to (node/hooks.tf)."""
    values = _chart_values(renders, "openstack-cloud-controller-manager")
    assert values["secret"] == {"enabled": False}
    assert values["podSecurityContext"]["runAsUser"] == 1001
    [volume] = [v for v in values["extraVolumes"] if v["name"] == "cloud-config"]
    assert volume["hostPath"] == {"path": "/etc/config/occm.conf", "type": "File"}
    [mount] = [m for m in values["extraVolumeMounts"] if m["name"] == "cloud-config"]
    # the chart's --cloud-config
    assert mount == {
        "name": "cloud-config",
        "mountPath": "/etc/config/cloud.conf",
        "readOnly": True,
    }


@pytest.mark.parametrize("profile", ["server-bootstrap", "server-join"])
def test_servers_get_the_cloud_controller_config_over_ssh(renders, profile):
    """The load balancers' settings with the credentials, the security groups managed by the controller: without them,
    it removes the rules that let the load balancers reach the nodes."""
    assert "/etc/config/occm.conf" not in write_files(renders[profile]["rendered"])
    conf = renders[profile]["secrets"]["occm"]
    global_, load_balancer = conf.split("[LoadBalancer]")
    assert 'application-credential-secret = "fixture-app-secret"' in global_
    assert 'manage-security-groups = "true"' in load_balancer.splitlines()
    assert 'floating-network-id = "fixture-floating"' in load_balancer.splitlines()


def test_agents_get_no_cloud_controller_config(renders):
    assert renders["agent"]["secrets"]["occm"] is None


@pytest.mark.parametrize("profile", ["agent", "agent-gpu"])
def test_agents_hold_no_cloud_credential(renders, profile):
    """The chart gives its node plugin, on every agent, the controller's Secret: it reads the node's file instead, which
    on agents holds what the node plugin reads and no credential (cinder-csi-plugin 1.37 needs none there)."""
    assert _chart_values(renders, "openstack-cinder-csi")["secret"] == {
        "enabled": False,
        "hostMount": True,
    }
    conf = write_files(renders[profile]["rendered"])["/etc/config/cloud.conf"]
    assert (
        "[BlockStorage]" in conf
        and "[Global]" not in conf
        and "application-credential" not in conf
    )
    assert renders[profile]["secrets"]["cinder"] is None


@pytest.mark.parametrize("profile", ["server-bootstrap", "server-join"])
def test_servers_get_the_cinder_credentials_over_ssh(renders, profile):
    """The controller runs on the servers: their file, the credentials and what the node plugin reads, comes with the
    secrets tofu pushes, not with user_data."""
    assert "/etc/config/cloud.conf" not in write_files(renders[profile]["rendered"])
    conf = renders[profile]["secrets"]["cinder"]
    assert (
        "application-credential-secret = fixture-app-secret" in conf
        and "[BlockStorage]" in conf
    )
