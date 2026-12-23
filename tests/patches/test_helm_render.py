# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

"""Renders the patched packaged charts with helm and checks the patched values actually reach the manifests."""

import re
import shutil
from pathlib import Path

import yaml

from helpers import (
    PATCHES_DIR,
    RENDER_VARS,
    chart_archive,
    merge_patch,
    render_patch_tpl,
    run,
)

# a limit near the working set makes the kernel evict the binary's page cache and re-read it from disk in a loop
MIN_MEMORY_LIMIT = 32 * 1024**2

_POD = ("spec", "template", "spec")
_AGENT_ENV = _POD + ("containers", "name=cilium-agent", "env")

_LOST_NODE = [
    {
        "key": f"node.kubernetes.io/{taint}",
        "operator": "Exists",
        "effect": "NoExecute",
        "tolerationSeconds": 30,
    }
    for taint in ("not-ready", "unreachable")
]

# (kind, name, path, expected) for the values rendered with helpers.RENDER_VARS.
# "name=x" selects the list item named x; expected None only checks presence.
EXPECTED = {
    "rke2-cilium": [
        ("ConfigMap", "cilium-config", ("data", "kube-proxy-replacement"), "true"),
        ("ConfigMap", "cilium-config", ("data", "cluster-name"), "fixture"),
        ("ConfigMap", "cilium-config", ("data", "cluster-id"), "1"),
        (
            "DaemonSet",
            "cilium",
            _AGENT_ENV + ("name=KUBERNETES_SERVICE_HOST", "value"),
            "127.0.0.1",
        ),
        (
            "DaemonSet",
            "cilium",
            _AGENT_ENV + ("name=KUBERNETES_SERVICE_PORT", "value"),
            "6443",
        ),
        ("Deployment", "cilium-operator", ("spec", "replicas"), 2),
        (
            "Deployment",
            "cilium-operator",
            _POD + ("nodeSelector", "node-role.kubernetes.io/control-plane"),
            "true",
        ),
        (
            "Deployment",
            "cilium-operator",
            _POD + ("tolerations",),
            [
                {"key": "node-role.kubernetes.io/control-plane", "operator": "Exists"},
                {"key": "node-role.kubernetes.io/etcd", "operator": "Exists"},
                {
                    "key": "node.cloudprovider.kubernetes.io/uninitialized",
                    "operator": "Exists",
                },
                {"key": "node.kubernetes.io/not-ready", "operator": "Exists"},
                _LOST_NODE[1],
                # the chart's, always added
                {"key": "node.cilium.io/agent-not-ready", "operator": "Exists"},
            ],
        ),
        ("PodDisruptionBudget", "cilium-operator", ("spec", "maxUnavailable"), 1),
    ],
    "rke2-coredns": [
        (
            "Deployment",
            "rke2-coredns-rke2-coredns",
            _POD + ("containers", 0, "resources", "limits", "memory"),
            "128Mi",
        ),
        ("ConfigMap", "rke2-coredns-rke2-coredns-autoscaler", ("data", "linear"), None),
        # the chart's own first; the servers' taints stay out, and Kubernetes adds its 300 s for no taint named here
        (
            "Deployment",
            "rke2-coredns-rke2-coredns",
            _POD + ("tolerations",),
            [
                {"key": "CriticalAddonsOnly", "operator": "Exists"},
                *_LOST_NODE,
            ],
        ),
        (
            "PodDisruptionBudget",
            "rke2-coredns-rke2-coredns",
            ("spec", "maxUnavailable"),
            1,
        ),
    ],
    "rke2-metrics-server": [
        ("Deployment", "rke2-metrics-server", ("spec", "replicas"), 2),
        ("Deployment", "rke2-metrics-server", _POD + ("tolerations",), _LOST_NODE),
        ("PodDisruptionBudget", "rke2-metrics-server", ("spec", "maxUnavailable"), 1),
    ],
    "rke2-snapshot-controller": [
        (
            "Deployment",
            "rke2-snapshot-controller",
            _POD + ("tolerations",),
            _LOST_NODE,
        ),
    ],
}

# rke2 passes these to every packaged chart at install time (documented rke2 defaults)
RKE2_GLOBALS = {
    "global.clusterCIDR": "10.42.0.0/16",
    "global.clusterCIDRv4": "10.42.0.0/16",
    "global.clusterDNS": "10.43.0.10",
    "global.clusterDomain": "cluster.local",
    "global.rke2DataDir": "/var/lib/rancher/rke2",
    "global.serviceCIDR": "10.43.0.0/16",
}

_UNITS = {
    "Ki": 1024,
    "Mi": 1024**2,
    "Gi": 1024**3,
    "k": 1000,
    "M": 1000**2,
    "G": 1000**3,
}


