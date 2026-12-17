# Copyright 2020 The Kubernetes Authors.

# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at

# http://www.apache.org/licenses/LICENSE-2.0

# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# Modified from https://docs.microsoft.com/en-us/azure/virtual-machines/linux/image-builder-troubleshoot#sysprep-command-windows
# The Windows Azure Guest Agent is required for sysprep: https://www.packer.io/docs/builders/azure/arm#windows
Write-Output '>>> Waiting for GA Service (RdAgent) to start ...'
while ((Get-Service RdAgent).Status -ne 'Running') { Start-Sleep -s 5 }
$telemetryService = Get-Service WindowsAzureTelemetryService -ErrorAction SilentlyContinue
if ($telemetryService) {
  Write-Output '>>> Waiting for GA Service (WindowsAzureTelemetryService) to start ...'
  while ($telemetryService.Status -ne 'Running') { Start-Sleep -s 5; $telemetryService.Refresh() }
} else {
  Write-Output '>>> GA Service (WindowsAzureTelemetryService) not installed, skipping ...'
}
Write-Output '>>> Waiting for GA Service (WindowsAzureGuestAgent) to start ...'
while ((Get-Service WindowsAzureGuestAgent).Status -ne 'Running') { Start-Sleep -s 5 }
# Sysprep leaves the built-in Administrator flagged "must change password at next
# logon", which hangs Azure first-boot OOBE and causes intermittent
# OSProvisioningTimedOut. Disable it (its normal Azure state) and stop the packer
# user's password expiring during a slow validation.
Write-Output '>>> Preparing built-in accounts for generalize ...'
net accounts /maxpwage:unlimited
Disable-LocalUser -Name Administrator -ErrorAction SilentlyContinue

Write-Output '>>> Sysprepping VM ...'
if( Test-Path $Env:SystemRoot\system32\Sysprep\unattend.xml ) {
  Remove-Item $Env:SystemRoot\system32\Sysprep\unattend.xml -Force
}

# Don't pass an answer file: Azure provisions generalized images with the one on
# its provisioning ISO, which runs the Azure provisioning agent. The agent also
# handles pre-provisioned VMs. Custom answer files aren't supported:
# https://learn.microsoft.com/azure/virtual-machines/generalize
# Remove the answer file and custom data cached when Azure provisioned this
# build VM, so that new VMs can't pick them up instead of their own.
Remove-Item -Path $Env:SystemRoot\Panther -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item -Path $Env:SystemDrive\AzureData -Recurse -Force -ErrorAction SilentlyContinue
foreach ($cached in "$Env:SystemRoot\Panther\unattend.xml", "$Env:SystemDrive\AzureData\CustomData.bin") {
  if (Test-Path $cached) {
    Write-Error "Couldn't remove $cached"
    exit 1
  }
}
& $Env:SystemRoot\System32\Sysprep\Sysprep.exe /oobe /generalize /mode:vm /quit /quiet

# Wait for the image to be reset
while($true) {
  $imageState = (Get-ItemProperty HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Setup\State).ImageState
  Write-Output $imageState
  if ($imageState -eq 'IMAGE_STATE_GENERALIZE_RESEAL_TO_OOBE') { break }
  Start-Sleep -s 5
}

Write-Output '>>> Sysprep complete ...'
