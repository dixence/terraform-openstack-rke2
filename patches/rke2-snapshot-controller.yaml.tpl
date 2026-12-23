# the agents only: the chart tolerates the servers' taints, where it takes the memory and the disk etcd needs on the
# smallest servers RKE2 supports (2 vCPU, 4 GB). One replica: what it missed on a lost agent, it takes up on the next
controller:
  tolerations:
    - key: node.kubernetes.io/not-ready
      operator: Exists
      effect: NoExecute
      tolerationSeconds: ${failover_seconds}
    - key: node.kubernetes.io/unreachable
      operator: Exists
      effect: NoExecute
      tolerationSeconds: ${failover_seconds}
