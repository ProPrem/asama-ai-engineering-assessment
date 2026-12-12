from __future__ import annotations

from dataclasses import dataclass

from hardware_assistant.schemas.common import HardwareCategory


@dataclass(frozen=True, slots=True)
class SourceDefinition:
    source_id: str
    category: HardwareCategory
    executable: str | None
    arguments: tuple[str, ...] = ()
    approved_paths: tuple[str, ...] = ()
    output_format: str = "text"
    privilege_note: str = "No automatic privilege escalation is permitted."
    minimum_version: str | None = None
    notes: tuple[str, ...] = ()


SOURCE_DEFINITIONS = (
    SourceDefinition(
        source_id="cpu.lscpu",
        category=HardwareCategory.CPU,
        executable="lscpu",
        arguments=("--json",),
        output_format="JSON",
        notes=("Machine-readable CPU summary.",),
    ),
    SourceDefinition(
        source_id="memory.free_bytes",
        category=HardwareCategory.MEMORY,
        executable="free",
        arguments=("--bytes",),
        output_format="text",
        notes=("OS-visible memory; used and available are source-defined metrics.",),
    ),
    SourceDefinition(
        source_id="memory.proc_meminfo",
        category=HardwareCategory.MEMORY,
        executable=None,
        approved_paths=("/proc/meminfo",),
        output_format="key/value text",
        notes=("Read-only kernel memory values; not a physical DIMM inventory.",),
    ),
    SourceDefinition(
        source_id="ram.dmidecode",
        category=HardwareCategory.MEMORY_MODULES,
        executable="dmidecode",
        arguments=("--type", "16,17"),
        output_format="text",
        notes=(
            "SMBIOS Type 16/17 data may be unavailable, permission-limited, "
            "or inaccurate.",
            "Serial, asset-tag, part-number, and UUID fields must not be retained.",
        ),
    ),
    SourceDefinition(
        source_id="storage.lsblk_json",
        category=HardwareCategory.STORAGE,
        executable="lsblk",
        arguments=(
            "--json",
            "--tree",
            "--bytes",
            "--output",
            "NAME,TYPE,SIZE,MODEL,TRAN,ROTA,PKNAME,PATH,FSTYPE",
        ),
        output_format="JSON",
        notes=(
            "Device hierarchy is represented by lsblk JSON children.",
            "Non-rotational status alone is not evidence of NVMe.",
        ),
    ),
    SourceDefinition(
        source_id="gpu.lspci_vmm",
        category=HardwareCategory.GPU,
        executable="lspci",
        arguments=("-vmm",),
        output_format="tag/value text",
        notes=(
            "PCI display-controller names are descriptive, not a "
            "physical-device guarantee.",
        ),
    ),
    SourceDefinition(
        source_id="firmware.dmidecode",
        category=HardwareCategory.FIRMWARE,
        executable="dmidecode",
        arguments=("--type", "0,2"),
        output_format="text",
        notes=(
            "SMBIOS data may require privileges and may be absent or inaccurate.",
            "Serial, asset-tag, part-number, and UUID fields must not be retained.",
        ),
    ),
    SourceDefinition(
        source_id="firmware.dmi_sysfs",
        category=HardwareCategory.FIRMWARE,
        executable=None,
        approved_paths=(
            "/sys/class/dmi/id/board_vendor",
            "/sys/class/dmi/id/board_name",
            "/sys/class/dmi/id/board_version",
            "/sys/class/dmi/id/bios_vendor",
            "/sys/class/dmi/id/bios_version",
            "/sys/class/dmi/id/bios_date",
        ),
        output_format="single-value text files",
        notes=("Unique serial, UUID, and asset-tag paths are intentionally excluded.",),
    ),
    SourceDefinition(
        source_id="runtime.markers",
        category=HardwareCategory.RUNTIME,
        executable=None,
        approved_paths=(
            "/proc/sys/kernel/osrelease",
            "/proc/version",
            "/sys/class/dmi/id/sys_vendor",
            "/sys/class/dmi/id/product_name",
        ),
        output_format="text and environment-presence marker",
        notes=(
            "WSL_INTEROP may be observed as a presence-only marker; "
            "do not retain its value.",
            "Unknown runtime is safer than inferring native Linux from absent markers.",
        ),
    ),
)
