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

import itertools
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


NODE = Path(__file__).resolve().parents[1] / "ansible/roles/node"


class AzureLinuxSetupTests(unittest.TestCase):
    def test_setup_dependencies(self):
        x64 = "{{ common_rpms + rh8_rpms + common_virt_rpms }}"
        arm64 = "{{ common_rpms }}"
        v3 = "{{ common_rpms + azurelinux_rpms + common_virt_rpms }}"
        v4 = "{{ common_rpms + azurelinux4_rpms + common_virt_rpms }}"
        hosts = {}
        for distro, arch in itertools.product(
            ("Azure Linux", "Microsoft Azure Linux", "Rocky"), ("x86_64", "aarch64")
        ):
            generic = x64 if arch == "x86_64" else arm64
            cases = [("9", [generic])] if distro == "Rocky" else [
                ("3", [generic, v3]), ("4", [v4]), ("5", [v4]),
            ]
            for major, expected in cases:
                hosts[f"{distro.replace(' ', '_')}_{major}_{arch}"] = {
                    "distro_facts": {"distribution": distro, "distribution_major_version": major, "architecture": arch},
                    "expected": expected,
                }

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            node = root / "roles/node"
            node.mkdir(parents=True)
            (node / "meta").symlink_to(NODE / "meta")
            (node / "defaults").symlink_to(NODE / "defaults")
            # Run the actual dependencies, but record each RPM list instead of installing it.
            setup = root / "roles/setup/tasks"
            setup.mkdir(parents=True)
            (setup / "main.yml").write_text(json.dumps([{
                "ansible.builtin.set_fact": {"runs": "{{ runs | default([]) + [rpms] }}"},
            }]))
            (root / "hosts.yml").write_text(json.dumps({"all": {"hosts": hosts}}))
            (root / "test.yml").write_text(json.dumps([{
                "hosts": "all", "connection": "local", "gather_facts": False,
                "vars": {"packer_builder_type": "azure-arm"},
                "pre_tasks": [{"ansible.builtin.set_fact": {"ansible_facts": "{{ distro_facts }}"}}],
                "roles": ["node"],
                "tasks": [{"ansible.builtin.assert": {"that": "runs == expected"}}],
            }]))
            result = subprocess.run(
                ["ansible-playbook", "-i", "hosts.yml", "test.yml"], cwd=root,
                capture_output=True, text=True, timeout=60, check=False,
            )
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
