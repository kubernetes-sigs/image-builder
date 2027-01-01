# Building Images for Azure

These images are designed for use with [Cluster API Provider Azure](https://capz.sigs.k8s.io/introduction.html#what-is-the-cluster-api-provider-azure) (CAPZ). Learn more on using [custom images with CAPZ](https://capz.sigs.k8s.io/topics/custom-images.html).

## Prerequisites for Azure

- An Azure account
- The Azure CLI installed and configured
- Set environment variables for `AZURE_SUBSCRIPTION_ID`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`
- Set optional environment variables `RESOURCE_GROUP_NAME`, `BUILD_RESOURCE_GROUP_NAME`, `AZURE_LOCATION` & `GALLERY_NAME` to override the default values

## Building Images

The build [prerequisites](../capi.md#prerequisites) for using `image-builder` for
building Azure images are managed by running:

```bash
make deps-azure
```

### Building Managed Images in Shared Image Galleries

From the `images/capi` directory, run `make build-azure-sig-ubuntu-2204`

> If building the Windows images from a Mac there is a known issue with connectivity. Please see details on running [macOS with ansible](../windows/windows.md#macos-with-ansible).

### Hyper-V Generation 2 VHDs

Most of the images built from the `images/capi` directory for Azure will be Hyper-V Generation 1 images. There are also a few available configurations to build Generation 2 VMs. The naming pattern is identical to Generation 1 images, with `-gen2` appended to the end of the image name. For example:

```bash
# Generation 1 image
make build-azure-sig-ubuntu-2204

# Generation 2 image
make build-azure-sig-ubuntu-2204-gen2
```

Azure Linux 4 is available as Gen2 only. Run `make build-azure-sig-azurelinux-4-gen2`
to build from the `microsoftazurelinux:azurelinux-4:4:latest` x64 Marketplace image.

The `pull-azure-sigs` presubmit temporarily excludes Flatcar Generation 1 and
Generation 2 builds because the CI subscription fails Azure Marketplace
eligibility checks. See [kubernetes-sigs/image-builder#2166](https://github.com/kubernetes-sigs/image-builder/issues/2166).
The build targets remain available for manual use:

```bash
make build-azure-sig-flatcar
make build-azure-sig-flatcar-gen2
```

For Windows Server 2025 with containerd:

```bash
make validate-azure-sig-windows-2025-containerd-gen2
make build-azure-sig-windows-2025-containerd-gen2
```

This uses the `MicrosoftWindowsServer:WindowsServer:2025-datacenter-core-smalldisk-g2`
Marketplace image and creates the `capi-windows-2025-gen2-containerd` gallery image
definition with Hyper-V generation `V2`. The existing Windows Server 2025 Gen1
target remains unchanged. This is a standard Gen2 image, not a Confidential VM image.
To use it with CAPZ, explicitly reference the published gallery image rather than
relying on the default Windows image selection.

### Confidential VM Images

Confidential VMs require specific generation 2 OS images. The naming pattern of those images includes the suffix `-cvm`. For example:

```bash
# Ubuntu 24.04 LTS for Confidential VMs
make build-azure-sig-ubuntu-2404-cvm

# Windows 2022 with containerd for Confindential VMs
make build-azure-sig-windows-2022-containerd-cvm
```

### Configuration
#### Common Azure options

This table lists several common options that a user may want to set via
`PACKER_VAR_FILES` to customize their build behavior.  This is not an exhaustive
list, and greater explanation can be found in the
[Packer documentation for the Azure ARM builder](https://developer.hashicorp.com/packer/plugins/builders/azure/arm).

| Variable | Description | Default |
|----------|-------------|---------|
| `community_gallery_image_id` | Use image from a Community gallery as a base image instead of default one from the marketplace. Depending on the target distro, fields like `image_offer` etc. might need to be explicitly emptied. | `""` |
| `debug_tools` | Set to `true` to install the `az` command-line tool for troubleshooting and debugging purposes. By default, `az` is not installed. | `""` |
| `direct_shared_gallery_image_id` | Use image from Directly shared gallery as a base image instead of default one from the marketplace. Depending on the target distro, fields like `image_offer` etc. might need to be explicitly emptied. | `""` |
| `private_virtual_network_with_public_ip` | This value allows you to set a virtual_network_name and obtain a public IP. If this value is not set and virtual_network_name is defined Packer is only allowed to be executed from a host on the same subnet / virtual network. | `""` |
| `virtual_network_name` | Use a pre-existing virtual network for the VM. This option enables private communication with the VM, no public IP address is used or provisioned (unless you set private_virtual_network_with_public_ip). | `""` |
| `virtual_network_resource_group_name` | If virtual_network_name is set, this value may also be set. If virtual_network_name is set, and this value is not set the builder attempts to determine the resource group containing the virtual network. If the resource group cannot be found, or it cannot be disambiguated, this value should be set. | `""` |
| `virtual_network_subnet_name` | If virtual_network_name is set, this value may also be set. If virtual_network_name is set, and this value is not set the builder attempts to determine the subnet to use with the virtual network. If the subnet cannot be found, or it cannot be disambiguated, this value should be set. | `""` |

## Developer

If you are adding features to image builder than it is sometimes useful to work with the images directly. This section gives some tips.

### Testing CI authentication

From the repository root, run the Azure CI orchestration regression tests with
Python 3.9 or later and Bash 4 or later on `PATH`:

```bash
python3 -m unittest discover -s images/capi/scripts -p 'ci_azure_e2e_test.py'
```

These tests run the CI script with fake Azure CLI and build commands to check
authentication isolation and failure handling. They do not require Azure
credentials or build images. The `Test Azure CI orchestration` workflow also
runs them when the CI script, credential parser, or tests change.

### Debugging Packer scripts
There are several ways to debug Packer scripts: https://developer.hashicorp.com/packer/docs/debugging
