"""Typer CLI application for inRiver extension management."""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Annotated, Optional

import typer

from .client import (
    AuthenticationError,
    ConflictError,
    InRiverApiError,
    InRiverClient,
    NotFoundError,
    RateLimitError,
)
from .config import resolve_config
from .display import (
    console,
    extensions_table,
    packages_table,
    print_error,
    print_json,
    print_success,
    print_warning,
    settings_table,
    status_display,
)

# ---------------------------------------------------------------------------
# App & sub-command groups
# ---------------------------------------------------------------------------

app = typer.Typer(
    name="inriver-tools",
    help="Manage inRiver Connect extensions via the REST API.",
    no_args_is_help=True,
)
ext_app = typer.Typer(help="Extension management commands.", no_args_is_help=True)
settings_app = typer.Typer(help="Extension settings commands.", no_args_is_help=True)
packages_app = typer.Typer(help="Package management commands.", no_args_is_help=True)

app.add_typer(ext_app, name="extensions")
app.add_typer(settings_app, name="settings")
app.add_typer(packages_app, name="packages")

# ---------------------------------------------------------------------------
# Global state
# ---------------------------------------------------------------------------

_state: dict = {}


@app.callback()
def main(
    api_key: Annotated[
        Optional[str], typer.Option("--api-key", "-k", envvar="IR_API_KEY", help="inRiver API key")
    ] = None,
    base_url: Annotated[
        Optional[str], typer.Option("--base-url", "-u", envvar="IR_BASE_URL", help="API base URL")
    ] = None,
    verbose: Annotated[
        bool, typer.Option("--verbose", "-v", help="Show debug output")
    ] = False,
):
    """inRiver Connect extension management CLI."""
    _state["api_key"] = api_key
    _state["base_url"] = base_url
    _state["verbose"] = verbose


def _get_client() -> InRiverClient:
    config = resolve_config(
        api_key=_state.get("api_key"),
        base_url=_state.get("base_url"),
    )
    return InRiverClient(config)


# ---------------------------------------------------------------------------
# Error handling decorator
# ---------------------------------------------------------------------------


