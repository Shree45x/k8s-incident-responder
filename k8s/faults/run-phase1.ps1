# Phase 1: cause, diagnose and fix the three faults, and save the real output.
# Run from the project folder:
#   powershell -ExecutionPolicy Bypass -File .\k8s\faults\run-phase1.ps1

# Add -OnlyMemory to repeat just the baseline and the out of memory fault.
# Do not click or select text in the window while this runs: that pauses it.

param([switch]$OnlyMemory, [switch]$KeepOtherCluster)

$ErrorActionPreference = "Continue"
$ctx = "kind-responder"      # every command names this cluster, so no other one is touched
$ns = "shop"
$root = Split-Path (Split-Path $PSScriptRoot)
Set-Location $root
$dir = Join-Path $root "docs/phase-1/evidence"
New-Item -ItemType Directory -Force $dir | Out-Null

# A repeat run gets its own files, so earlier evidence is kept.
$suffix = if ($OnlyMemory) { "-rerun" } else { "" }
$summary = Join-Path $dir "summary$suffix.txt"

function Start-Evidence([string]$name) {
    $script:file = Join-Path $dir "$name$suffix.txt"
    Set-Content -Path $script:file -Encoding ASCII -Value "Recorded $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
}
function Log([string]$text) {
    Write-Host $text
    Add-Content -Path $script:file -Encoding ASCII -Value $text
}
function Result([string]$text) {
    Log "RESULT: $text"
    Add-Content -Path $summary -Encoding ASCII -Value $text
}
# Run kubectl, and show and save both the command and its output.
function Show([string[]]$a) {
    Log ""
    Log "> kubectl $($a -join ' ')"
    & kubectl --context $ctx @a 2>&1 | ForEach-Object {
        $line = "$_"
        # Windows PowerShell prints this name in place of an empty error line.
        if ($line -eq "System.Management.Automation.RemoteException") { $line = "" }
        Log $line
    }
}
function Get-AppPods {
    $json = & kubectl --context $ctx --request-timeout=20s get pods -n $ns -l app=checkout-api -o json 2>$null | Out-String
    if ($LASTEXITCODE -ne 0) { Write-Host "The cluster did not answer within 20 s. Trying again..." }
    if ($json.Trim()) { ($json | ConvertFrom-Json).items }
}
function Get-Container($pod) { @($pod.status.containerStatuses) | Select-Object -First 1 }
# Check every 2 seconds until the test returns a pod, or time runs out.
function Wait-Pod([string]$what, [scriptblock]$test, [int]$seconds = 240) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ($clock.Elapsed.TotalSeconds -lt $seconds) {
        $found = Get-AppPods | Where-Object $test | Select-Object -First 1
        if ($found) {
            Log "Seen after $([int]$clock.Elapsed.TotalSeconds) s: $what"
            return $found
        }
        Start-Sleep -Seconds 2
    }
    Log "NOT SEEN within $seconds s: $what"
}
function Get-ReadyPod {
    Get-AppPods | Where-Object { (Get-Container $_).ready -and -not $_.metadata.deletionTimestamp } | Select-Object -First 1
}
# Call the app from inside a pod. This avoids needing a port-forward.
function Invoke-App([string]$pod, [string]$method, [string]$url) {
    $code = "import urllib.request as u; print(u.urlopen(u.Request('$url', method='$method'), timeout=20).read().decode())"
    Show @("exec", $pod, "-n", $ns, "--", "python", "-c", $code)
}
# Apply the known-good files from Git and wait until the app is healthy.
function Restore-App([switch]$Restart) {
    Show @("apply", "-n", $ns, "-f", "k8s/base/")
    if ($Restart) { Show @("rollout", "restart", "deployment/checkout-api", "-n", $ns) }
    Show @("rollout", "status", "deployment/checkout-api", "-n", $ns, "--timeout=180s")
    # Wait for old pods to finish, so the next test starts clean.
    $clock = [Diagnostics.Stopwatch]::StartNew()
    Log "Waiting for old pods to finish"
    while (@(Get-AppPods).Count -gt 1 -and $clock.Elapsed.TotalSeconds -lt 90) { Start-Sleep -Seconds 2 }
    # A finished rollout is not enough: the app must be ready now.
    $ready = Wait-Pod "app ready" { (Get-Container $_).ready -and -not $_.metadata.deletionTimestamp } 180
    Show @("get", "pods", "-n", $ns)
    return [bool]$ready
}

