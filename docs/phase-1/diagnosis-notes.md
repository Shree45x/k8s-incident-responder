# Phase 1: diagnosis notes

Clues in the order I found them. The full output is in `evidence/`.

## 1. Out of memory

**Cause:** the memory limit was cut from 512Mi to 128Mi, then one request used 300 MB.

1. `kubectl get pods`: the pod is `Running`, but `RESTARTS` is 1.
2. `kubectl describe pod`: `Last State: Terminated`, `Reason: OOMKilled`, `Exit Code: 137`, limit `128Mi`.
3. `kubectl logs --previous`: only normal lines. The app had no time to log an error.
4. `kubectl rollout history`: a new revision appeared just before the problem.

**Fix:** restore the 512Mi limit.
**Do not confuse with:** exit code 137 without `OOMKilled`, which means something else killed the container.

## 2. Wrong image

**Cause:** the tag `checkout-api:9.9-missing` was never built.

1. `kubectl get pods`: the new pod is `ImagePullBackOff`, and the old pod is still `Running`.
2. `kubectl describe pod`: `pull access denied, repository does not exist or may require authorization`.
3. `kubectl logs`: not useful, because the container never started.
4. `kubectl rollout history`: a new revision appeared.

**Fix:** `kubectl rollout undo`.
**Do not confuse with:** a private registry with a missing password. The error text is the same.

## 3. Missing setting

**Cause:** `PAYMENT_URL` was removed from the ConfigMap, then the Deployment was restarted.

1. `kubectl get pods`: the new pod is `CrashLoopBackOff`, and the old pod is still `Running`.
2. `kubectl describe pod`: `Last State: Terminated`, `Reason: Error`, `Exit Code: 1`.
3. `kubectl logs --previous`: `RuntimeError: PAYMENT_URL is missing`.
4. `kubectl get configmap -o yaml`: the `PAYMENT_URL` key is gone.

**Fix:** restore the key from Git, then restart the Deployment.
**Do not confuse with:** a bad code release. The image did not change, so a rollback would not fix it.

## Extra finding: the health check harmed a healthy app

On a busy laptop, `/health` sometimes took longer than the default 1 second limit, and starting the app took
longer than the liveness check allowed. Kubernetes then restarted containers that only needed more time.
Fix: a `startupProbe` and a 5 second timeout in `k8s/base/deployment.yaml`.

## Test status

Run of 26 December 2026, 15:36, on an overloaded laptop.

| Fault | Caused and diagnosed | Recovery confirmed |
| --- | --- | --- |
| Out of memory | Yes | No: the app came back, but the repeated 300 MB request was refused |
| Wrong image | Yes | Yes |
| Missing setting | Yes | No: the cluster lost its connection during the restart |

- The new health check settings have not been tested on the cluster.
- `summary.txt` says "Baseline: app healthy", but the pod was not ready at that moment. An early version of the
  script did not check this. The current version does.
