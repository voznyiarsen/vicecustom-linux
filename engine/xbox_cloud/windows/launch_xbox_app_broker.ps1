param([Parameter(Mandatory=$true)][string]$Metadata, [Parameter(Mandatory=$true)][string]$Output, [Parameter(Mandatory=$true)][string]$PipeName)
$ErrorActionPreference = 'Stop'
$brokerScript = Join-Path $PSScriptRoot 'native_storage_broker.ps1'
$brokerArguments = '-NoProfile -NonInteractive -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $brokerScript + '" -Metadata "' + $Metadata + '" -PipeName "' + $PipeName + '" -ReadyFile "' + $Output + '"'
$powershell = Join-Path $env:SystemRoot 'System32/WindowsPowerShell/v1.0/powershell.exe'
Invoke-CommandInDesktopPackage -PackageFamilyName 'Microsoft.GamingApp_8wekyb3d8bbwe' -AppId 'Microsoft.Xbox.App' -Command $powershell -Args $brokerArguments -PreventBreakaway -ErrorAction Stop
