from __future__ import annotations

import errno
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TYPE_CHECKING, Protocol

from hardware_assistant.parsers.sources import SOURCE_DEFINITIONS
from hardware_assistant.schemas.common import (
    HardwareError,
    HardwareErrorCategory,
)

if TYPE_CHECKING:
    from hardware_assistant.tools.registry import ToolDefinition

_SOURCES_BY_ID = MappingProxyType(
    {source.source_id: source for source in SOURCE_DEFINITIONS}
)
_DMI_SYSFS_ALIAS_PREFIX = "/sys/class/dmi/id/"
_DMI_SYSFS_TARGET_PREFIX = "/sys/devices/virtual/dmi/id/"


@dataclass(frozen=True, slots=True)
class FileReadOutcome:
    values: tuple[tuple[str, str], ...] = ()
    errors: tuple[HardwareError, ...] = ()


@dataclass(frozen=True, slots=True)
class FileMetadata:
    mode: int
    owner_uid: int


@dataclass(frozen=True, slots=True)
class FileSnapshot:
    metadata: FileMetadata
    data: bytes


class FileOutputLimitError(Exception):
    pass


class UntrustedFileError(Exception):
    pass


class FileSystemAdapter(Protocol):
    def resolve(self, path: str) -> str: ...

    def read_bounded(
        self,
        path: str,
        maximum_bytes: int,
        trusted_owner_uids: frozenset[int],
    ) -> FileSnapshot: ...


