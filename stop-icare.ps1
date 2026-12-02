# ============================================
# iCare - Stop Development Servers
# ============================================
#
# INSTRUCTIONS:
# 1. Open PowerShell in the folder where this file is saved.
# 2. Run the following command:
#
#       .\stop-icare.ps1
#
# 3. If PowerShell blocks script execution, open PowerShell
#    as Administrator if necessary, then run:
#
#       Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
#
#    Then run the script again:
#
#       .\stop-icare.ps1
#
# This script stops processes listening on the following ports:
#   8000 - Django backend
#   5173 - Frontend development server
#   8081 - Expo / React Native development server
#
# WARNING:
# This forcefully stops any process using these ports.
# Make sure you are not running another application on them.
# ============================================

$ports = @(8000, 5173, 8081)
$stoppedAny = $false

foreach ($port in $ports) {
    # Find processes currently listening on this port.
    $connections = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    $pids = $connections | Select-Object -ExpandProperty OwningProcess -Unique

    foreach ($procId in $pids) {
        if ($procId -and $procId -ne 0) {
            # Get process information before stopping it.
            $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
            $name = if ($proc) { $proc.ProcessName } else { "Unknown" }

            # Forcefully terminate the process.
            Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue

            Write-Host "Stopped $name (PID $procId) on port $port" -ForegroundColor Green
            $stoppedAny = $true
        }
    }
}

# Display a message if no matching servers were running.
if (-not $stoppedAny) {
    Write-Host "No active iCare servers found on ports 8000, 5173, or 8081." -ForegroundColor Yellow
}

# Give the user time to read the result before closing.
Write-Host "`nDone. Closing in 3 seconds..."
Start-Sleep -Seconds 3
