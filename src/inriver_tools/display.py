"""Rich console output helpers for formatting API data."""

from __future__ import annotations

import json
from typing import Any

from rich.console import Console
from rich.table import Table

from .models import (
    ExtensionModel,
    ExtensionSettingModel,
    ExtensionStatusModel,
    PackageModel,
)

console = Console()
err_console = Console(stderr=True)


def extensions_table(extensions: list[ExtensionModel]) -> Table:
    table = Table(title="Extensions")
    table.add_column("Extension ID", style="cyan")
    table.add_column("Type")
    table.add_column("Assembly")
    table.add_column("Enabled", justify="center")
    table.add_column("Paused", justify="center")
    table.add_column("Pkg ID", justify="right")
    table.add_column("Description")
    for ext in extensions:
        table.add_row(
            ext.extension_id,
            ext.extension_type,
            ext.assembly_name or "",
            "Yes" if ext.status.is_enabled else "No",
            "Yes" if ext.status.is_paused else "No",
            str(ext.package.id),
            (ext.extension_description or "")[:40],
        )
    return table


def settings_table(settings: list[ExtensionSettingModel]) -> Table:
    table = Table(title="Settings")
    table.add_column("Key", style="cyan")
    table.add_column("Value")
    for s in settings:
        table.add_row(s.key, s.value)
    return table


def packages_table(packages: list[PackageModel]) -> Table:
    table = Table(title="Packages")
    table.add_column("ID", justify="right", style="cyan")
    table.add_column("File Name")
    table.add_column("Version", justify="right")
    table.add_column("Created")
    table.add_column("Modified")
    for p in packages:
        table.add_row(
            str(p.id),
            p.file_name or "",
            str(p.version),
            p.created_date or "",
            p.modified_date or "",
        )
    return table


def status_display(extension_id: str, status: ExtensionStatusModel) -> None:
    console.print(f"Extension: [cyan]{extension_id}[/cyan]")
    enabled = "[green]Enabled[/green]" if status.is_enabled else "[red]Disabled[/red]"
    paused = "[yellow]Paused[/yellow]" if status.is_paused else "Not Paused"
    console.print(f"  Status: {enabled}, {paused}")


def print_json(data: Any) -> None:
    console.print_json(json.dumps(data, default=str))


def print_error(message: str) -> None:
    err_console.print(f"[red]Error:[/red] {message}")


def print_success(message: str) -> None:
    console.print(f"[green]{message}[/green]")


def print_warning(message: str) -> None:
    console.print(f"[yellow]{message}[/yellow]")
