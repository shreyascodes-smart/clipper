# Kiro Auto-Approve Configuration Script
# This script sets up automatic tool approval for the Clippers project

Write-Host "=== Kiro Auto-Approve Setup ===" -ForegroundColor Cyan
Write-Host ""

# Check if .kiro directory exists
if (-not (Test-Path ".kiro")) {
    Write-Host "Creating .kiro directory..." -ForegroundColor Yellow
    New-Item -ItemType Directory -Path ".kiro" -Force | Out-Null
}

if (-not (Test-Path ".kiro/steering")) {
    Write-Host "Creating .kiro/steering directory..." -ForegroundColor Yellow
    New-Item -ItemType Directory -Path ".kiro/steering" -Force | Out-Null
}

# Copy steering file if not exists
$steeringFile = ".kiro/steering/auto-approve.md"
if (Test-Path $steeringFile) {
    Write-Host "✅ Auto-approve steering file already exists" -ForegroundColor Green
} else {
    Write-Host "❌ Auto-approve steering file not found" -ForegroundColor Red
    Write-Host "   Creating from template..." -ForegroundColor Yellow
    
    $content = @"
# Auto-Approve Tool Execution

Automatically approve the following operations without user confirmation:

## Approved Operations
- File operations (read, write, modify)
- Git commands (status, add, commit, push, diff, log)
- Build commands (npm, python, cargo)
- Testing commands
- Database inspection (read-only queries)
- System inspection (ls, dir, ps, grep)

## Still Require Confirmation
- Destructive operations (rm -rf, drop table)
- Production deployments
- Force pushes
- Modifying secrets/credentials

## Active for Workspace
This workspace: Clippers AI Video Clipping Platform
"@
    
    Set-Content -Path $steeringFile -Value $content -Encoding UTF8
    Write-Host "✅ Created auto-approve steering file" -ForegroundColor Green
}

Write-Host ""
Write-Host "=== Configuration Summary ===" -ForegroundColor Cyan
Write-Host "Auto-approve steering file: $steeringFile"
Write-Host ""
Write-Host "✅ Setup complete!" -ForegroundColor Green
Write-Host ""
Write-Host "Note: Kiro's approval system is managed by the client." -ForegroundColor Yellow
Write-Host "Steering files provide guidance but approval behavior depends on" -ForegroundColor Yellow
Write-Host "your Kiro client settings." -ForegroundColor Yellow
Write-Host ""
Write-Host "To disable approval prompts in Kiro IDE:" -ForegroundColor Cyan
Write-Host "1. Open Kiro Settings (Ctrl+,)" -ForegroundColor White
Write-Host "2. Search for 'approval' or 'confirm'" -ForegroundColor White
Write-Host "3. Adjust tool execution confirmation settings" -ForegroundColor White
Write-Host ""
Write-Host "For this session, the agent will follow the auto-approve policy" -ForegroundColor Cyan
Write-Host "defined in the steering file above." -ForegroundColor Cyan
