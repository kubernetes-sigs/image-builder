# Building Images for Oracle Cloud Infrastructure (OCI)

## Prerequisites

- An OCI account
- [The OCI plugin for Packer supports three options for authentication](https://www.packer.io/docs/builders/oracle/oci#authentication)
  . You may use any of these options when building the Cluster API images.

## Building Images

The build [prerequisites](../capi.md#prerequisites) for using `image-builder` for
building OCI images are managed by running the following command from images/capi directory.

```bash
make deps-oci
```

From the `images/capi` directory, run `make build-oci-<OS>` where `<OS>` is
the desired operating system. The available choices are listed via `make help`.

### Configuration

In addition to the configuration found in `images/capi/packer/config`, the `oci`
directory includes several JSON files that define the default configuration for
the different operating systems.

| File | Description |
|------|-------------|
| `almalinux-9.json` | The settings for the AlmaLinux 9 image. Requires `base_image_ocid` (see below) |
| `oracle-linux-9.json` | The settings for the Oracle Linux 9 image |
| `ubuntu-2204.json` | The settings for the Ubuntu 22.04 image |
| `windows-2019.json` | The settings for the Windows Server 2019 image |
| `windows-2022.json` | The settings for the Windows Server 2022 image |

#### Common options

This table lists several common options that a user must set via
`PACKER_VAR_FILES` to customize their build behavior.  This is not an exhaustive
list, and greater explanation can be found in the
[Packer documentation for the OCI builder](https://www.packer.io/docs/builders/oracle/oci#required-configuration-parameters).

| Variable | Description | Default | Mandatory |
|----------|-------------|---------|---------|
| `base_image_ocid` | The OCID of an existing image to build upon. | | No |
| `compartment_ocid` | The OCID of the compartment that the instance will run in. |  | Yes |
| `subnet_ocid` |  The OCID of the subnet within which a new instance is launched and provisioned. |  | Yes |
| `availability_domain` | The name of the Availability Domain within which a new instance is launched and provisioned. The names of the Availability Domains have a prefix that is specific to your tenancy. |  | Yes |
| `shape` | An OCI region. Overrides value provided by the OCI config file if present. This cannot be used along with the use_instance_principals key. | `VM.Standard.E4.Flex` | No |
| `instance_options_are_legacy_imds_endpoints_disabled` | Whether to disable legacy IMDS endpoints on launched build instances. | `true` | No |

#### Steps to create Packer VAR file

Create a file with the following contents and name it as `oci.json`

```json
{
  "compartment_ocid": "Fill compartment OCID here",
  "subnet_ocid": "Fill Subnet OCID here",
  "availability_domain": "Fill Availability Domain here"
}
```

#### Example make command with Packer VAR file

```bash
PACKER_VAR_FILES=oci.json make build-oci-oracle-linux-9
```

#### Build an AlmaLinux 9 image

AlmaLinux is not offered as an OCI platform image, so the OCI builder cannot
discover a base image by name. Set `base_image_ocid` in your `oci.json` to the
OCID of an AlmaLinux 9 image (Marketplace or imported custom image), then run:

```bash
PACKER_VAR_FILES=oci.json make build-oci-almalinux-9
```

#### Build an Arm based image

Building an Arm based image requires some overrides to use the correct installation files . An example for an
`oci.json` file  for Arm is shown below. The parameters for containerd, crictl and Kubernetes
has to point to the corresponding URL for Arm. The containerd SHA can be changed appropriately, the containerd version
is defined in images/capi/packer/config/containerd.json.

```json
{
  "compartment_ocid": "Fill compartment OCID here",
  "subnet_ocid": "Fill Subnet OCID here",
  "availability_domain": "Fill Availability Domain here",
  "shape": "VM.Standard.A1.Flex",
  "kubernetes_rpm_repo": "https://packages.cloud.google.com/yum/repos/kubernetes-el7-aarch64",
}
```

### Building a Windows image

> For Windows Server 2019, follow the bare metal build example below. See the
> [OCI Windows Server 2019 image documentation](https://docs.oracle.com/iaas/images/image/ffa1ec8d-694e-4df7-b5ec-3e8061a7ecdf/).

> NOTE: It is important to make sure the shape used at image build time is used when launching an instance.
>
> Example: If `BM.Standard2.52` is used to build, then only `BM.Standard2.52` can be used for the newly
> created image.

#### Windows environment variables

| Variable | Description | Default | Mandatory |
|----------|-------------|---------|---------|
| `OPC_USER_PASSWORD` | The password to set the OPC user to when creating the image. This will be used for accessing instances using this image. |  | Yes |

> NOTE: Your new password must be at least 12 characters long and must comply with
[Microsoft's password policy](https://learn.microsoft.com/previous-versions/windows/it-pro/windows-server-2012-R2-and-2012/hh994562(v=ws.11)).
If the password doesn't comply WinRM will fail to connect to the instance since the
password failed to be updated.

The Windows build writes the WinRM password to a private temporary file and
removes the file when Packer exits. Validation uses the checked-in bootstrap
template and does not need the password.

#### Build a Windows Server 2022 image

This recipe has been tested on OCI virtual machines (VMs). Set `base_image_ocid`
to an Oracle-provided Windows Server 2022 Standard platform image for your
target VM shape.

Leave `cloudbase_init_url` empty to keep the Cloudbase-Init installation that
Oracle ships with the platform image. Restrict access to the image's WinRM
HTTPS listener (TCP 5986) with OCI network security rules.

Run this command from `images/capi` with your OCI settings.

```bash
PACKER_VAR_FILES=oci.json make build-oci-windows-2022
```

##### Start kubelet after a reboot

The image sets the kubelet service to `Manual`. During `kubeadm join`, kubeadm
starts kubelet for the current boot. The CAPOCI `windows-calico-vm` flavor
configures kubelet to start after containerd is ready on subsequent boots.
If you use another bootstrap method, configure equivalent startup behavior.

##### Customize Cloudbase-Init

The recipe skips the shared Ansible role that writes the Cloudbase-Init
configuration. Packer accepts the following overrides, but the Windows Server
2022 recipe ignores them.

- `cloudbase_init_version`, `cloudbase_plugins`, and `cloudbase_plugins_unattend`
- `cloudbase_metadata_services` and `cloudbase_metadata_services_unattend`
- `cloudbase_logging_serial_port`, `cloudbase_real_time_clock_utc`, and
  `netbios_host_name_compatibility`

To change settings such as plugins or logging, edit
`Cloudbase Solutions\Cloudbase-Init\conf\cloudbase-init.conf` under Program Files
in a custom Ansible role. Pass the role through `ansible_user_vars` or
`ansible_extra_vars`, for example `"ansible_user_vars": "node_custom_roles_post=my_role"`.
The OCI startup role runs last and sets `metadata_services` to Oracle's
`OracleCloudService` provider for IMDSv2.

On boot, a scheduled task waits for OCI metadata before starting Cloudbase-Init.
The task logs to `Cloudbase Solutions\Cloudbase-Init\log\oci-startup.log` under
Program Files.

#### Build a Windows Server 2019 image

The following example JSON would use the [Windows Server 2019 Datacenter Edition BM E4 image in the us-ashburn-1 region](https://docs.oracle.com/iaas/images/image/ffa1ec8d-694e-4df7-b5ec-3e8061a7ecdf/).

```json
{
  "build_name": "windows",
  "base_image_ocid": "<image_OCID>",
  "ocpus": "128",
  "shape": "BM.Standard.E4.128",
  "region": "us-ashburn-1",
  "compartment_ocid": "Fill compartment OCID here",
  "subnet_ocid": "Fill Subnet OCID here",
  "availability_domain": "Fill Availability Domain here"
}
```
