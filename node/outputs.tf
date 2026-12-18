# Copyright Idempotent Ltd, licensed under the Mozilla Public License Version 2.0.
# SPDX-License-Identifier: MPL-2.0

# a server's files under /etc/config that its controllers read, as the push writes them (hooks.tf). null on agents
output "cloud_config" {
  value     = var.is_server ? { "cloud.conf" = module.secrets.cinder, "occm.conf" = module.secrets.cloud_controller } : null
  sensitive = true
}

output "ids" {
  value = openstack_compute_instance_v2.instance[*].id
}

output "ssh_hosts" {
  value = {
    for i, instance in openstack_compute_instance_v2.instance : instance.name => {
      address = openstack_networking_port_v2.port[i].all_fixed_ips[0]
      user    = var.system_user
      # public, though derived from the private key
      host_key = nonsensitive(local.host_keys[i].public)
    }
  }
}
