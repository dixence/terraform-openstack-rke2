# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

locals {
  # on the first server: its cloud-init ends once rke2 runs, rke2.yaml and the API with it. 2 is done with recoverable
  # errors, deprecated keys among them. Through ssh.sh with RERUN=1: a stock image may reboot meanwhile
  wait_for_cloud_init = <<-EOT
    set -eu
    code=0
    timeout 600 cloud-init status --wait >/dev/null || code=$?
    [ "$code" = 0 ] || [ "$code" = 2 ] || { cloud-init status --long; exit 1; }
    systemctl is-active -q rke2-server.service
  EOT
}

resource "null_resource" "wait_for_charts" {
  count = var.ff_wait_ready ? 1 : 0

  triggers = {
    nodes = join(",", flatten([for m in concat(values(module.servers), values(module.agents)) : m.ids]))
  }

  # every node Ready first: CoreDNS and most charts' pods run on the agents
  depends_on = [module.servers, module.agents]

  # a chart is installed once the job its HelmChart names has succeeded; none listed yet means none applied yet. The
  # helm controller names each job only once it runs it, so the charts are polled, within 10 minutes
  provisioner "local-exec" {
    environment = {
      HOST     = local.external_ip
      HOST_KEY = local.servers_known_keys
      SSH_USER = var.servers[0].system_user
      SCRIPT   = <<-EOT
        k="sudo /var/lib/rancher/rke2/bin/kubectl --kubeconfig /etc/rancher/rke2/rke2.yaml"
        for i in $(seq 120); do
          charts=$($k get helmcharts.helm.cattle.io -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name}/{.status.jobName}{" "}{end}' 2>/dev/null)
          pending=""
          for c in $charts; do
            ns=$${c%%/*}; rest=$${c#*/}; job=$${rest#*/}
            [ -n "$job" ] && [ "$($k -n "$ns" get job "$job" -o jsonpath='{.status.succeeded}' 2>/dev/null)" = 1 ] || pending="$pending $${rest%%/*}"
          done
          [ -n "$charts" ] && [ -z "$pending" ] && exit 0
          sleep 5
        done
        echo "charts not installed after 10 minutes: $pending" >&2
        exit 1
      EOT
    }
    command = "RERUN=1 bash ${path.module}/node/ssh.sh \"$SCRIPT\""
  }
}