def _bytes(quantity: str) -> float:
    match = re.fullmatch(r"([0-9.]+)([A-Za-z]*)", str(quantity))
    assert match, f"not a quantity: {quantity}"
    number, unit = match.groups()
    return float(number) * _UNITS.get(unit, 1)


def _get(doc, path: tuple):
    node = doc
    for key in path:
        if isinstance(key, str) and key.startswith("name="):
            node = next(
                item for item in node if item.get("name") == key.removeprefix("name=")
            )
        else:
            node = node[key]
    return node


def _containers(doc):
    spec = doc.get("spec", {})
    pod = spec.get("template", {}).get("spec") or spec.get("jobTemplate", {}).get(
        "spec", {}
    ).get("template", {}).get("spec")
    for container in (pod or {}).get("containers", []) + (pod or {}).get(
        "initContainers", []
    ):
        yield container


def _render(
    chart: str, chart_file: Path, patch: Path, version: str, work: Path
) -> list:
    for name, content in chart_archive(chart_file).items():
        (work / "src" / name).parent.mkdir(parents=True, exist_ok=True)
        (work / "src" / name).write_bytes(content)
    upstream = work / "upstream-values.yaml"
    shutil.copy(work / "src" / chart / "values.yaml", upstream)
    merge_patch(upstream, patch, work / "src" / chart / "values.yaml")
    kube_version = version.split("+")[0].lstrip("v")
    sets = [
        arg
        for key, value in RKE2_GLOBALS.items()
        for arg in ("--set-string", f"{key}={value}")
    ]
    out = run(
        [
            shutil.which("helm") or "helm",
            "template",
            chart,
            str(work / "src" / chart),
            "--namespace",
            "kube-system",
            "--kube-version",
            kube_version,
            *sets,
        ]
    ).stdout
    return [d for d in yaml.safe_load_all(out) if d]


def test_helm_render(version, concrete_patches, charts_cache, tmp_path):
    problems = []
    for chart, patch in concrete_patches.items():
        docs = _render(
            chart,
            charts_cache[version] / f"{chart}.yaml",
            patch,
            version,
            tmp_path / chart,
        )
        by_id = {(d["kind"], d["metadata"]["name"]): d for d in docs}

        for kind, name, path, expected in EXPECTED.get(chart, []):
            doc = by_id.get((kind, name))
            if doc is None:
                problems.append(f"{chart}: {kind}/{name} not rendered")
                continue
            try:
                actual = _get(doc, path)
            except (KeyError, IndexError, TypeError, StopIteration):
                problems.append(f"{chart}: {kind}/{name} has no {path}")
                continue
            if expected is not None and actual != expected:
                problems.append(
                    f"{chart}: {kind}/{name} {path} = {actual!r}, expected {expected!r}"
                )

        for doc in docs:
            for c in _containers(doc):
                res = c.get("resources") or {}
                limit = (res.get("limits") or {}).get("memory")
                request = (res.get("requests") or {}).get("memory")
                where = f"{chart}: {doc['kind']}/{doc['metadata']['name']}/{c['name']}"
                if limit and _bytes(limit) < MIN_MEMORY_LIMIT:
                    problems.append(
                        f"{where} memory limit {limit} below {MIN_MEMORY_LIMIT // 1024**2}Mi"
                    )
                if limit and request and _bytes(limit) < _bytes(request):
                    problems.append(
                        f"{where} memory limit {limit} below request {request}"
                    )
    assert not problems, f"helm render checks failed for {version}:\n" + "\n".join(
        problems
    )


def test_a_single_replica_answers_through_its_rollout(version, charts_cache, tmp_path):
    """One untainted agent: the successor of CoreDNS and metrics-server starts before the replica stops, on the same
    node, which no required anti-affinity forbids."""
    for chart, name in (
        ("rke2-coredns", "rke2-coredns-rke2-coredns"),
        ("rke2-metrics-server", "rke2-metrics-server"),
    ):
        patch = tmp_path / f"{chart}.patch.yaml"
        patch.write_text(
            render_patch_tpl(
                PATCHES_DIR / f"{chart}.yaml.tpl", {**RENDER_VARS, "agent_replica": 1}
            )
        )
        docs = _render(
            chart,
            charts_cache[version] / f"{chart}.yaml",
            patch,
            version,
            tmp_path / chart,
        )
        [deployment] = [
            d
            for d in docs
            if d["kind"] == "Deployment" and d["metadata"]["name"] == name
        ]
        strategy = deployment["spec"]["strategy"]["rollingUpdate"]
        assert (strategy["maxSurge"], strategy["maxUnavailable"]) == (1, 0), chart
        anti = (
            deployment["spec"]["template"]["spec"]
            .get("affinity", {})
            .get("podAntiAffinity", {})
        )
        assert not anti.get("requiredDuringSchedulingIgnoredDuringExecution"), chart
