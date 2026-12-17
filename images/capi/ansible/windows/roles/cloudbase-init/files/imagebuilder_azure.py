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

"""cloudbase-init metadata service for VMs that Azure has provisioned.

The Azure provisioning agent saves the VM's custom data to
C:\\AzureData\\CustomData.bin and then ejects the provisioning ISO that
cloudbase-init's AzureService reads. This service reads the custom data from
that file, and the instance ID and hostname from the Azure Instance Metadata
Service (IMDS). It doesn't report provisioning status: the agent does.
"""

import json
import os
import time
import urllib.error
import urllib.request

from cloudbaseinit.metadata.services import base
from oslo_log import log as oslo_logging

LOG = oslo_logging.getLogger(__name__)

IMDS_URL = 'http://169.254.169.254/metadata/'
IMDS_COMPUTE_PATH = 'instance/compute?api-version=2021-02-01'
IMDS_TIMEOUT_SECONDS = 10
IMDS_LOAD_TIMEOUT_SECONDS = 300
IMDS_RETRY_INTERVAL_SECONDS = 5
CUSTOM_DATA_PATH = os.path.join(
    os.environ.get('SystemDrive', 'C:') + '\\', 'AzureData', 'CustomData.bin')

# IMDS must be reached directly, never through a proxy.
_IMDS_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class AzureCustomDataService(base.BaseMetadataService):

    def _get_data(self, path):
        request = urllib.request.Request(
            IMDS_URL + path, headers={'Metadata': 'true'})
        try:
            with _IMDS_OPENER.open(
                    request, timeout=IMDS_TIMEOUT_SECONDS) as response:
                return response.read()
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                raise base.NotExistingMetadataException()
            raise

    def _get_compute(self):
        return json.loads(
            self._get_cache_data(IMDS_COMPUTE_PATH, decode=True))

    def load(self):
        super(AzureCustomDataService, self).load()
        # Without a metadata service, cloudbase-init skips the user data. Azure
        # asks clients to retry some IMDS errors, such as 410, for up to 70 s.
        deadline = time.monotonic() + IMDS_LOAD_TIMEOUT_SECONDS
        while True:
            try:
                self._get_compute()
                return True
            except Exception as ex:
                if time.monotonic() >= deadline:
                    LOG.exception(ex)
                    return False
                LOG.warning('IMDS request failed, retrying: %s', ex)
                time.sleep(IMDS_RETRY_INTERVAL_SECONDS)

    def get_instance_id(self):
        return self._get_compute()['vmId']

    def get_host_name(self):
        return self._get_compute()['osProfile']['computerName']

    def get_user_data(self):
        try:
            with open(CUSTOM_DATA_PATH, 'rb') as stream:
                return stream.read()
        except FileNotFoundError:
            raise base.NotExistingMetadataException()