def handle_errors(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except AuthenticationError:
            print_error("Authentication failed. Check your API key.")
            raise typer.Exit(code=1)
        except NotFoundError as e:
            print_error(str(e))
            raise typer.Exit(code=1)
        except ConflictError as e:
            print_error(str(e))
            raise typer.Exit(code=1)
        except RateLimitError:
            print_error("Rate limited by API. Try again later.")
            raise typer.Exit(code=2)
        except InRiverApiError as e:
            print_error(str(e))
            raise typer.Exit(code=1)

    return wrapper


# ===================================================================
# Extensions commands
# ===================================================================


@ext_app.command("list")
@handle_errors
def ext_list(
    ext_type: Annotated[
        Optional[str], typer.Option("--type", "-t", help="Filter by extension type")
    ] = None,
    fmt: Annotated[
        str, typer.Option("--format", "-f", help="Output format: table or json")
    ] = "table",
):
    """List all extensions."""
    with _get_client() as client:
        extensions = client.list_extensions()
    if ext_type:
        extensions = [e for e in extensions if e.extension_type == ext_type]
    if fmt == "json":
        print_json([e.model_dump(by_alias=True) for e in extensions])
    else:
        console.print(extensions_table(extensions))
        console.print(f"\n{len(extensions)} extension(s)")


@ext_app.command("get")
@handle_errors
def ext_get(
    extension_id: Annotated[str, typer.Argument(help="Extension ID")],
    include_settings: Annotated[
        bool, typer.Option("--include-settings", "-s", help="Include settings")
    ] = False,
    include_filters: Annotated[
        bool, typer.Option("--include-filters", help="Include filter configs")
    ] = False,
    fmt: Annotated[
        str, typer.Option("--format", "-f", help="Output format: table or json")
    ] = "table",
):
    """Get detailed info for an extension."""
    with _get_client() as client:
        ext = client.get_extension(extension_id)
        ext_settings = client.get_settings(extension_id) if include_settings else None
        filters = (
            client.get_filter_configurations(extension_id)
            if include_filters
            else None
        )

    if fmt == "json":
        data = ext.model_dump(by_alias=True)
        if ext_settings is not None:
            data["settings"] = [s.model_dump() for s in ext_settings]
        if filters is not None:
            data["filterConfigurations"] = [
                f.model_dump(by_alias=True) for f in filters
            ]
        print_json(data)
    else:
        console.print(f"[cyan]Extension ID:[/cyan]  {ext.extension_id}")
        console.print(f"[cyan]Type:[/cyan]          {ext.extension_type}")
        console.print(f"[cyan]Assembly:[/cyan]       {ext.assembly_name}")
        console.print(f"[cyan]Assembly Type:[/cyan]  {ext.assembly_type}")
        console.print(f"[cyan]Description:[/cyan]    {ext.extension_description or ''}")
        enabled = "[green]Enabled[/green]" if ext.status.is_enabled else "[red]Disabled[/red]"
        paused = "[yellow]Paused[/yellow]" if ext.status.is_paused else "Not Paused"
        console.print(f"[cyan]Status:[/cyan]         {enabled}, {paused}")
        console.print(f"[cyan]Package:[/cyan]        ID={ext.package.id}, {ext.package.file_name} v{ext.package.version}")
        if ext_settings is not None:
            console.print()
            console.print(settings_table(ext_settings))
        if filters is not None:
            console.print()
            for f in filters:
                vals = ", ".join(f.configuration or [])
                console.print(f"[cyan]Filter {f.filter_type}:[/cyan] {vals or '(not configured)'}")


@ext_app.command("export")
@handle_errors
def ext_export(
    extension_id: Annotated[str, typer.Argument(help="Extension ID to export")],
    output: Annotated[
        Optional[Path], typer.Option("--output", "-o", help="Output file path")
    ] = None,
):
    """Export an extension (definition + settings + filters) to JSON."""
    from .export_import import export_extension, save_export

    with _get_client() as client:
        export = export_extension(client, extension_id)

    out_path = output or Path(f"{extension_id}.json")
    save_export(export, out_path)
    print_success(f"Exported {extension_id} to {out_path}")


@ext_app.command("export-all")
@handle_errors
def ext_export_all(
    output_dir: Annotated[
        Path, typer.Option("--output-dir", "-d", help="Output directory")
    ] = Path("."),
    ext_type: Annotated[
        Optional[str], typer.Option("--type", "-t", help="Filter by extension type")
    ] = None,
):
    """Export all extensions to individual JSON files."""
    from .export_import import export_extension, save_export

    output_dir.mkdir(parents=True, exist_ok=True)
    with _get_client() as client:
        extensions = client.list_extensions()
        if ext_type:
            extensions = [e for e in extensions if e.extension_type == ext_type]

        for ext in extensions:
            export = export_extension(client, ext.extension_id)
            out_path = output_dir / f"{ext.extension_id}.json"
            save_export(export, out_path)
            console.print(f"  Exported {ext.extension_id}")

    print_success(f"Exported {len(extensions)} extension(s) to {output_dir}")


@ext_app.command("import")
@handle_errors
def ext_import(
    file: Annotated[Path, typer.Argument(help="Export JSON file to import")],
    extension_id: Annotated[
        Optional[str],
        typer.Option("--extension-id", "--id", help="Override extension ID"),
    ] = None,
    package_id: Annotated[
        Optional[int], typer.Option("--package-id", "-p", help="Override package ID")
    ] = None,
    enable: Annotated[
        bool, typer.Option("--enable/--no-enable", help="Enable after creation")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would be done")
    ] = False,
):
    """Import an extension from an export JSON file."""
    from .export_import import import_extension, load_export

    export = load_export(file)

    if dry_run:
        new_id = extension_id or export.extension.extension_id
        console.print("[yellow]DRY RUN - no changes will be made[/yellow]\n")
        console.print(f"Would create extension: [cyan]{new_id}[/cyan]")
        console.print(f"  Type:     {export.extension.extension_type}")
        console.print(f"  Assembly: {export.extension.assembly_name}")
        console.print(f"  Package:  {package_id or export.extension.package.id}")
        console.print(f"  Enabled:  {enable}")
        console.print(f"  Settings: {len(export.settings)}")
        console.print(f"  Filters:  {len(export.filter_configurations)}")
        return

    with _get_client() as client:
        created = import_extension(
            client,
            export,
            new_extension_id=extension_id,
            package_id=package_id,
            enable=enable,
        )

    print_success(f"Created extension: {created.extension_id}")


@ext_app.command("delete")
@handle_errors
def ext_delete(
    extension_id: Annotated[str, typer.Argument(help="Extension ID to delete")],
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Skip confirmation")
    ] = False,
):
    """Delete an extension."""
    if not yes:
        typer.confirm(f"Delete extension '{extension_id}'?", abort=True)
    with _get_client() as client:
        client.delete_extension(extension_id)
    print_success(f"Deleted extension: {extension_id}")


