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

"""Exercise Photon's package transactions with real tdnf and fixture RPMs."""

import json
import pathlib
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest

import jinja2
import yaml


ROOT = pathlib.Path(__file__).resolve().parents[1]
BOOTSTRAP = {"cloud-init", "open-vm-tools", "openssh-server", "python3", "sudo"}
# Photon 5 snapshots omit these packages from subrelease 91 onward.
DEPRECATED = {"bridge-utils", "python3-netifaces", "rng-tools", "unzip"}


def repo_config(repo_id, path, enabled, snapshot=None):
    config = (
        f"[{repo_id}]\nname=Photon fixture\nbaseurl={path.as_uri()}\n"
        f"enabled={int(enabled)}\ngpgcheck=0\n"
    )
    if snapshot:
        config += f"snapshot={snapshot.as_uri()}\n"
    return config


class PhotonPackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for command in ("tdnf", "rpm", "rpmbuild", "createrepo_c", "grep", "diff"):
            if not shutil.which(command):
                raise RuntimeError(
                    f"{command} is required; run these tests in a Photon container "
                    "as documented in docs/book/src/capi/providers/vsphere.md"
                )
        subprocess.run(
            ["grep", "--fixed-strings", "--version"],
            check=True, stdout=subprocess.DEVNULL,
        )
        version = subprocess.check_output(["tdnf", "--version"], text=True)
        cls.tdnf_version = tuple(
            int(part) for part in re.search(r"\d+\.\d+\.\d+", version)[0].split(".")
        )
        cls.scratch = tempfile.TemporaryDirectory(prefix="image-builder-photon-")
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.root = pathlib.Path(cls.scratch.name)
        cls.defaults = yaml.safe_load(
            (ROOT / "ansible/roles/node/defaults/main.yml").read_text()
        )
        cls.goss = yaml.safe_load((ROOT / "packer/goss/goss-vars.yaml").read_text())
        cls.tasks = yaml.safe_load(
            (ROOT / "ansible/roles/setup/tasks/photon.yml").read_text()
        )
        cls.provider_tasks = [
            task for task in yaml.safe_load(
                (ROOT / "ansible/roles/providers/tasks/vmware-photon.yml").read_text()
            )
            if task.get("ansible.builtin.command", "").startswith("tdnf ")
        ]
        cls.kickstarts = {
            version: json.loads(
                (ROOT / f"packer/ova/linux/photon/http/{version}/ks.json.tmpl").read_text()
            )["packages"]
            for version in ("4", "5")
        }
        names = BOOTSTRAP | DEPRECATED | {
            "alternatives", "cloud-utils", "photon-repos", "repo-probe", "toybox"
        }
        for version in ("4", "5"):
            names.update(cls.kickstarts[version])
            names.update(cls.defaults[f"photon_{version}_rpms"])
        names.update(cls.defaults["common_photon_rpms"])
        names.update(cls.defaults["common_virt_photon_rpms"])
        cls.legacy = cls.build_repo("legacy", names - {"hostname"}, False)
        cls.current = cls.build_repo("current", names, True)
        # The default updates repo advertises an older repo RPM whose config
        # disables itself when it replaces the newer public-base repo RPM.
        cls.primary = cls.build_repo("primary", names, True, repo_version=3)
        cls.updates = cls.build_repo("updates", names, True, repo_version=2)

    @classmethod
    def split_repo_configs(cls, updates_enabled):
        return {
            "photon": repo_config(
                "photon", cls.root / "primary/RPMS/noarch", False
            ),
            "photon-updates": repo_config(
                "photon-updates", cls.root / "updates/RPMS/noarch", updates_enabled
            ),
        }

    @classmethod
    def build_repo(cls, name, names, current, repo_version=None):
        build = cls.root / name
        build.mkdir()
        configs = (
            cls.split_repo_configs(updates_enabled=repo_version == 3)
            if repo_version is not None else {}
        )
        spec = [
            "Name: image-builder-photon-fixture",
            "Version: 1",
            "Release: 1",
            "Summary: Photon package transition fixtures",
            "License: Apache-2.0",
            "BuildArch: noarch",
            "%description",
            "GA dependencies, network-tool replacements and repository configuration.",
        ]
        for package in sorted(names):
            updated = current and package in {
                "cloud-init", "open-vm-tools", "hostname", "toybox", "net-tools"
            }
            version = 2 if updated else 1
            if package == "photon-repos" and repo_version is not None:
                version = repo_version
            spec.extend([
                f"%package -n {package}",
                f"Summary: {package} fixture",
                f"Version: {version}",
            ])
            if package in {"cloud-init", "open-vm-tools"}:
                spec.append(f"Requires: {'hostname' if current else 'net-tools'}")
            if package == "cloud-init":
                spec.append("Requires: python3")
            if updated and package in {"hostname", "toybox"}:
                spec.append("Conflicts: net-tools")
            if updated and package == "net-tools":
                spec.append("Conflicts: hostname")
            spec.extend([f"%description -n {package}", f"{package} fixture."])
        if configs:
            spec.append("%install")
            for repo_id, content in configs.items():
                source = build / f"{repo_id}.repo"
                source.write_text(content)
                spec.append(
                    f"install -Dm0644 {shlex.quote(str(source))} "
                    f"%{{buildroot}}/etc/yum.repos.d/{repo_id}.repo"
                )
        spec.append("%files")
        for package in sorted(names):
            spec.append(f"%files -n {package}")
            if package == "photon-repos":
                spec.extend(
                    f"%config(noreplace) /etc/yum.repos.d/{repo_id}.repo"
                    for repo_id in configs
                )
        spec_path = build / "fixtures.spec"
        spec_path.write_text("\n".join(spec) + "\n")
        subprocess.run(
            ["rpmbuild", "-bb", "--define", f"_topdir {build}", str(spec_path)],
            check=True, stdout=subprocess.DEVNULL,
        )
        repo = build / "RPMS/noarch"
        subprocess.run(
            ["createrepo_c", str(repo)], check=True, stdout=subprocess.DEVNULL,
        )
        return repo

    def setUp(self):
        self.work = tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(self.work.cleanup)
        self.installroot = pathlib.Path(self.work.name) / "system"
        self.installroot.mkdir()
        self.repos = pathlib.Path(self.work.name) / "repos"
        self.repos.mkdir()
        self.use_repo(self.legacy)

    def use_repo(self, path, repo_id="photon", snapshot=None):
        (self.repos / f"{repo_id}.repo").write_text(
            repo_config(repo_id, path, True, snapshot)
        )

    def use_current_snapshot(self):
        # Photon snapshot lists pin the cumulative repo to NAME=VERSION-RELEASE.
        packages = subprocess.check_output(
            ["rpm", "-qp", "--qf", "%{NAME}=%{VERSION}-%{RELEASE}\n",
             *map(str, self.current.glob("*.rpm"))],
            text=True,
        ).splitlines()
        snapshot = pathlib.Path(self.work.name) / "snapshot.list"
        snapshot.write_text("".join(
            f"{package}\n" for package in packages
            if package.split("=")[0] not in DEPRECATED
        ))
        self.use_repo(self.current, snapshot=snapshot)

    def tdnf(self, *args, check=True):
        result = subprocess.run(
            [
                "tdnf", "--installroot", str(self.installroot), "--releasever=5.0",
                f"--setopt=reposdir={self.repos}", *args,
            ],
            capture_output=True, text=True,
        )
        if check:
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        return result

    def installed(self):
        return set(subprocess.check_output(
            ["rpm", "--root", str(self.installroot), "-qa", "--qf", "%{NAME}\n"],
            text=True,
        ).splitlines())

    def installed_version(self, package):
        return subprocess.check_output(
            ["rpm", "--root", str(self.installroot), "-q", "--qf", "%{VERSION}", package],
            text=True,
        )

    def bootstrap(self, version):
        self.tdnf("install", "-y", *self.kickstarts[version], "toybox")
        self.assertLessEqual(BOOTSTRAP, self.installed())

    def run_setup_packages(self, version, disable_public_repos=False):
        environment = jinja2.Environment(undefined=jinja2.StrictUndefined)
        environment.filters["bool"] = bool
        variables = {
            **self.defaults,
            "ansible_facts": {"distribution_major_version": version},
            "disable_public_repos": disable_public_repos,
            "extra_rpms": "",
            "rpms": (
                self.defaults["common_photon_rpms"]
                + self.defaults[f"photon_{version}_rpms"]
                + self.defaults["common_virt_photon_rpms"]
            ),
        }
        for task in self.tasks + self.provider_tasks:
            condition = task.get("when")
            if condition and not environment.compile_expression(condition)(**variables):
                continue
            for key, value in task.get("ansible.builtin.set_fact", {}).items():
                variables[key] = environment.from_string(value).render(**variables)
            task_variables = {
                **variables,
                **{
                    key: environment.from_string(value).render(**variables)
                    for key, value in task.get("vars", {}).items()
                },
            }
            command = task.get("ansible.builtin.command")
            if command:
                self.tdnf(*shlex.split(
                    environment.from_string(command).render(**task_variables)
                )[1:])
                self.assertLessEqual(
                    BOOTSTRAP, self.installed(),
                    f"Bootstrap packages were removed by {task['name']}",
                )
        photon = self.goss["photon"]
        expected = {*photon["common-package"], *photon["ova"]["package"]}
        for component in photon["ova"]["os_version"]:
            if component["distro_version"] == version:
                expected.update(component["package"])
        self.assertLessEqual(expected, self.installed())

    def test_ga_photon_5_migrates_without_removing_bootstrap_packages(self):
        self.bootstrap("5")
        self.assertIn("net-tools", self.installed())
        self.use_repo(self.current)
        self.run_setup_packages("5")
        self.assertNotIn("net-tools", self.installed())
        self.run_setup_packages("5")

    def test_current_photon_5_kickstart_and_setup_are_compatible(self):
        self.use_current_snapshot()
        self.bootstrap("5")
        self.run_setup_packages("5")
        self.assertNotIn("net-tools", self.installed())

    def test_photon_5_snapshot_erases_deprecated_packages(self):
        if self.tdnf_version < (3, 6, 1):
            self.skipTest("tdnf snapshots require tdnf 3.6.1 or later")
        self.bootstrap("5")
        self.tdnf("install", "-y", *DEPRECATED)
        self.use_current_snapshot()

        self.run_setup_packages("5")
        self.assertFalse(DEPRECATED & self.installed())

    def test_photon_4_keeps_net_tools_and_needs_no_hostname_package(self):
        self.bootstrap("4")
        self.run_setup_packages("4")
        self.assertIn("net-tools", self.installed())
        self.assertNotIn("hostname", self.installed())

    def test_photon_5_keeps_refreshed_public_repositories_available(self):
        self.bootstrap("5")
        self.repos = self.installroot / "etc/yum.repos.d"
        self.repos.mkdir(parents=True, exist_ok=True)
        for repo_id, content in self.split_repo_configs(updates_enabled=True).items():
            (self.repos / f"{repo_id}.repo").write_text(content)

        self.run_setup_packages("5")
        self.assertEqual("3", self.installed_version("photon-repos"))
        self.tdnf("install", "-y", "repo-probe")

    def test_private_photon_5_repository_package_still_synchronizes(self):
        self.bootstrap("5")
        self.repos = self.installroot / "etc/yum.repos.d"
        self.repos.mkdir(parents=True, exist_ok=True)
        self.use_repo(self.updates, repo_id="private-photon")

        self.run_setup_packages("5", disable_public_repos=True)
        self.assertEqual("2", self.installed_version("photon-repos"))
        self.tdnf("install", "-y", "repo-probe")

    def test_old_and_new_network_packages_cannot_be_requested_together(self):
        self.bootstrap("5")
        self.use_repo(self.current)
        result = self.tdnf(
            "install", "-y", "--refresh", "net-tools", "hostname", "toybox",
            "cloud-init", "open-vm-tools", check=False,
        )
        self.assertNotEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertLessEqual(BOOTSTRAP, self.installed())


if __name__ == "__main__":
    unittest.main()
