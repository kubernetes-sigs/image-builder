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

param([switch]$PrepareCloudbaseInit)

if ($PrepareCloudbaseInit) {
  $ErrorActionPreference = 'Stop'
  $taskName = 'Start OCI Cloudbase-Init'
  $task = Get-ScheduledTask -TaskName $taskName
  if ($task.State -ne 'Disabled') { throw 'Cloudbase-Init boot task was enabled during the build' }
  if ((Get-Service cloudbase-init).Status -ne 'Stopped') { throw 'Cloudbase-Init is running before sysprep' }

  $logs = Join-Path $env:ProgramFiles 'Cloudbase Solutions\Cloudbase-Init\log'
  Get-ChildItem -LiteralPath $logs -File | Remove-Item -Force
  $state = 'HKLM:\SOFTWARE\Cloudbase Solutions\Cloudbase-Init'
  if (Test-Path -LiteralPath $state) {
    Get-ChildItem -LiteralPath $state | Where-Object PSChildName -Like 'ocid1.instance.*' | Remove-Item -Recurse -Force
  }

  $task | Enable-ScheduledTask | Out-Null
  if ((Get-ScheduledTask -TaskName $taskName).State -ne 'Ready') { throw 'Cloudbase-Init boot task is not ready' }
  Write-Output 'Verified Cloudbase-Init was stopped and enabled its boot task for the captured image'
}

if( Test-Path $Env:SystemRoot\system32\Sysprep\unattend.xml ) {
  Remove-Item $Env:SystemRoot\system32\Sysprep\unattend.xml -Force
}

$unattendedXml = "$ENV:ProgramFiles\Cloudbase Solutions\Cloudbase-Init\conf\Unattend.xml"
$FileExists = Test-Path $unattendedXml
If ($FileExists -eq $True) {
  # Use the Cloudbase-init provided unattend file during install
  Write-Output "Using cloudbase-init unattend file for sysprep: $unattendedXml"
  & $Env:SystemRoot\System32\Sysprep\Sysprep.exe /oobe /generalize /mode:vm /quit /quiet /unattend:$unattendedXml
}else {
  & $Env:SystemRoot\System32\Sysprep\Sysprep.exe /oobe /generalize /mode:vm /quit /quiet
}

# Wait for the image to be reset
while($true) {
  $imageState = (Get-ItemProperty HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Setup\State).ImageState
  Write-Output $imageState
  if ($imageState -eq 'IMAGE_STATE_GENERALIZE_RESEAL_TO_OOBE') { break }
  Start-Sleep -s 5
}

Write-Output '>>> Sysprep complete ...'