@ext_app.command("duplicate")
@handle_errors
def ext_duplicate(
    extension_id: Annotated[str, typer.Argument(help="Source extension ID")],
    new_id: Annotated[str, typer.Option("--new-id", help="New extension ID")],
    description: Annotated[
        Optional[str], typer.Option("--description", help="New description")
    ] = None,
    setting: Annotated[
        Optional[list[str]],
        typer.Option("--setting", "-s", help="Setting override as KEY=VALUE"),
    ] = None,
    package_id: Annotated[
        Optional[int], typer.Option("--package-id", "-p", help="Override package ID")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would be done")
    ] = False,
):
    """Duplicate an extension with a new ID and optional setting overrides."""
    from .duplicate import duplicate_single

    overrides = {}
    for s in setting or []:
        if "=" not in s:
            print_error(f"Invalid setting format '{s}'. Use KEY=VALUE.")
            raise typer.Exit(code=1)
        k, v = s.split("=", 1)
        overrides[k] = v

    with _get_client() as client:
        result = duplicate_single(
            client,
            source_extension_id=extension_id,
            new_extension_id=new_id,
            new_description=description,
            setting_overrides=overrides,
            package_id=package_id,
            dry_run=dry_run,
        )

    if dry_run:
        return

    if result.success:
        print_success(f"Created duplicate: {result.extension_id}")
    else:
        print_error(f"Failed: {result.error}")
        raise typer.Exit(code=1)


@ext_app.command("batch-duplicate")
@handle_errors
def ext_batch_duplicate(
    manifest_file: Annotated[Path, typer.Argument(help="YAML manifest file")],
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would be done")
    ] = False,
    continue_on_error: Annotated[
        bool,
        typer.Option("--continue-on-error", help="Don't stop on first failure"),
    ] = False,
    skip_existing: Annotated[
        bool,
        typer.Option("--skip-existing", help="Skip extensions that already exist"),
    ] = False,
):
    """Batch duplicate extensions from a YAML manifest."""
    from .duplicate import execute_batch_duplication, load_manifest

    manifest = load_manifest(manifest_file)

    if dry_run:
        console.print("[yellow]DRY RUN - no changes will be made[/yellow]\n")
        console.print(f"Source: [cyan]{manifest.source_extension_id}[/cyan]")
        if manifest.package_id:
            console.print(f"Package ID override: {manifest.package_id}")
        if manifest.defaults and manifest.defaults.setting_overrides:
            console.print("\nDefault overrides:")
            for o in manifest.defaults.setting_overrides:
                console.print(f"  {o.key} = {o.value}")
        console.print(f"\n{len(manifest.duplicates)} duplicate(s) to create:")
        for spec in manifest.duplicates:
            console.print(f"\n  [cyan]{spec.new_extension_id}[/cyan]")
            if spec.new_description:
                console.print(f"    Description: {spec.new_description}")
            for o in spec.setting_overrides:
                console.print(f"    {o.key} = {o.value}")
        return

    with _get_client() as client:
        results = execute_batch_duplication(
            client,
            manifest,
            continue_on_error=continue_on_error,
            skip_existing=skip_existing,
        )

    created = sum(1 for r in results if r.success and r.error is None)
    skipped = sum(1 for r in results if r.success and r.error is not None)
    failed = sum(1 for r in results if not r.success)

    console.print()
    for r in results:
        if r.success and r.error is None:
            console.print(f"  [green]OK[/green]   {r.extension_id}")
        elif r.success and r.error:
            console.print(f"  [yellow]SKIP[/yellow] {r.extension_id}: {r.error}")
        else:
            console.print(f"  [red]FAIL[/red] {r.extension_id}: {r.error}")

    parts = [f"{created} created"]
    if skipped:
        parts.append(f"{skipped} skipped")
    parts.append(f"{failed} failed")
    console.print(f"\n{', '.join(parts)}")
    if failed > 0:
        raise typer.Exit(code=1)


