from __future__ import annotations

import os
import stat
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hardware_assistant.parsers.sources import SOURCE_DEFINITIONS
from hardware_assistant.schemas.common import HardwareErrorCategory
from hardware_assistant.security.files import (
    FileMetadata,
    FileSnapshot,
    RestrictedFileReader,
    UntrustedFileError,
    _LocalFileSystem,
)
from hardware_assistant.security.resolver import TrustedExecutableResolver
from hardware_assistant.tools.registry import DEFAULT_TOOL_REGISTRY, ToolDefinition

CPU_SOURCE = next(
    source for source in SOURCE_DEFINITIONS if source.source_id == "cpu.lscpu"
)
BOARD_TOOL = DEFAULT_TOOL_REGISTRY.lookup("hardware.motherboard.inspect")
assert BOARD_TOOL is not None


def test_resolver_uses_only_configured_trusted_directories(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executable = tmp_path / "lscpu"
    executable.write_text("test-only executable placeholder", encoding="utf-8")
    executable.chmod(0o755)
    owner = tmp_path.stat().st_uid
    root = tmp_path.resolve()
    resolved_executable = executable.resolve()
    original_stat = Path.stat

    def trusted_stat(path: Path, *args: Any, **kwargs: Any) -> Any:
        if path == root:
            return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=owner)
        if path == resolved_executable:
            return SimpleNamespace(st_mode=stat.S_IFREG | 0o755, st_uid=owner)
        return original_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", trusted_stat)
    monkeypatch.setattr(os, "access", lambda _path, _mode: True)
    resolver = TrustedExecutableResolver(
        trusted_directories=(str(tmp_path),),
        trusted_owner_uids=(owner,),
        platform_name="linux",
    )
    monkeypatch.setenv("PATH", str(tmp_path))

    result = resolver.resolve(CPU_SOURCE)

    assert result == str(resolved_executable)


def test_resolver_does_not_search_an_inherited_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executable = tmp_path / "lscpu"
    executable.write_text("not trusted", encoding="utf-8")
    executable.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    resolver = TrustedExecutableResolver(
        trusted_directories=(),
        platform_name="linux",
    )

    result = resolver.resolve(CPU_SOURCE)

    assert not isinstance(result, str)
    assert result.category == HardwareErrorCategory.MISSING_UTILITY


def test_resolver_rejects_unregistered_executable_paths(tmp_path: Path) -> None:
    from dataclasses import replace

    resolver = TrustedExecutableResolver(platform_name="linux")
    result = resolver.resolve(replace(CPU_SOURCE, executable=str(tmp_path / "lscpu")))

    assert not isinstance(result, str)
    assert result.category == HardwareErrorCategory.UNTRUSTED_EXECUTABLE


def test_resolver_rejects_symlink_executables(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    executable = tmp_path / "lscpu"
    executable.write_text("test-only executable placeholder", encoding="utf-8")
    root = tmp_path.resolve()
    candidate = root / "lscpu"
    owner = tmp_path.stat().st_uid
    original_stat = Path.stat

    def trusted_stat(path: Path, *args: Any, **kwargs: Any) -> Any:
        if path == root:
            return SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_uid=owner)
        if path == candidate:
            return SimpleNamespace(st_mode=stat.S_IFREG | 0o755, st_uid=owner)
        return original_stat(path, *args, **kwargs)

    original_is_symlink = Path.is_symlink

    def marked_symlink(path: Path) -> bool:
        return True if path == candidate else original_is_symlink(path)

    monkeypatch.setattr(Path, "stat", trusted_stat)
    monkeypatch.setattr(Path, "is_symlink", marked_symlink)
    monkeypatch.setattr(os, "access", lambda _path, _mode: True)
    resolver = TrustedExecutableResolver(
        trusted_directories=(str(tmp_path),),
        trusted_owner_uids=(owner,),
        platform_name="linux",
    )

    result = resolver.resolve(CPU_SOURCE)

    assert not isinstance(result, str)
    assert result.category == HardwareErrorCategory.UNTRUSTED_EXECUTABLE


class FakeFileSystem:
    def __init__(self, resolved: str | None = None) -> None:
        self.resolved = resolved
        self.read_calls: list[tuple[str, int, frozenset[int]]] = []

    def resolve(self, path: str) -> str:
        return self.resolved or path.replace(
            "/sys/class/dmi/id/", "/sys/devices/virtual/dmi/id/"
        )

    def read_bounded(
        self,
        path: str,
        maximum_bytes: int,
        trusted_owner_uids: frozenset[int],
    ) -> FileSnapshot:
        self.read_calls.append((path, maximum_bytes, trusted_owner_uids))
        return FileSnapshot(
            metadata=FileMetadata(mode=stat.S_IFREG | 0o444, owner_uid=0),
            data=b"Synthetic Board",
        )


def test_file_reader_accepts_only_the_expected_dmi_sysfs_symlink_target() -> None:
    filesystem = FakeFileSystem()
    reader = RestrictedFileReader(
        filesystem=filesystem,
        platform_name="linux",
        trusted_owner_uids=(0,),
    )

    result = reader.read_tool(BOARD_TOOL)

    assert result.values == (
        ("board_vendor", "Synthetic Board"),
        ("board_name", "Synthetic Board"),
        ("board_version", "Synthetic Board"),
    )
    assert len(filesystem.read_calls) == 3
    assert all(call[1] > 0 for call in filesystem.read_calls)
    assert all(call[2] == frozenset({0}) for call in filesystem.read_calls)


def test_file_reader_rejects_symlink_escape_before_file_open() -> None:
    filesystem = FakeFileSystem(resolved="/etc/passwd")
    reader = RestrictedFileReader(filesystem=filesystem, platform_name="linux")

    result = reader.read_tool(BOARD_TOOL)

    assert result.values == ()
    assert result.errors[0].category == HardwareErrorCategory.UNTRUSTED_FILE_SOURCE
    assert filesystem.read_calls == []


def test_file_reader_reports_permission_failure_without_raw_error_text() -> None:
    class PermissionDeniedFileSystem(FakeFileSystem):
        def resolve(self, _path: str) -> str:
            raise PermissionError("private diagnostic detail")

    result = RestrictedFileReader(
        filesystem=PermissionDeniedFileSystem(),
        platform_name="linux",
    ).read_tool(BOARD_TOOL)

    assert result.errors[0].category == HardwareErrorCategory.PERMISSION_DENIED
    assert "private diagnostic detail" not in result.errors[0].message


def test_tool_definition_rejects_traversal_and_arbitrary_file_paths() -> None:
    with pytest.raises(ValueError):
        ToolDefinition(
            tool_id="hardware.board.invalid",
            description="Invalid path test",
            category=BOARD_TOOL.category,
            arguments_schema=BOARD_TOOL.arguments_schema,
            source=BOARD_TOOL.source,
            parser=BOARD_TOOL.parser,
            input_mode=BOARD_TOOL.input_mode,
            file_fields=(("board_vendor", "/sys/class/dmi/id/../../etc/passwd"),),
        )


def test_file_metadata_is_checked_before_reading(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "hardware"
    path.write_text("untrusted content", encoding="utf-8")
    allowed_owners = frozenset({path.stat().st_uid + 1})

    read_calls = 0
    original_read = os.read

    def record_read(descriptor: int, size: int) -> bytes:
        nonlocal read_calls
        read_calls += 1
        return original_read(descriptor, size)

    monkeypatch.setattr("hardware_assistant.security.files.os.read", record_read)

    with pytest.raises(UntrustedFileError):
        _LocalFileSystem.read_bounded(str(path), 256, allowed_owners)

    assert read_calls == 0
