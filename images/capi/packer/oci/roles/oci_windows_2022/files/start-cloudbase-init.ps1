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

$ErrorActionPreference = 'Stop'
$logPath = Join-Path $PSScriptRoot '..\log\oci-startup.log'

function Write-Log([string]$Message) {
  Add-Content -LiteralPath $logPath -Value ('{0:o} {1}' -f (Get-Date), $Message) -ErrorAction Continue
}

$lastMessage = $null
while ($true) {
  try {
    $id = Invoke-RestMethod -UseBasicParsing -TimeoutSec 5 `
      -Headers @{ Authorization = 'Bearer Oracle' } `
      -Uri 'http://169.254.169.254/opc/v2/instance/id'
    if (([string]$id).Trim('"') -like 'ocid1.instance.*') { break }
    $message = 'instance metadata returned an unexpected instance id'
  } catch {
    $message = $_.Exception.Message
  }
  if ($message -ne $lastMessage) {
    Write-Log "Waiting for OCI instance metadata: $message"
    $lastMessage = $message
  }
  Start-Sleep -Seconds 5
}

for ($attempt = 1; $attempt -le 3; $attempt++) {
  try {
    Start-Service -Name cloudbase-init
    Write-Log 'OCI metadata is reachable and Cloudbase-Init started'
    break
  } catch {
    Write-Log "Cloudbase-Init start attempt $attempt failed: $($_.Exception.Message)"
    if ($attempt -eq 3) { throw }
    Start-Sleep -Seconds 5
  }
}