@ext_app.command("batch-update")
@handle_errors
def ext_batch_update(
    manifest_file: Annotated[Path, typer.Argument(help="YAML update manifest file")],
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Show what would be done")
    ] = False,
    continue_on_error: Annotated[
        bool,
        typer.Option("--continue-on-error", help="Don't stop on first failure"),
    ] = False,
):
    """Batch update settings on existing extensions from a YAML manifest."""
    from .duplicate import execute_batch_update, load_update_manifest

    manifest = load_update_manifest(manifest_file)

    if dry_run:
        console.print("[yellow]DRY RUN - no changes will be made[/yellow]\n")
        if manifest.defaults and manifest.defaults.setting_overrides:
            console.print("Default overrides (applied to all):")
            for o in manifest.defaults.setting_overrides:
                console.print(f"  {o.key} = {o.value}")
        console.print(f"\n{len(manifest.extensions)} extension(s) to update:")
        for spec in manifest.extensions:
            console.print(f"\n  [cyan]{spec.extension_id}[/cyan]")
            for o in spec.setting_overrides:
                console.print(f"    {o.key} = {o.value}")
        return

    with _get_client() as client:
        results = execute_batch_update(
            client,
            manifest,
            continue_on_error=continue_on_error,
        )

    succeeded = sum(1 for r in results if r.success)
    failed = sum(1 for r in results if not r.success)

    console.print()
    for r in results:
        if r.success:
            console.print(f"  [green]OK[/green]   {r.extension_id} ({r.settings_updated} settings)")
        else:
            console.print(f"  [red]FAIL[/red] {r.extension_id}: {r.error}")

    console.print(f"\n{succeeded} updated, {failed} failed")
    if failed > 0:
        raise typer.Exit(code=1)


# -- lifecycle commands ---


@ext_app.command("enable")
@handle_errors
def ext_enable(extension_id: Annotated[str, typer.Argument(help="Extension ID")]):
    """Enable an extension."""
    with _get_client() as client:
        status = client.enable(extension_id)
    status_display(extension_id, status)


@ext_app.command("disable")
@handle_errors
def ext_disable(extension_id: Annotated[str, typer.Argument(help="Extension ID")]):
    """Disable an extension."""
    with _get_client() as client:
        status = client.disable(extension_id)
    status_display(extension_id, status)


@ext_app.command("pause")
@handle_errors
def ext_pause(extension_id: Annotated[str, typer.Argument(help="Extension ID")]):
    """Pause an extension."""
    with _get_client() as client:
        status = client.pause(extension_id)
    status_display(extension_id, status)


@ext_app.command("resume")
@handle_errors
def ext_resume(extension_id: Annotated[str, typer.Argument(help="Extension ID")]):
    """Resume a paused extension."""
    with _get_client() as client:
        status = client.resume(extension_id)
    status_display(extension_id, status)


@ext_app.command("run")
@handle_errors
def ext_run(extension_id: Annotated[str, typer.Argument(help="Extension ID")]):
    """Run a scheduled extension."""
    with _get_client() as client:
        client.run_extension(extension_id)
    print_success(f"Started run for {extension_id}")


@ext_app.command("test")
@handle_errors
def ext_test(extension_id: Annotated[str, typer.Argument(help="Extension ID")]):
    """Test an extension."""
    with _get_client() as client:
        result = client.test_extension(extension_id)
    console.print(f"Test result: {result}")


@ext_app.command("status")
@handle_errors
def ext_status(extension_id: Annotated[str, typer.Argument(help="Extension ID")]):
    """Get extension status."""
    with _get_client() as client:
        status = client.get_status(extension_id)
    status_display(extension_id, status)


# ===================================================================
# Settings commands
# ===================================================================


@settings_app.command("list")
@handle_errors
def settings_list(
    extension_id: Annotated[str, typer.Argument(help="Extension ID")],
    fmt: Annotated[
        str, typer.Option("--format", "-f", help="Output format: table or json")
    ] = "table",
):
    """List all settings for an extension."""
    with _get_client() as client:
        ext_settings = client.get_settings(extension_id)
    if fmt == "json":
        print_json([s.model_dump() for s in ext_settings])
    else:
        console.print(settings_table(ext_settings))


