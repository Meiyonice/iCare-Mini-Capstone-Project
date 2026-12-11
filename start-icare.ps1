# ============================================
# iCare - Start Development Servers
# ============================================
#
# INSTRUCTIONS:
# 1. Open PowerShell in the iCare project folder.
# 2. Run the following command:
#
#       .\start-icare.ps1
#
# 3. If PowerShell blocks script execution, run:
#
#       Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
#
#    Then run the script again:
#
#       .\start-icare.ps1
#
# This script starts the following development servers:
#   8000 - Django backend
#   5173 - Web frontend
#   8081 - Expo / React Native development server
#
# ============================================

# Get the project root directory.
$projectPath = $PSScriptRoot

# Define project folder paths.
$backendPath = Join-Path $projectPath "backend"
$webPath = Join-Path $projectPath "web"
$mobilePath = Join-Path $projectPath "mobile"

# Define backend virtual environment.
$venvPath = Join-Path $backendPath ".venv\Scripts\Activate.ps1"

# Start Django backend.
# Bind to 0.0.0.0 so Expo Go on a phone reaches the API over the LAN. Django
# still enforces ALLOWED_HOSTS; settings.py adds this machine's local IPv4
# addresses automatically while DEBUG is on.
Start-Process powershell.exe `
    -WorkingDirectory $backendPath `
    -ArgumentList "-NoExit", "-Command", "& '$venvPath'; python manage.py runserver 0.0.0.0:8000"

Write-Host "Started Django backend on port 8000 (all interfaces)." -ForegroundColor Green

# Start web frontend.
Start-Process powershell.exe `
    -WorkingDirectory $webPath `
    -ArgumentList "-NoExit", "-Command", "npm run dev -- --host 0.0.0.0"

Write-Host "Started web frontend on port 5173." -ForegroundColor Green

# Start Expo / React Native development server.
Start-Process powershell.exe `
    -WorkingDirectory $mobilePath `
    -ArgumentList "-NoExit", "-Command", "npx expo start --port 8081"

Write-Host "Started Expo development server on port 8081." -ForegroundColor Green

# Display server information.
Write-Host "`nAll iCare development servers have been launched." -ForegroundColor Cyan

Write-Host "`nBackend:  http://127.0.0.1:8000"
Write-Host "Web:      http://localhost:5173"
Write-Host "Mobile:   Expo on port 8081"

# Give the user time to read the result before closing.
Write-Host "`nDone. Closing in 3 seconds..."
Start-Sleep -Seconds 3
