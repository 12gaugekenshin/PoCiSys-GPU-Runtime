# PoCiSys GPU Runtime

PoCiSys GPU Runtime is a GitHub-ready umbrelOS Community App Store for the
specific PoCiSys server running an NVIDIA Tesla P100 PCIe 16 GB.

It follows the same proven repository structure as PoCiSys Hash Monitor:

```text
umbrel-app-store.yml
pocisys-gpu-runtime/
  umbrel-app.yml
  docker-compose.yml
  bootstrap.sh
  status_server.py
  icon.svg
  web/
```

## What it does

- Leaves the existing CPU Ollama app and PoCiSys Hash Monitor untouched.
- Runs one isolated privileged container for the GPU driver and Ollama.
- Builds NVIDIA's proprietary 550.163.01 module against the running host kernel.
- Verifies NVIDIA's official installer with its published SHA-256 checksum.
- Detaches only the compute-only P100 from `nouveau`.
- Rebinds the P100 to `nouveau` if driver compilation or validation fails.
- Starts Ollama only after `nvidia-smi` successfully validates the card.
- Stops Ollama at a conservative 82 °C P100 safety threshold.
- Keeps models, driver downloads, and logs on the existing SATA-backed
  `hermes-agent-ssd` Docker volume.
- Exposes a read-only status dashboard through Umbrel's authenticated app proxy.
- Exposes Ollama only on Umbrel's private app network at:

  ```text
  http://pocisys-gpu-runtime_runtime_1:11434
  ```

## Exact first-release requirements

- x86-64 umbrelOS host
- NVIDIA Tesla P100 PCIe 16 GB (`10de:15f8`)
- Matching kernel headers already present under `/usr/src`
- Secure Boot disabled
- Working P100 forced-air cooling
- Existing external Docker volume named `hermes-agent-ssd`
- Internet access on first start for the NVIDIA and Ollama downloads

This is intentionally a narrow first release. It refuses to detach an
unexpected NVIDIA device or a display-class GPU.

## Install

1. Upload this repository to:

   ```text
   https://github.com/12gaugekenshin/PoCiSys-GPU-Runtime
   ```

2. Create the immutable Git tag `v0.1.1` from the uploaded commit. The
   privileged runtime intentionally downloads its code from this tag rather
   than mutable `main`.
3. Add that repository as an Umbrel Community App Store.
4. Install **PoCiSys GPU Runtime**.
5. Open its dashboard and wait for `READY`.

The first start downloads roughly 235 MB of NVIDIA driver data plus the pinned
Ollama Linux runtime (approximately 1.4 GB), verifies both published SHA-256
digests, and compiles the driver. Several minutes is normal. Do not reboot
during the initial build.

## First validation

Do not move Hermes to the local provider immediately. Confirm:

1. The status page reports `READY`.
2. The device is `Tesla P100-PCIE-16GB`.
3. Temperature, power, and 16 GB VRAM are visible.
4. A small 7B/8B quantized model can be installed and tested.
5. The runtime returns to `READY` after one controlled umbrelOS reboot.

Only then configure Hermes to use:

```text
http://pocisys-gpu-runtime_runtime_1:11434
```

Keep the current Codex provider and the official CPU Ollama app configured as
fallbacks during the beta.

## Persistent data

The external `hermes-agent-ssd` volume is mounted at `/agent-storage`. This app
uses:

```text
/agent-storage/pocisys-gpu-runtime/
  cache/
  logs/
  models/
```

Uninstalling the app does not delete that external SATA-backed data.

## Safety and rollback

The runtime does **not**:

- enable Rugix whole-root persistence;
- install packages into the umbrelOS host root;
- replace Docker's runtime;
- modify bootloader or initramfs configuration;
- change the AMD integrated graphics configuration;
- modify Hash Monitor, Hermes, or the official Ollama app.

If initialization fails after detaching the compute-only P100, the bootstrap
unloads any partially loaded NVIDIA modules and attempts to return the card to
the host `nouveau` driver. Removing the app and rebooting restores umbrelOS's
normal baseline.

## Beta limitation

This design deliberately loads a proprietary kernel module from a privileged
container because umbrelOS's Rugix root overlay discards ordinary host package
installation at reboot. Treat v0.1.1 as hardware-specific beta software. It
must be validated on the target host before becoming Hermes's default provider.

Built by [12GaugeKenshin](https://github.com/12gaugekenshin) with PoCiSys.
