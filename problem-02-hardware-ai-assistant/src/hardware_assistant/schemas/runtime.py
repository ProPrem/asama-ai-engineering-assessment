from hardware_assistant.schemas.common import (
    RuntimeKind,
    SafeText,
    StrictHardwareModel,
)


class RuntimeMarker(StrictHardwareModel):
    name: SafeText
    value: SafeText


class RuntimeDetectionInput(StrictHardwareModel):
    kernel_release: SafeText | None = None
    wsl_interop_present: bool | None = None
    markers: tuple[RuntimeMarker, ...] = ()
    native_linux_confirmed: bool = False


class RuntimeEnvironment(StrictHardwareModel):
    kind: RuntimeKind
    supporting_evidence: tuple[SafeText, ...] = ()
    physical_hardware_verified: bool = False
    limitations: tuple[SafeText, ...] = ()
