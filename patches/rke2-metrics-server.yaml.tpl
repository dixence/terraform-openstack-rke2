# metrics-server's own high-availability manifest, which the autoscalers reading it need through a drain: two
# replicas on two nodes. Its chart tolerates no taint, so the agents only
replicas: ${agent_replica}
tolerations:
  - key: node.kubernetes.io/not-ready
    operator: Exists
    effect: NoExecute
    tolerationSeconds: ${failover_seconds}
  - key: node.kubernetes.io/unreachable
    operator: Exists
    effect: NoExecute
    tolerationSeconds: ${failover_seconds}
updateStrategy:
  type: RollingUpdate
  rollingUpdate:
%{ if agent_replica == 1 ~}
    # a single replica: its successor starts first, on the same agent if need be
    maxSurge: 1
    maxUnavailable: 0
%{ else ~}
    maxSurge: 0
    maxUnavailable: 1
affinity:
  podAntiAffinity:
    requiredDuringSchedulingIgnoredDuringExecution:
      - labelSelector:
          matchLabels:
            app.kubernetes.io/name: rke2-metrics-server
        topologyKey: kubernetes.io/hostname
%{ endif ~}
# maxUnavailable rather than upstream's minAvailable 1, which would block a single replica's drain for good
podDisruptionBudget:
  enabled: true
  maxUnavailable: 1
