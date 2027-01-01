#!/usr/bin/env python3

# Copyright 2026 The Kubernetes Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from pathlib import Path
import unittest

from ansible.parsing.dataloader import DataLoader
from ansible.template import Templar


TASKS = Path(__file__).resolve().parents[1] / "ansible/roles/node/tasks"


class NodeRoleOptionsTests(unittest.TestCase):
    def test_string_extra_vars_control_node_configuration(self):
        loader = DataLoader()
        for distro, option, paths in (
            (
                "flatcar", "disable_flatcar_usb",
                ("/etc/modprobe.d", "/etc/modprobe.d/blacklist.conf"),
            ),
            (
                "photon", "leak_local_mdns_to_dns",
                ("/etc/systemd/network/10-cloud-init-nics.network",
                 "/etc/systemd/network/99-dhcp-en.network"),
            ),
        ):
            tasks = loader.load_from_file(
                str(TASKS / f"{distro}.yml"), trusted_as_template=True
            )
            conditions = {
                args.get("path", args.get("dest")): task.get("when", True)
                for task in tasks
                for args in task.values()
                if isinstance(args, dict) and ("path" in args or "dest" in args)
            }
            for value, enabled in (("false", False), ("yes", True)):
                templar = Templar(loader=loader, variables={option: value})
                for path in paths:
                    with self.subTest(option=option, value=value, path=path):
                        self.assertEqual(templar.evaluate_conditional(conditions[path]), enabled)


if __name__ == "__main__":
    unittest.main()
