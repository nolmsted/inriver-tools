"""Export and import orchestration for inRiver Connect extensions."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

from .client import InRiverClient, NotFoundError
from .models import (
    ExtensionCreationModel,
    ExtensionExport,
    ExtensionModel,
)


def export_extension(client: InRiverClient, extension_id: str) -> ExtensionExport:
    """Fetch an extension's full state (definition + settings + filters)."""
    extension = client.get_extension(extension_id)
    settings = client.get_settings(extension_id)

    # Not all extension types support filter configurations; handle gracefully.
    try:
        filters = client.get_filter_configurations(extension_id)
    except Exception:
        filters = []

    return ExtensionExport(
        extension=extension,
        settings=settings,
        filter_configurations=filters,
        exported_at=datetime.now(timezone.utc),
        source_environment=client.base_url,
    )


def save_export(export: ExtensionExport, path: Path) -> None:
    """Write an extension export to a JSON file."""
    path.write_text(
        export.model_dump_json(indent=2, by_alias=True),
        encoding="utf-8",
    )


def load_export(path: Path) -> ExtensionExport:
    """Read an extension export from a JSON file."""
    return ExtensionExport.model_validate_json(path.read_text(encoding="utf-8"))


def import_extension(
    client: InRiverClient,
    export: ExtensionExport,
    new_extension_id: str | None = None,
    package_id: int | None = None,
    enable: bool = False,
) -> ExtensionModel:
    """Create a new extension from export data, including settings and filters.

    The new extension is created disabled by default. Settings and filter
    configurations are copied from the export. Override ``new_extension_id``
    or ``package_id`` as needed.
    """
    ext = export.extension

    creation = ExtensionCreationModel(
        assemblyName=ext.assembly_name or "",
        assemblyType=ext.assembly_type or "",
        extensionId=new_extension_id or ext.extension_id,
        extensionType=ext.extension_type,
        packageId=package_id or ext.package.id,
        isEnabled=enable,
        extensionDescription=ext.extension_description,
    )

    created = client.create_extension(creation)

    # Wait for the extension to be fully registered before applying settings.
    # The API may return 404 on settings endpoints immediately after creation.
    _wait_for_extension_ready(client, created.extension_id)

    # Apply settings one by one
    for setting in export.settings:
        client.put_setting(created.extension_id, setting)

    # Apply filter configurations if present
    if export.filter_configurations:
        try:
            client.put_filter_configurations(
                created.extension_id, export.filter_configurations
            )
        except Exception:
            # Some extension types / environments don't support filters
            pass

    # Reload settings so the extension picks them up
    client.reload_settings(created.extension_id)

    return created


def _wait_for_extension_ready(
    client: InRiverClient, extension_id: str, max_attempts: int = 10
) -> None:
    """Poll until the extension's settings endpoint is responsive."""
    for attempt in range(max_attempts):
        try:
            client.get_settings(extension_id)
            return
        except NotFoundError:
            time.sleep(1 + attempt)
    # If still not ready after retries, proceed anyway and let the caller handle errors
