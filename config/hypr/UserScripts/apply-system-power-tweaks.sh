#!/usr/bin/env bash
# Root-level AC (Performance) vs Battery (Balanced) vs Low-Battery (Power-Saver) system tweaks
# Hardware: HP Laptop 15-fd0xxx | Intel i7-1355U (Raptor Lake-P) | Iris Xe | Debian 14 + TLP 1.10
# Run with: sudo ~/.config/hypr/UserScripts/apply-system-power-tweaks.sh
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
    echo "Please run with sudo: sudo $0" >&2
    exit 1
fi

echo "==> [1/5] Writing TLP 1.10 3-tier profile (/etc/tlp.d/01-custom.conf)..."
mkdir -p /etc/tlp.d
cat > /etc/tlp.d/01-custom.conf <<'EOF'
# Custom AC (PRF) / Battery (BAL) / Low-Battery Power-Saver (SAV) profile
# Hardware: HP Laptop 15-fd0xxx | Intel i7-1355U (Raptor Lake-P) | Iris Xe (100-1300 MHz)

# CPU governor, EPP, turbo boost, and performance cap
CPU_SCALING_GOVERNOR_ON_AC=performance
CPU_SCALING_GOVERNOR_ON_BAT=powersave
CPU_SCALING_GOVERNOR_ON_SAV=powersave

CPU_ENERGY_PERF_POLICY_ON_AC=performance
CPU_ENERGY_PERF_POLICY_ON_BAT=power
CPU_ENERGY_PERF_POLICY_ON_SAV=power

CPU_BOOST_ON_AC=1
CPU_BOOST_ON_BAT=0
CPU_BOOST_ON_SAV=0

CPU_HWP_DYN_BOOST_ON_AC=1
CPU_HWP_DYN_BOOST_ON_BAT=0
CPU_HWP_DYN_BOOST_ON_SAV=0

CPU_MAX_PERF_ON_AC=100
CPU_MAX_PERF_ON_BAT=65
CPU_MAX_PERF_ON_SAV=45

# Platform profile (if exposed by BIOS/ACPI)
PLATFORM_PROFILE_ON_AC=performance
PLATFORM_PROFILE_ON_BAT=low-power
PLATFORM_PROFILE_ON_SAV=low-power

# Intel Iris Xe GPU frequency limits & SLPC power profile (MHz: RPn=100, RP1=300, RP0=1300)
INTEL_GPU_MIN_FREQ_ON_AC=100
INTEL_GPU_MAX_FREQ_ON_AC=1300
INTEL_GPU_BOOST_FREQ_ON_AC=1300
INTEL_GPU_POWER_PROFILE_ON_AC=base

INTEL_GPU_MIN_FREQ_ON_BAT=100
INTEL_GPU_MAX_FREQ_ON_BAT=650
INTEL_GPU_BOOST_FREQ_ON_BAT=700
INTEL_GPU_POWER_PROFILE_ON_BAT=power_saving

INTEL_GPU_MIN_FREQ_ON_SAV=100
INTEL_GPU_MAX_FREQ_ON_SAV=500
INTEL_GPU_BOOST_FREQ_ON_SAV=500
INTEL_GPU_POWER_PROFILE_ON_SAV=power_saving

# PCIe ASPM & runtime PM
PCIE_ASPM_ON_AC=performance
PCIE_ASPM_ON_BAT=powersupersave
PCIE_ASPM_ON_SAV=powersupersave

RUNTIME_PM_ON_AC=on
RUNTIME_PM_ON_BAT=auto
RUNTIME_PM_ON_SAV=auto

# Wi-Fi power saving & auto-disable unused Bluetooth on battery
WIFI_PWR_ON_AC=off
WIFI_PWR_ON_BAT=on
WIFI_PWR_ON_SAV=on
DEVICES_TO_DISABLE_ON_BAT_NOT_IN_USE="bluetooth"

