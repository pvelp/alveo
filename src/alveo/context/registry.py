"""Resolve approved package pins in the registered project's exact journal."""

import sqlite3
from pathlib import Path

from alveo.registry.lifecycle import RegistryLifecycle, RegistryRunBinding
from alveo.storage import StorageLocation


def bind_registry(
    root: Path, registration_instance: str, journal: StorageLocation
) -> RegistryRunBinding | None:
    registry = RegistryLifecycle(root, journal[0])
    if registry.location != journal or registry.instance != registration_instance:
        raise ValueError("The project registration or registry location changed.")
    try:
        return registry.run_binding()
    except sqlite3.Error:
        raise ValueError("Unable to read the current registry lock generation.") from None
