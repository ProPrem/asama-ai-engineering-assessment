from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

from hardware_assistant.parsers.sources import SOURCE_DEFINITIONS, SourceDefinition
from hardware_assistant.schemas.common import (
    HardwareError,
    HardwareErrorCategory,
)

TRUSTED_EXECUTABLE_DIRS = (
    "/usr/sbin",
    "/usr/bin",
    "/sbin",
    "/bin",
)
_SOURCES_BY_ID = {source.source_id: source for source in SOURCE_DEFINITIONS}


def _error(
    category: HardwareErrorCategory,
    message: str,
) -> HardwareError:
    return HardwareError(category=category, message=message)


def _is_beneath(candidate: Path, root: Path) -> bool:
    try:
        candidate.relative_to(root)
    except ValueError:
        return False
    return True


class TrustedExecutableResolver:
    def __init__(
        self,
        trusted_directories: tuple[str, ...] = TRUSTED_EXECUTABLE_DIRS,
        *,
        trusted_owner_uids: tuple[int, ...] = (0,),
        platform_name: str | None = None,
    ) -> None:
        self._trusted_directories = trusted_directories
        self._trusted_owner_uids = frozenset(trusted_owner_uids)
        self._platform_name = platform_name or sys.platform

    def resolve(self, source: SourceDefinition) -> str | HardwareError:
        registered = _SOURCES_BY_ID.get(source.source_id)
        executable = source.executable
        if (
            registered != source
            or executable is None
            or not executable
            or Path(executable).name != executable
            or "/" in executable
            or "\\" in executable
        ):
            return _error(
                HardwareErrorCategory.UNTRUSTED_EXECUTABLE,
                "The requested executable is not an approved fixed source.",
            )
        if self._platform_name != "linux":
            return _error(
                HardwareErrorCategory.UNSUPPORTED_OPERATING_SYSTEM,
                "Approved Linux executables cannot run on this operating system.",
            )

        roots: list[Path] = []
        bad_root = False
        for configured_directory in self._trusted_directories:
            path = Path(configured_directory)
            try:
                root = path.resolve(strict=True)
                metadata = root.stat()
            except FileNotFoundError:
                continue
            except PermissionError:
                bad_root = True
                continue
            except OSError:
                bad_root = True
                continue
            if (
                not stat.S_ISDIR(metadata.st_mode)
                or metadata.st_uid not in self._trusted_owner_uids
                or metadata.st_mode & 0o022
            ):
                bad_root = True
                continue
            if root not in roots:
                roots.append(root)

        for root in roots:
            candidate = root / executable
            try:
                if not candidate.exists():
                    continue
                if candidate.is_symlink():
                    return _error(
                        HardwareErrorCategory.UNTRUSTED_EXECUTABLE,
                        "Symbolic-link executables are not permitted.",
                    )
                resolved = candidate.resolve(strict=True)
                metadata = resolved.stat()
            except FileNotFoundError:
                continue
            except PermissionError:
                return _error(
                    HardwareErrorCategory.PERMISSION_DENIED,
                    "Permission was denied while resolving an approved executable.",
                )
            except OSError:
                return _error(
                    HardwareErrorCategory.UNTRUSTED_EXECUTABLE,
                    "The approved executable could not be safely resolved.",
                )

            if (
                not any(_is_beneath(resolved, allowed_root) for allowed_root in roots)
                or not stat.S_ISREG(metadata.st_mode)
                or metadata.st_uid not in self._trusted_owner_uids
                or metadata.st_mode & 0o022
                or metadata.st_mode & 0o111 == 0
                or not os.access(resolved, os.X_OK)
            ):
                return _error(
                    HardwareErrorCategory.UNTRUSTED_EXECUTABLE,
                    "The approved executable failed trusted-path or permission checks.",
                )
            return str(resolved)

        if bad_root:
            return _error(
                HardwareErrorCategory.UNTRUSTED_EXECUTABLE,
                "A configured executable directory failed trust checks.",
            )
        return _error(
            HardwareErrorCategory.MISSING_UTILITY,
            "An approved hardware utility is not installed in a trusted location.",
        )
