from __future__ import annotations

import re

from hardware_assistant.parsers.common import failure_payload
from hardware_assistant.schemas.common import (
    EvidenceStatus,
    HardwareCategory,
    HardwareError,
    HardwareErrorCategory,
    HardwareEvidence,
    RuntimeKind,
)
from hardware_assistant.schemas.runtime import RuntimeDetectionInput, RuntimeEnvironment

SOURCE_ID = "runtime.markers"
_WSL_RELEASE = re.compile(r"(?:microsoft|wsl)", re.IGNORECASE)
_VM_MARKERS = {
    "bhyve",
    "hyper-v",
    "kvm",
    "parallels",
    "qemu",
    "virtualbox",
    "virtual machine",
    "vmware",
    "xen",
}


def _failure(
    error: HardwareError, *, source_id: str
) -> HardwareEvidence[RuntimeEnvironment]:
    return HardwareEvidence[RuntimeEnvironment](
        **failure_payload(
            source_id=source_id,
            category=HardwareCategory.RUNTIME,
            error=error,
        )
    )


def parse_runtime_environment(
    detection: RuntimeDetectionInput,
    *,
    source_id: str = SOURCE_ID,
) -> HardwareEvidence[RuntimeEnvironment]:
    if not isinstance(detection, RuntimeDetectionInput):
        return _failure(
            HardwareError(
                category=HardwareErrorCategory.MALFORMED_OUTPUT,
                message="Runtime detection requires a validated RuntimeDetectionInput.",
            ),
            source_id=source_id,
        )

    evidence: list[str] = []
    limitations = ["Runtime markers do not verify physical hardware identity."]
    marker_text = " ".join(
        f"{marker.name} {marker.value}" for marker in detection.markers
    ).casefold()
    wsl_detected = (
        detection.wsl_interop_present is True
        or bool(
            detection.kernel_release and _WSL_RELEASE.search(detection.kernel_release)
        )
        or "wsl" in marker_text
    )
    if wsl_detected:
        kind = RuntimeKind.WSL2
        if detection.wsl_interop_present is True:
            evidence.append("WSL_INTEROP was reported present.")
        if detection.kernel_release and _WSL_RELEASE.search(detection.kernel_release):
            evidence.append("Kernel release contains a Microsoft/WSL marker.")
        if "wsl" in marker_text:
            evidence.append("A supplied runtime marker identifies WSL.")
        limitations.append(
            "WSL may expose virtualized or incomplete hardware information."
        )
    else:
        detected_vm_markers = sorted(
            marker for marker in _VM_MARKERS if marker in marker_text
        )
        if detected_vm_markers:
            kind = RuntimeKind.VIRTUAL_MACHINE
            evidence.extend(
                f"Supplied runtime markers identify {marker} virtualization."
                for marker in detected_vm_markers
            )
            limitations.append(
                "Virtual-machine evidence does not establish physical laptop hardware."
            )
        elif detection.native_linux_confirmed:
            kind = RuntimeKind.NATIVE_LINUX
            evidence.append("Native Linux was explicitly confirmed by the caller.")
            limitations.append(
                "Physical hardware identity still requires native-device validation."
            )
        else:
            kind = RuntimeKind.UNKNOWN
            limitations.append(
                "No positive runtime marker or explicit native-Linux "
                "confirmation was supplied."
            )

    warnings = (
        ("Runtime could not be positively identified.",)
        if kind == RuntimeKind.UNKNOWN
        else ()
    )
    environment = RuntimeEnvironment(
        kind=kind,
        supporting_evidence=tuple(evidence),
        physical_hardware_verified=False,
        limitations=tuple(limitations),
    )
    return HardwareEvidence[RuntimeEnvironment](
        source_id=source_id,
        category=HardwareCategory.RUNTIME,
        runtime=kind,
        data=environment,
        status=EvidenceStatus.PARTIAL if warnings else EvidenceStatus.SUCCESS,
        warnings=warnings,
    )
