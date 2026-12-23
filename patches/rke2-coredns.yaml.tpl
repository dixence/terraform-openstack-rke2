resources:
  requests:
    cpu: "100m"
    memory: "128Mi"
  limits:
    cpu: "100m" # because of autoscaler
    memory: "128Mi"
autoscaler:
  min: ${agent_replica}
  # its two replicas from two nodes on would leave one Pending on a single agent: min decides
  preventSinglePointFailure: false
  # the agents only, as CoreDNS: the chart tolerates the servers' taints, where it takes the memory and the disk etcd
  # needs on the smallest servers RKE2 supports (2 vCPU, 4 GB)
  tolerations: []
# the agents only: a replica on a server stays a kube-dns backend until its node turns NotReady (50 s) when it dies, and
# none answers while every server is down. One per agent (the chart's anti-affinity), so a rollout frees an agent first.
# Kubernetes waits 300 s for a pod that names neither taint, one replica short: another lost agent takes one more
tolerations:
  - key: node.kubernetes.io/not-ready
    operator: Exists
    effect: NoExecute
    tolerationSeconds: ${failover_seconds}
  - key: node.kubernetes.io/unreachable
    operator: Exists
    effect: NoExecute
    tolerationSeconds: ${failover_seconds}
%{ if agent_replica == 1 ~}
# a single replica: its successor starts first, on the same agent if need be
affinity:
  podAntiAffinity:
    requiredDuringSchedulingIgnoredDuringExecution: []
    preferredDuringSchedulingIgnoredDuringExecution:
      - weight: 100
        podAffinityTerm:
          topologyKey: kubernetes.io/hostname
          labelSelector:
            matchExpressions:
              - key: k8s-app
                operator: In
                values:
                  - kube-dns
rollingUpdate:
  maxUnavailable: 0
  maxSurge: 1
%{ else ~}
rollingUpdate:
  maxUnavailable: 1
  maxSurge: 0
%{ endif ~}
# two drains at once never take every replica; a single replica still drains
podDisruptionBudget:
  maxUnavailable: 1