# --- Baseline -------------------------------------------------------------
Set-Content -Path $summary -Encoding ASCII -Value "Phase 1 results, $(Get-Date -Format 'yyyy-MM-dd HH:mm')"
Start-Evidence "0-baseline"
& kubectl --context $ctx get nodes 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Log "Cannot reach the cluster $ctx. Start Docker Desktop, wait a minute and try again."
    exit 1
}
$other = & docker ps --filter "name=k8s_kube-apiserver" --format "{{.Names}}" 2>$null
if ($other -and -not $KeepOtherCluster) {
    Log "STOPPED: the docker-desktop cluster is also running and slows down the tests."
    Log "Turn it off in Docker Desktop: Settings > Kubernetes. Or add -KeepOtherCluster to continue."
    exit 1
}
Log "Health check problems before the tests:"
Show @("get", "pods", "-n", $ns)
Show @("get", "events", "-n", $ns, "--field-selector", "reason=Unhealthy", "--sort-by=.lastTimestamp")
Log ""
Log "> docker stats --no-stream"
& docker stats --no-stream 2>&1 | ForEach-Object { Log "$_" }

if (-not (Restore-App)) {
    Log "The healthy app did not start, so no faults were caused. Send this output to Claude."
    exit 1
}
$pod = (Get-ReadyPod).metadata.name
Invoke-App $pod "GET" "http://checkout-api/health"
Invoke-App $pod "POST" "http://checkout-api/checkout"
$timing = "import time, urllib.request as u; f = lambda: (time.perf_counter(), u.urlopen('http://127.0.0.1:8000/health').read(), time.perf_counter()); r = [f() for _ in range(20)]; print('slowest of 20 /health calls in ms:', round(max(c - a for a, b, c in r) * 1000, 1))"
Show @("exec", $pod, "-n", $ns, "--", "python", "-c", $timing)
if ($LASTEXITCODE -ne 0) {
    Result "Baseline: app NOT healthy, so no faults were caused"
    exit 1
}
Result "Baseline: app healthy"

