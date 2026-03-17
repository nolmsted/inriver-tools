"""Batch duplication and update logic for inRiver Connect extensions."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from rich.console import Console
from rich.progress import Progress

from .client import InRiverClient
from .export_import import export_extension, import_extension
from .models import (
    DuplicationManifest,
    ExtensionExport,
    ExtensionModel,
    ExtensionSettingModel,
    SettingOverride,
    UpdateManifest,
)

console = Console()


@dataclass
class DuplicationResult:
    extension_id: str
    success: bool
    created_extension: ExtensionModel | None = None
    error: str | None = None


def load_manifest(path: Path) -> DuplicationManifest:
    """Parse a YAML manifest file into a DuplicationManifest."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return DuplicationManifest.model_validate(data)


def merge_settings(
    base_settings: list[ExtensionSettingModel],
    default_overrides: list[SettingOverride],
    specific_overrides: list[SettingOverride],
) -> list[ExtensionSettingModel]:
    """Three-layer merge: base -> default overrides -> specific overrides.

    Later layers overwrite matching keys. New keys are added.
    """
    merged: dict[str, str] = {s.key: s.value for s in base_settings}
    for override in default_overrides:
        merged[override.key] = override.value
    for override in specific_overrides:
        merged[override.key] = override.value
    return [ExtensionSettingModel(key=k, value=v) for k, v in merged.items()]


def duplicate_single(
    client: InRiverClient,
    source_extension_id: str,
    new_extension_id: str,
    new_description: str | None = None,
    setting_overrides: dict[str, str] | None = None,
    package_id: int | None = None,
    dry_run: bool = False,
) -> DuplicationResult:
    """Duplicate a single extension with overrides."""
    try:
        source_export = export_extension(client, source_extension_id)

        # Merge settings
        overrides = [
            SettingOverride(key=k, value=v)
            for k, v in (setting_overrides or {}).items()
        ]
        merged = merge_settings(source_export.settings, [], overrides)

        # Apply description override
        ext_data = source_export.extension.model_copy()
        if new_description is not None:
            ext_data = ext_data.model_copy(
                update={"extension_description": new_description}
            )

        modified_export = source_export.model_copy(
            update={"settings": merged, "extension": ext_data}
        )

        if dry_run:
            console.print(f"[yellow]DRY RUN[/yellow] Would create: [cyan]{new_extension_id}[/cyan]")
            console.print(f"  Source: {source_extension_id}")
            console.print(f"  Settings: {len(merged)}")
            if setting_overrides:
                for k, v in setting_overrides.items():
                    console.print(f"    {k} = {v}")
            return DuplicationResult(extension_id=new_extension_id, success=True)

        created = import_extension(
            client,
            modified_export,
            new_extension_id=new_extension_id,
            package_id=package_id,
            enable=False,
        )

        return DuplicationResult(
            extension_id=new_extension_id,
            success=True,
            created_extension=created,
        )
    except Exception as e:
        return DuplicationResult(
            extension_id=new_extension_id,
            success=False,
            error=str(e),
        )


def execute_batch_duplication(
    client: InRiverClient,
    manifest: DuplicationManifest,
    continue_on_error: bool = False,
    skip_existing: bool = False,
) -> list[DuplicationResult]:
    """Execute batch duplication from a manifest.

    1. Export the source extension once.
    2. For each duplicate spec, merge settings and import as new.
    """
    # Export source once
    source_export = export_extension(client, manifest.source_extension_id)
    default_overrides = (
        manifest.defaults.setting_overrides if manifest.defaults else []
    )

    # Fetch existing extension IDs once up front
    existing = {e.extension_id for e in client.list_extensions()}

    results: list[DuplicationResult] = []

    with Progress(console=console) as progress:
        task = progress.add_task(
            "Duplicating extensions...", total=len(manifest.duplicates)
        )

        for spec in manifest.duplicates:
            try:
                if spec.new_extension_id in existing:
                    if skip_existing:
                        results.append(
                            DuplicationResult(
                                extension_id=spec.new_extension_id,
                                success=True,
                                error="skipped (already exists)",
                            )
                        )
                        progress.advance(task)
                        continue
                    raise ValueError(
                        f"Extension '{spec.new_extension_id}' already exists"
                    )

                # Merge settings
                merged = merge_settings(
                    source_export.settings,
                    default_overrides,
                    spec.setting_overrides,
                )

                # Apply description override
                ext_data = source_export.extension.model_copy()
                if spec.new_description is not None:
                    ext_data = ext_data.model_copy(
                        update={"extension_description": spec.new_description}
                    )

                modified_export = source_export.model_copy(
                    update={"settings": merged, "extension": ext_data}
                )

                created = import_extension(
                    client,
                    modified_export,
                    new_extension_id=spec.new_extension_id,
                    package_id=manifest.package_id,
                    enable=False,
                )

                existing.add(spec.new_extension_id)
                results.append(
                    DuplicationResult(
                        extension_id=spec.new_extension_id,
                        success=True,
                        created_extension=created,
                    )
                )
            except Exception as e:
                results.append(
                    DuplicationResult(
                        extension_id=spec.new_extension_id,
                        success=False,
                        error=str(e),
                    )
                )
                if not continue_on_error:
                    progress.advance(task)
                    break

            progress.advance(task)

    return results


# ---------------------------------------------------------------------------
# Batch update
# ---------------------------------------------------------------------------


@dataclass
class UpdateResult:
    extension_id: str
    success: bool
    settings_updated: int = 0
    error: str | None = None


def load_update_manifest(path: Path) -> UpdateManifest:
    """Parse a YAML update manifest file."""
    with open(path, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return UpdateManifest.model_validate(data)


def execute_batch_update(
    client: InRiverClient,
    manifest: UpdateManifest,
    continue_on_error: bool = False,
) -> list[UpdateResult]:
    """Update settings on existing extensions from a manifest.

    For each extension, applies default overrides then per-extension overrides.
    Only the specified keys are updated; other settings are left unchanged.
    """
    default_overrides = (
        manifest.defaults.setting_overrides if manifest.defaults else []
    )

    # Validate all extensions exist up front
    existing = {e.extension_id for e in client.list_extensions()}

    results: list[UpdateResult] = []

    with Progress(console=console) as progress:
        task = progress.add_task(
            "Updating extensions...", total=len(manifest.extensions)
        )

        for spec in manifest.extensions:
            try:
                if spec.extension_id not in existing:
                    raise ValueError(
                        f"Extension '{spec.extension_id}' does not exist"
                    )

                # Merge default + per-extension overrides
                merged: dict[str, str] = {}
                for o in default_overrides:
                    merged[o.key] = o.value
                for o in spec.setting_overrides:
                    merged[o.key] = o.value

                # Apply each setting
                for key, value in merged.items():
                    client.put_setting(
                        spec.extension_id,
                        ExtensionSettingModel(key=key, value=value),
                    )

                # Reload so the extension picks up changes
                client.reload_settings(spec.extension_id)

                results.append(
                    UpdateResult(
                        extension_id=spec.extension_id,
                        success=True,
                        settings_updated=len(merged),
                    )
                )
            except Exception as e:
                results.append(
                    UpdateResult(
                        extension_id=spec.extension_id,
                        success=False,
                        error=str(e),
                    )
                )
                if not continue_on_error:
                    progress.advance(task)
                    break

            progress.advance(task)

    return results
