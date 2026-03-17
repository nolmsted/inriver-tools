"""Pydantic models for inRiver API objects, export format, and duplication manifests."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# API response / request models
# ---------------------------------------------------------------------------


class ExtensionStatusModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    is_enabled: bool = Field(alias="isEnabled")
    is_paused: bool = Field(alias="isPaused")


class PackageModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: int
    created_date: Optional[str] = Field(default=None, alias="createdDate")
    modified_date: Optional[str] = Field(default=None, alias="modifiedDate")
    file_name: Optional[str] = Field(default=None, alias="fileName")
    version: int = 0


class ExtensionModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    extension_id: str = Field(alias="extensionId")
    extension_type: str = Field(alias="extensionType")
    assembly_name: Optional[str] = Field(default=None, alias="assemblyName")
    assembly_type: Optional[str] = Field(default=None, alias="assemblyType")
    status: ExtensionStatusModel
    package: PackageModel
    extension_description: Optional[str] = Field(default=None, alias="extensionDescription")


class ExtensionCreationModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    assembly_name: str = Field(alias="assemblyName")
    assembly_type: str = Field(alias="assemblyType")
    extension_id: str = Field(alias="extensionId")
    extension_type: str = Field(alias="extensionType")
    package_id: int = Field(alias="packageId")
    is_enabled: bool = Field(default=False, alias="isEnabled")
    extension_description: Optional[str] = Field(default=None, alias="extensionDescription")


class ExtensionSettingModel(BaseModel):
    key: str
    value: str


class ConnectEventFilterConfigurationModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    filter_type: str = Field(alias="filterType")
    configuration: Optional[list[str]] = None


class ConnectEventFilterTypeModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    filter_type_name: str = Field(alias="filterTypeName")
    available_filter_values: Optional[list[str]] = Field(
        default=None, alias="availableFilterValues"
    )


class ConnectorStateModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: Optional[int] = None
    connector_id: Optional[str] = Field(default=None, alias="connectorId")
    data: Optional[str] = None
    created: Optional[datetime] = None
    modified: Optional[datetime] = None


class RunningExtensionModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    is_running: bool = Field(alias="isRunning")


class ExtensionApiKeyModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    api_key: str = Field(alias="apiKey")


class Base64FileModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    file_name: Optional[str] = Field(default=None, alias="fileName")
    data: Optional[str] = None


# ---------------------------------------------------------------------------
# Export file format
# ---------------------------------------------------------------------------


class ExtensionExport(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    extension: ExtensionModel
    settings: list[ExtensionSettingModel]
    filter_configurations: list[ConnectEventFilterConfigurationModel] = Field(
        alias="filterConfigurations", default_factory=list
    )
    exported_at: datetime = Field(alias="exportedAt")
    source_environment: str = Field(alias="sourceEnvironment")


# ---------------------------------------------------------------------------
# Batch duplication manifest
# ---------------------------------------------------------------------------


class SettingOverride(BaseModel):
    key: str
    value: str


class DuplicateSpec(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    new_extension_id: str = Field(alias="new_extension_id")
    new_description: Optional[str] = Field(default=None, alias="new_description")
    setting_overrides: list[SettingOverride] = Field(
        default_factory=list, alias="setting_overrides"
    )


class DuplicationDefaults(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    setting_overrides: list[SettingOverride] = Field(
        default_factory=list, alias="setting_overrides"
    )


class DuplicationManifest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    source_extension_id: str = Field(alias="source_extension_id")
    package_id: Optional[int] = Field(default=None, alias="package_id")
    defaults: Optional[DuplicationDefaults] = None
    duplicates: list[DuplicateSpec]


# ---------------------------------------------------------------------------
# Batch update manifest
# ---------------------------------------------------------------------------


class UpdateSpec(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    extension_id: str = Field(alias="extension_id")
    setting_overrides: list[SettingOverride] = Field(
        default_factory=list, alias="setting_overrides"
    )


class UpdateManifest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    defaults: Optional[DuplicationDefaults] = None
    extensions: list[UpdateSpec]
