# the agents only: the chart tolerates the servers' taints, where it takes the memory and the disk etcd needs on the
# smallest servers RKE2 supports (2 vCPU, 4 GB)
controller:
  tolerations: []
