apiVersion: helm.cattle.io/v1
kind: HelmChart
metadata:
  name: openstack-cloud-controller-manager
  namespace: kube-system
spec:
  chart: openstack-cloud-controller-manager
  repo: https://kubernetes.github.io/cloud-provider-openstack
  # https://artifacthub.io/packages/helm/cloud-provider-openstack/openstack-cloud-controller-manager
  version: 2.37.1
  targetNamespace: kube-system
  bootstrap: true
  failurePolicy: retry
  forceConflicts: true
  valuesContent: |-
    logVerbosityLevel: 2
    # the node's resolvers, as before chart 2.37: on a new cluster CoreDNS waits for the nodes this controller
    # initializes, so it cannot resolve the identity endpoint through CoreDNS (ClusterFirstWithHostNet)
    dnsPolicy: Default
    nodeSelector:
      node-role.kubernetes.io/control-plane: "true"
    # a limit under its heap and its binary together does not kill it: its code is evicted and read back without end
    # from the disk etcd writes to, until rke2 loses its leases
    resources:
      requests:
        cpu: 25m
        memory: 128Mi
      limits:
        memory: 256Mi
    # cloud.conf from the server it runs on (../node/hooks.tf): without that file, it does not start
    secret:
      enabled: false
    # the file's owner
    podSecurityContext:
      runAsUser: 1001
    # the chart's two volumes, which a list given here replaces, and that file
    extraVolumes:
      - name: flexvolume-dir
        hostPath:
          path: /usr/libexec/kubernetes/kubelet-plugins/volume/exec
      - name: k8s-certs
        hostPath:
          path: /etc/kubernetes/pki
      - name: cloud-config
        hostPath:
          path: /etc/config/occm.conf
          type: File
    extraVolumeMounts:
      - name: flexvolume-dir
        mountPath: /usr/libexec/kubernetes/kubelet-plugins/volume/exec
        readOnly: true
      - name: k8s-certs
        mountPath: /etc/kubernetes/pki
        readOnly: true
      - name: cloud-config
        mountPath: /etc/config/cloud.conf
        readOnly: true
    controllerExtraArgs: |-
      - --use-service-account-credentials=false
    cluster:
      name: ${cluster_name}