try {
    # --- Fault 1: out of memory -------------------------------------------
    Start-Evidence "1-out-of-memory"
    Log "== CAUSE: lower the memory limit to 128Mi, then use 300 MB =="
    Show @("patch", "deployment", "checkout-api", "-n", $ns, "--patch-file", "k8s/faults/oom-128mb.yaml")
    Show @("rollout", "status", "deployment/checkout-api", "-n", $ns, "--timeout=180s")
    $pod = (Wait-Pod "new pod ready with a 128Mi limit" {
        (Get-Container $_).ready -and -not $_.metadata.deletionTimestamp -and $_.spec.containers[0].resources.limits.memory -eq "128Mi" }).metadata.name
    Invoke-App $pod "POST" "http://127.0.0.1:8000/use-memory?mb=300"
    $hit = Wait-Pod "OOMKilled" { (Get-Container $_).lastState.terminated.reason -eq "OOMKilled" } 120
    Log ""
    Log "== DIAGNOSE =="
    Show @("get", "pods", "-n", $ns)
    Show @("describe", "pod", $pod, "-n", $ns)
    Show @("logs", $pod, "-n", $ns, "--previous", "--tail=20")
    Show @("rollout", "history", "deployment/checkout-api", "-n", $ns)
    if ($hit) {
        $c = Get-Container $hit
        $t = $c.lastState.terminated
        Result "Out of memory: seen $($t.reason), exit code $($t.exitCode), restarts $($c.restartCount)"
    } else { Result "Out of memory: NOT SEEN" }
    Log ""
    Log "== FIX: restore the 512Mi limit, then repeat the same request =="
    $ok = Restore-App
    $pod = (Get-ReadyPod).metadata.name
    Invoke-App $pod "POST" "http://127.0.0.1:8000/use-memory?mb=300"
    $worked = $LASTEXITCODE -eq 0
    Show @("get", "pods", "-n", $ns)
    Show @("get", "events", "-n", $ns, "--field-selector", "reason=Killing", "--sort-by=.lastTimestamp")
    Result "Out of memory: app recovered $ok, same 300 MB request now works $worked"

    if ($OnlyMemory) { return }

    # --- Fault 2: wrong image ---------------------------------------------
    Start-Evidence "2-wrong-image"
    Log "== CAUSE: use an image tag that does not exist =="
    Show @("patch", "deployment", "checkout-api", "-n", $ns, "--patch-file", "k8s/faults/bad-image.yaml")
    $hit = Wait-Pod "ErrImagePull or ImagePullBackOff" { (Get-Container $_).state.waiting.reason -in "ErrImagePull", "ImagePullBackOff" }
    $first = (Get-Container $hit).state.waiting.reason
    $hit = Wait-Pod "ImagePullBackOff" { (Get-Container $_).state.waiting.reason -eq "ImagePullBackOff" }
    Log ""
    Log "== DIAGNOSE =="
    Show @("get", "pods", "-n", $ns)
    if ($hit) { Show @("describe", "pod", $hit.metadata.name, "-n", $ns) }
    Show @("get", "events", "-n", $ns, "--field-selector", "reason=Failed", "--sort-by=.lastTimestamp")
    Show @("rollout", "history", "deployment/checkout-api", "-n", $ns)
    $old = (Get-ReadyPod).metadata.name
    $serving = $false
    if ($old) {
        Log "The old pod is still running. Does the Service still answer?"
        Invoke-App $old "GET" "http://checkout-api/health"
        $serving = $LASTEXITCODE -eq 0
    }
    if ($hit) { Result "Wrong image: seen $first, then ImagePullBackOff; Service still answered $serving" }
    else { Result "Wrong image: NOT SEEN" }
    Log ""
    Log "== FIX: roll back to the previous version =="
    Show @("rollout", "undo", "deployment/checkout-api", "-n", $ns)
    $ok = Restore-App
    Result "Wrong image: app recovered $ok"

    # --- Fault 3: missing setting -----------------------------------------
    Start-Evidence "3-missing-setting"
    Log "== CAUSE: remove PAYMENT_URL, then restart =="
    Show @("patch", "configmap", "checkout-api", "-n", $ns, "--type=merge", "--patch-file", "k8s/faults/missing-payment-url.yaml")
    Show @("rollout", "restart", "deployment/checkout-api", "-n", $ns)
    $hit = Wait-Pod "CrashLoopBackOff" { (Get-Container $_).state.waiting.reason -eq "CrashLoopBackOff" }
    Log ""
    Log "== DIAGNOSE =="
    Show @("get", "pods", "-n", $ns)
    if ($hit) {
        Show @("describe", "pod", $hit.metadata.name, "-n", $ns)
        Show @("logs", $hit.metadata.name, "-n", $ns, "--previous", "--tail=5")
    }
    Show @("get", "configmap", "checkout-api", "-n", $ns, "-o", "yaml")
    $old = (Get-ReadyPod).metadata.name
    $serving = $false
    if ($old) {
        Log "The old pod is still running. Does the Service still answer?"
        Invoke-App $old "GET" "http://checkout-api/health"
        $serving = $LASTEXITCODE -eq 0
    }
    if ($hit) {
        $c = Get-Container $hit
        Result "Missing setting: seen CrashLoopBackOff, exit code $($c.lastState.terminated.exitCode), restarts $($c.restartCount); Service still answered $serving"
    } else { Result "Missing setting: NOT SEEN" }
    Log ""
    Log "== FIX: restore PAYMENT_URL, then restart =="
    $ok = Restore-App -Restart
    Result "Missing setting: app recovered $ok"
}
finally {
    # Runs even if you press Ctrl+C, so the app is never left broken.
    & kubectl --context $ctx apply -n $ns -f k8s/base/ | Out-Null
    Write-Host ""
    Write-Host "===== SUMMARY ====="
    Get-Content $summary
}
