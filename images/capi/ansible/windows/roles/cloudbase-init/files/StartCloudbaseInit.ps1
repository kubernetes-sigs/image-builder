# Copyright 2026 The Kubernetes Authors.

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

# http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

<#
.SYNOPSIS
Starts cloudbase-init once the Azure provisioning agent has provisioned the VM.

.DESCRIPTION
The Azure provisioning agent in C:\Windows\OEM calls SetupComplete2.cmd, which
runs this script, at the end of its first pass. That pass has set the hostname
and the admin account, saved the custom data and reported the VM ready.

On a pre-provisioned (PPS) VM, the first pass instead runs with placeholder
settings and registers \Microsoft\AzureIaasReprovisioningTask. That task applies
the VM's real settings at the boot after Azure hands the VM over, then deletes
itself. In that case this script registers a startup task that runs it again
with -WaitForReprovisioning, so that cloudbase-init only starts after that.
#>
[CmdletBinding()]
param(
    [switch]$WaitForReprovisioning
)

$ErrorActionPreference = 'Stop'

$taskName = 'StartCloudbaseInit'
$logPath = Join-Path $env:ProgramFiles 'Cloudbase Solutions\Cloudbase-Init\log\StartCloudbaseInit.log'

function Write-Log([string]$Message) {
    Add-Content -Path $logPath -Value ('{0:o} {1}' -f [DateTime]::UtcNow, $Message)
}

function Test-ReprovisioningPending {
    # Also check the task's definition file, in case the Task Scheduler API isn't available yet.
    (Test-Path "$env:SystemRoot\System32\Tasks\Microsoft\AzureIaasReprovisioningTask") -or
        [bool](Get-ScheduledTask -TaskPath '\Microsoft\' -TaskName 'AzureIaasReprovisioningTask' -ErrorAction SilentlyContinue)
}

try {
    if ($WaitForReprovisioning) {
        Write-Log 'Waiting for Azure to reprovision the VM'
        while (Test-ReprovisioningPending) {
            Start-Sleep -Seconds 5
        }
    } elseif (Test-ReprovisioningPending) {
        Write-Log 'Pre-provisioned VM: cloudbase-init will start after Azure reprovisions it'
        $action = New-ScheduledTaskAction -Execute 'powershell.exe' `
            -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$PSCommandPath`" -WaitForReprovisioning"
        $trigger = New-ScheduledTaskTrigger -AtStartup
        $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
        $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
            -ExecutionTimeLimit ([TimeSpan]::Zero)
        Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal `
            -Settings $settings -Force | Out-Null
        return
    }

    Write-Log 'Starting cloudbase-init'
    Set-Service -Name 'cloudbase-init' -StartupType Automatic
    Start-Service -Name 'cloudbase-init'
    if ($WaitForReprovisioning) {
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false
    }
} catch {
    Write-Log "Failed: $_"
    throw
}