@settings_app.command("set")
@handle_errors
def settings_set(
    extension_id: Annotated[str, typer.Argument(help="Extension ID")],
    key: Annotated[str, typer.Argument(help="Setting key")],
    value: Annotated[str, typer.Argument(help="Setting value")],
):
    """Add or update a setting."""
    from .models import ExtensionSettingModel

    with _get_client() as client:
        result = client.put_setting(
            extension_id, ExtensionSettingModel(key=key, value=value)
        )
    print_success(f"Set {result.key} = {result.value}")


@settings_app.command("delete")
@handle_errors
def settings_delete(
    extension_id: Annotated[str, typer.Argument(help="Extension ID")],
    key: Annotated[str, typer.Argument(help="Setting key")],
):
    """Delete a setting."""
    with _get_client() as client:
        client.delete_setting(extension_id, key)
    print_success(f"Deleted setting: {key}")


@settings_app.command("reload")
@handle_errors
def settings_reload(
    extension_id: Annotated[str, typer.Argument(help="Extension ID")],
):
    """Reload settings for an extension."""
    with _get_client() as client:
        client.reload_settings(extension_id)
    print_success(f"Reloaded settings for {extension_id}")


@settings_app.command("apply-defaults")
@handle_errors
def settings_apply_defaults(
    extension_id: Annotated[str, typer.Argument(help="Extension ID")],
):
    """Apply default settings for an extension."""
    with _get_client() as client:
        result = client.apply_default_settings(extension_id)
    console.print(settings_table(result))
    print_success(f"Applied defaults for {extension_id}")


# ===================================================================
# Packages commands
# ===================================================================


@packages_app.command("list")
@handle_errors
def packages_list(
    fmt: Annotated[
        str, typer.Option("--format", "-f", help="Output format: table or json")
    ] = "table",
):
    """List all packages."""
    with _get_client() as client:
        pkgs = client.list_packages()
    if fmt == "json":
        print_json([p.model_dump(by_alias=True) for p in pkgs])
    else:
        console.print(packages_table(pkgs))


@packages_app.command("get")
@handle_errors
def packages_get(
    package_id: Annotated[int, typer.Argument(help="Package ID")],
):
    """Get package info."""
    with _get_client() as client:
        pkg = client.get_package(package_id)
    print_json(pkg.model_dump(by_alias=True))


@packages_app.command("download")
@handle_errors
def packages_download(
    package_id: Annotated[int, typer.Argument(help="Package ID")],
    output: Annotated[
        Optional[Path], typer.Option("--output", "-o", help="Output file path")
    ] = None,
):
    """Download a package's content."""
    import base64

    with _get_client() as client:
        content = client.get_package_content(package_id)

    if not content.data:
        print_error("Package has no content")
        raise typer.Exit(code=1)

    file_bytes = base64.b64decode(content.data)
    out_path = output or Path(content.file_name or f"package_{package_id}.zip")
    out_path.write_bytes(file_bytes)
    print_success(f"Downloaded to {out_path} ({len(file_bytes)} bytes)")


@packages_app.command("upload")
@handle_errors
def packages_upload(
    file: Annotated[Path, typer.Argument(help="File to upload")],
    replace: Annotated[
        Optional[int],
        typer.Option("--replace", help="Replace existing package ID"),
    ] = None,
):
    """Upload a package."""
    import base64

    from .models import Base64FileModel

    if not file.exists():
        print_error(f"File not found: {file}")
        raise typer.Exit(code=1)

    data = base64.b64encode(file.read_bytes()).decode()
    file_model = Base64FileModel(file_name=file.name, data=data)

    with _get_client() as client:
        if replace is not None:
            pkg = client.replace_package(replace, file_model)
            print_success(f"Replaced package {replace} -> v{pkg.version}")
        else:
            pkg = client.upload_package(file_model)
            print_success(f"Uploaded package ID={pkg.id}")


# ===================================================================
# Restart service
# ===================================================================


@app.command("restart-service")
@handle_errors
def restart_service(
    yes: Annotated[
        bool, typer.Option("--yes", "-y", help="Skip confirmation")
    ] = False,
):
    """Restart all extensions (extension service restart)."""
    if not yes:
        typer.confirm(
            "This will restart ALL extensions. Continue?", abort=True
        )
    with _get_client() as client:
        client.restart_service()
    print_success("Extension service restart initiated")