# Audio & USB power saving
SOUND_POWER_SAVE_ON_AC=0
SOUND_POWER_SAVE_ON_BAT=1
SOUND_POWER_SAVE_ON_SAV=1
SOUND_POWER_SAVE_CONTROLLER=Y
USB_AUTOSUSPEND=1
EOF

systemctl enable tlp.service tlp-pd.service >/dev/null 2>&1 || true
tlp start

echo "==> [2/5] Ensuring thermald is installed & active..."
if ! dpkg -s thermald >/dev/null 2>&1; then
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y thermald
fi
systemctl enable --now thermald.service

echo "==> [3/5] Switching Docker, libvirtd, and snapd to on-demand; disabling unused background services..."
# Docker -> socket-activated on demand
systemctl disable --now docker.service containerd.service 2>/dev/null || true
systemctl enable --now docker.socket

# libvirtd -> socket-activated on demand
systemctl disable --now libvirtd.service libvirt-guests.service 2>/dev/null || true
systemctl enable --now libvirtd.socket libvirtd-ro.socket libvirtd-admin.socket

# snapd -> socket-activated on demand (preserves existing snaps without keeping daemon running at idle)
systemctl disable --now snapd.service snapd.seeded.service 2>/dev/null || true
systemctl enable --now snapd.socket 2>/dev/null || true

# Unused always-on laptop services
systemctl disable --now apache2.service 2>/dev/null || true
systemctl disable --now ModemManager.service 2>/dev/null || true
systemctl disable --now switcheroo-control.service 2>/dev/null || true
systemctl disable --now avahi-daemon.service avahi-daemon.socket 2>/dev/null || true

echo "==> [4/5] Installing and enabling zram compressed RAM swap (zstd)..."
if ! dpkg -s systemd-zram-generator >/dev/null 2>&1; then
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y systemd-zram-generator
fi
cat > /etc/systemd/zram-generator.conf <<'EOF'
[zram0]
zram-size = min(ram / 2, 8192)
compression-algorithm = zstd
swap-priority = 100
EOF
systemctl daemon-reload
systemctl start systemd-zram-setup@zram0.service

echo "==> [5/5] Ensuring deep (S3) sleep default..."
if [[ -w /sys/power/mem_sleep ]] && grep -qw deep /sys/power/mem_sleep; then
    echo deep > /sys/power/mem_sleep || true
fi
if [[ -f /etc/default/grub ]]; then
    if ! grep -q 'mem_sleep_default=deep' /etc/default/grub; then
        cp -a /etc/default/grub /etc/default/grub.bak.power-tweaks
        sed -i 's/^GRUB_CMDLINE_LINUX_DEFAULT="\([^"]*\)"/GRUB_CMDLINE_LINUX_DEFAULT="\1 mem_sleep_default=deep"/' /etc/default/grub
        update-grub
    fi
fi

echo ""
echo "=== DONE! Summary ==="
echo "TLP profile    : $(tlpctl get 2>/dev/null || true)"
echo "Sleep mode     : $(cat /sys/power/mem_sleep)"
echo "thermald       : $(systemctl is-active thermald.service)"
echo "docker         : service=$(systemctl is-enabled docker.service 2>/dev/null || true), socket=$(systemctl is-enabled docker.socket 2>/dev/null || true)"
echo "libvirtd       : service=$(systemctl is-enabled libvirtd.service 2>/dev/null || true), socket=$(systemctl is-enabled libvirtd.socket 2>/dev/null || true)"
echo "snapd          : service=$(systemctl is-enabled snapd.service 2>/dev/null || true), socket=$(systemctl is-enabled snapd.socket 2>/dev/null || true)"
echo "disabled svcs  : apache2=$(systemctl is-enabled apache2.service 2>/dev/null || true), ModemManager=$(systemctl is-enabled ModemManager.service 2>/dev/null || true), switcheroo=$(systemctl is-enabled switcheroo-control.service 2>/dev/null || true), avahi=$(systemctl is-enabled avahi-daemon.service 2>/dev/null || true)"
echo "Swap / zram    :"
cat /proc/swaps