class _LocalFileSystem:
    @staticmethod
    def resolve(path: str) -> str:
        return str(Path(path).resolve(strict=True))

    @staticmethod
    def read_bounded(
        path: str,
        maximum_bytes: int,
        trusted_owner_uids: frozenset[int],
    ) -> FileSnapshot:
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        try:
            metadata = os.fstat(descriptor)
            if (
                not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid not in trusted_owner_uids
                or metadata.st_mode & 0o022
            ):
                raise UntrustedFileError
            chunks: list[bytes] = []
            total = 0
            while total <= maximum_bytes:
                chunk = os.read(descriptor, min(4096, maximum_bytes + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > maximum_bytes:
                    raise FileOutputLimitError
                chunks.append(chunk)
            return FileSnapshot(
                metadata=FileMetadata(
                    mode=metadata.st_mode,
                    owner_uid=metadata.st_uid,
                ),
                data=b"".join(chunks),
            )
        finally:
            os.close(descriptor)


def _error(
    category: HardwareErrorCategory,
    message: str,
) -> HardwareError:
    return HardwareError(category=category, message=message)


def _is_safe_path_syntax(path: str) -> bool:
    normalized = path.replace("\\", "/")
    parsed = PurePosixPath(normalized)
    return (
        parsed.is_absolute()
        and ".." not in parsed.parts
        and not any(character in normalized for character in "*?[]")
        and "\x00" not in normalized
    )


def _resolved_path_is_approved(approved_path: str, resolved_path: str) -> bool:
    if approved_path.startswith(_DMI_SYSFS_ALIAS_PREFIX):
        basename = approved_path.removeprefix(_DMI_SYSFS_ALIAS_PREFIX)
        return resolved_path in {
            approved_path,
            f"{_DMI_SYSFS_TARGET_PREFIX}{basename}",
        }
    return resolved_path == approved_path


class RestrictedFileReader:
    def __init__(
        self,
        *,
        filesystem: FileSystemAdapter | None = None,
        platform_name: str | None = None,
        trusted_owner_uids: tuple[int, ...] = (0,),
        maximum_file_bytes: int = 65_536,
    ) -> None:
        self._filesystem = filesystem or _LocalFileSystem()
        self._platform_name = platform_name or sys.platform
        self._trusted_owner_uids = frozenset(trusted_owner_uids)
        if not 1 <= maximum_file_bytes <= 1_048_576:
            raise ValueError("file read limit is outside the permitted range")
        self._maximum_file_bytes = maximum_file_bytes

    def read_tool(self, tool: ToolDefinition) -> FileReadOutcome:
        registered = _SOURCES_BY_ID.get(tool.source.source_id)
        if registered != tool.source or tool.source.executable is not None:
            return FileReadOutcome(
                errors=(
                    _error(
                        HardwareErrorCategory.UNTRUSTED_FILE_SOURCE,
                        "The tool does not reference an approved fixed file source.",
                    ),
                )
            )
        if self._platform_name != "linux":
            return FileReadOutcome(
                errors=(
                    _error(
                        HardwareErrorCategory.UNSUPPORTED_OPERATING_SYSTEM,
                        "Approved Linux hardware files cannot be read on this "
                        "operating system.",
                    ),
                )
            )
        if not tool.file_fields or any(
            not _is_safe_path_syntax(path) or path not in tool.source.approved_paths
            for _, path in tool.file_fields
        ):
            return FileReadOutcome(
                errors=(
                    _error(
                        HardwareErrorCategory.UNTRUSTED_FILE_SOURCE,
                        "A fixed file path failed the source allow-list checks.",
                    ),
                )
            )

        collected: list[tuple[str, str]] = []
        errors: list[HardwareError] = []
        total_bytes = 0
        for field_name, approved_path in tool.file_fields:
            try:
                resolved = self._filesystem.resolve(approved_path)
            except FileNotFoundError:
                errors.append(
                    _error(
                        HardwareErrorCategory.MISSING_APPROVED_FILE,
                        "An approved hardware information file is unavailable.",
                    )
                )
                continue
            except PermissionError:
                errors.append(
                    _error(
                        HardwareErrorCategory.PERMISSION_DENIED,
                        "Permission was denied while resolving an approved "
                        "hardware file.",
                    )
                )
                continue
            except OSError:
                errors.append(
                    _error(
                        HardwareErrorCategory.UNTRUSTED_FILE_SOURCE,
                        "An approved hardware file could not be safely resolved.",
                    )
                )
                continue

            if not _resolved_path_is_approved(approved_path, resolved):
                errors.append(
                    _error(
                        HardwareErrorCategory.UNTRUSTED_FILE_SOURCE,
                        "An approved hardware file resolved outside its trusted "
                        "location.",
                    )
                )
                continue
            try:
                snapshot = self._filesystem.read_bounded(
                    resolved,
                    min(
                        self._maximum_file_bytes,
                        tool.output_limit_bytes - total_bytes,
                    ),
                    self._trusted_owner_uids,
                )
            except FileNotFoundError:
                errors.append(
                    _error(
                        HardwareErrorCategory.MISSING_APPROVED_FILE,
                        "An approved hardware information file is unavailable.",
                    )
                )
                continue
            except PermissionError:
                errors.append(
                    _error(
                        HardwareErrorCategory.PERMISSION_DENIED,
                        "Permission was denied while reading an approved "
                        "hardware file.",
                    )
                )
                continue
            except FileOutputLimitError:
                errors.append(
                    _error(
                        HardwareErrorCategory.OUTPUT_LIMIT_EXCEEDED,
                        "An approved hardware file exceeded its read limit.",
                    )
                )
                break
            except UntrustedFileError:
                errors.append(
                    _error(
                        HardwareErrorCategory.UNTRUSTED_FILE_SOURCE,
                        "An approved hardware file failed type or ownership checks.",
                    )
                )
                continue
            except OSError as error:
                category = (
                    HardwareErrorCategory.MISSING_APPROVED_FILE
                    if error.errno == errno.ENOENT
                    else HardwareErrorCategory.UNTRUSTED_FILE_SOURCE
                )
                errors.append(
                    _error(
                        category,
                        "An approved hardware file could not be safely read.",
                    )
                )
                continue

            if (
                not stat.S_ISREG(snapshot.metadata.mode)
                or snapshot.metadata.owner_uid not in self._trusted_owner_uids
                or snapshot.metadata.mode & 0o022
            ):
                errors.append(
                    _error(
                        HardwareErrorCategory.UNTRUSTED_FILE_SOURCE,
                        "An approved hardware file failed type or ownership checks.",
                    )
                )
                continue
            try:
                text = snapshot.data.decode("utf-8", errors="strict")
            except UnicodeDecodeError:
                errors.append(
                    _error(
                        HardwareErrorCategory.MALFORMED_OUTPUT,
                        "An approved hardware file contained invalid text encoding.",
                    )
                )
                continue
            total_bytes += len(snapshot.data)
            collected.append((field_name, text))

        return FileReadOutcome(values=tuple(collected), errors=tuple(errors))
