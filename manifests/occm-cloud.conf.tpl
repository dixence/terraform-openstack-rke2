[Global]
application-credential-id = "${app_id}"
application-credential-name = "${app_name}"
application-credential-secret = "${app_secret}"
auth-url = "${auth_url}"
region = "${region}"
tenant-id = "${project_id}"

[LoadBalancer]
%{ if floating_network_id != null ~}
floating-network-id = "${floating_network_id}"
%{ endif ~}
lb-provider = "${lb_provider}"
manage-security-groups = "${manage_sg}"
max-shared-lb = "10"
member-subnet-id = "${subnet_id}"
network-id = "${network_id}"
subnet-id = "${subnet_id}"
