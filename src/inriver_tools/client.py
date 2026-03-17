"""HTTP client wrapping all inRiver REST API calls."""

from __future__ import annotations

import time

import httpx

from .config import AppConfig
from .models import (
    Base64FileModel,
    ConnectEventFilterConfigurationModel,
    ConnectEventFilterTypeModel,
    ConnectorStateModel,
    ExtensionApiKeyModel,
    ExtensionCreationModel,
    ExtensionModel,
    ExtensionSettingModel,
    ExtensionStatusModel,
    PackageModel,
    RunningExtensionModel,
)


# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class InRiverApiError(Exception):
    """Base exception for API errors."""

    def __init__(self, status_code: int, message: str):
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code


class AuthenticationError(InRiverApiError):
    def __init__(self, message: str = "Invalid or missing API key"):
        super().__init__(401, message)


class NotFoundError(InRiverApiError):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(404, message)


class ConflictError(InRiverApiError):
    def __init__(self, message: str = "Resource already exists"):
        super().__init__(409, message)


class RateLimitError(InRiverApiError):
    def __init__(self, retry_after: str | None = None):
        super().__init__(429, "Rate limited")
        self.retry_after = retry_after


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------

MAX_RETRIES = 3
INITIAL_BACKOFF = 2.0


class InRiverClient:
    """Wraps the inRiver REST API with typed methods and error handling."""

    def __init__(self, config: AppConfig):
        self.base_url = config.base_url
        self._client = httpx.Client(
            base_url=config.base_url,
            headers={
                "X-inRiver-APIKey": config.api_key,
                "Accept": "application/json",
            },
            timeout=httpx.Timeout(60.0, connect=10.0),
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    # -- internal request with retry ------------------------------------------

    def _request(
        self,
        method: str,
        path: str,
        **kwargs,
    ) -> httpx.Response:
        backoff = INITIAL_BACKOFF
        for attempt in range(MAX_RETRIES + 1):
            response = self._client.request(method, path, **kwargs)

            if response.status_code == 429:
                if attempt == MAX_RETRIES:
                    raise RateLimitError(response.headers.get("Retry-After"))
                wait = float(response.headers.get("Retry-After", backoff))
                time.sleep(wait)
                backoff *= 2
                continue

            self._raise_for_status(response)
            return response

        raise RateLimitError()  # unreachable but satisfies type checker

    def _raise_for_status(self, response: httpx.Response) -> None:
        if response.is_success:
            return
        body = response.text
        code = response.status_code
        if code == 401:
            raise AuthenticationError(body or "Invalid API key")
        if code == 404:
            raise NotFoundError(body or "Not found")
        if code == 409:
            raise ConflictError(body or "Conflict")
        # inRiver returns 400 for duplicate extension IDs
        if code == 400 and "already exists" in body.lower():
            raise ConflictError(body)
        raise InRiverApiError(code, body or response.reason_phrase or "Unknown error")

    # -----------------------------------------------------------------------
    # Extensions CRUD
    # -----------------------------------------------------------------------

    def list_extensions(self) -> list[ExtensionModel]:
        r = self._request("GET", "/extensions")
        return [ExtensionModel.model_validate(e) for e in r.json()]

    def get_extension(self, extension_id: str) -> ExtensionModel:
        r = self._request("GET", f"/extensions/{extension_id}")
        return ExtensionModel.model_validate(r.json())

    def create_extension(self, creation: ExtensionCreationModel) -> ExtensionModel:
        r = self._request(
            "POST",
            "/extensions",
            json=creation.model_dump(by_alias=True, exclude_none=True),
        )
        return ExtensionModel.model_validate(r.json())

    def delete_extension(self, extension_id: str) -> None:
        self._request("DELETE", f"/extensions/{extension_id}")

    # -----------------------------------------------------------------------
    # Extension settings
    # -----------------------------------------------------------------------

    def get_settings(self, extension_id: str) -> list[ExtensionSettingModel]:
        r = self._request("GET", f"/extensions/{extension_id}/settings")
        return [ExtensionSettingModel.model_validate(s) for s in r.json()]

    def put_setting(
        self, extension_id: str, setting: ExtensionSettingModel
    ) -> ExtensionSettingModel:
        r = self._request(
            "PUT",
            f"/extensions/{extension_id}/settings",
            json=setting.model_dump(),
        )
        return ExtensionSettingModel.model_validate(r.json())

    def delete_setting(self, extension_id: str, key: str) -> None:
        self._request("DELETE", f"/extensions/{extension_id}/settings/{key}")

    def reload_settings(self, extension_id: str) -> None:
        self._request("POST", f"/extensions/{extension_id}/settings:reload")

    def apply_default_settings(
        self, extension_id: str
    ) -> list[ExtensionSettingModel]:
        r = self._request(
            "POST", f"/extensions/{extension_id}/settings:applydefaults"
        )
        return [ExtensionSettingModel.model_validate(s) for s in r.json()]

    # -----------------------------------------------------------------------
    # Filter configurations
    # -----------------------------------------------------------------------

    def get_filter_configurations(
        self, extension_id: str
    ) -> list[ConnectEventFilterConfigurationModel]:
        r = self._request(
            "GET", f"/extensions/{extension_id}/filterconfigurations"
        )
        return [
            ConnectEventFilterConfigurationModel.model_validate(f)
            for f in r.json()
        ]

    def put_filter_configurations(
        self,
        extension_id: str,
        filters: list[ConnectEventFilterConfigurationModel],
    ) -> list[ConnectEventFilterConfigurationModel]:
        r = self._request(
            "PUT",
            f"/extensions/{extension_id}/filterconfigurations",
            json=[f.model_dump(by_alias=True) for f in filters],
        )
        return [
            ConnectEventFilterConfigurationModel.model_validate(f)
            for f in r.json()
        ]

    def get_filter_types(
        self, extension_id: str
    ) -> list[ConnectEventFilterTypeModel]:
        r = self._request("GET", f"/extensions/{extension_id}/filtertypes")
        return [ConnectEventFilterTypeModel.model_validate(f) for f in r.json()]

    # -----------------------------------------------------------------------
    # Extension lifecycle
    # -----------------------------------------------------------------------

    def get_status(self, extension_id: str) -> ExtensionStatusModel:
        r = self._request("GET", f"/extensions/{extension_id}/status")
        return ExtensionStatusModel.model_validate(r.json())

    def enable(self, extension_id: str) -> ExtensionStatusModel:
        r = self._request("POST", f"/extensions/{extension_id}:enable")
        return ExtensionStatusModel.model_validate(r.json())

    def disable(self, extension_id: str) -> ExtensionStatusModel:
        r = self._request("POST", f"/extensions/{extension_id}:disable")
        return ExtensionStatusModel.model_validate(r.json())

    def pause(self, extension_id: str) -> ExtensionStatusModel:
        r = self._request("POST", f"/extensions/{extension_id}:pause")
        return ExtensionStatusModel.model_validate(r.json())

    def resume(self, extension_id: str) -> ExtensionStatusModel:
        r = self._request("POST", f"/extensions/{extension_id}:resume")
        return ExtensionStatusModel.model_validate(r.json())

    def run_extension(self, extension_id: str) -> None:
        self._request("POST", f"/extensions/{extension_id}:run")

    def test_extension(self, extension_id: str) -> str:
        r = self._request("POST", f"/extensions/{extension_id}:test")
        return r.text

    def is_running(self, extension_id: str) -> RunningExtensionModel:
        r = self._request("GET", f"/extensions/{extension_id}:isrunning")
        return RunningExtensionModel.model_validate(r.json())

    # -----------------------------------------------------------------------
    # Extension API key
    # -----------------------------------------------------------------------

    def set_extension_api_key(
        self, extension_id: str, api_key: str
    ) -> None:
        self._request(
            "PUT",
            f"/extensions/{extension_id}/apikey",
            json=ExtensionApiKeyModel(api_key=api_key).model_dump(by_alias=True),
        )

    # -----------------------------------------------------------------------
    # Connector states
    # -----------------------------------------------------------------------

    def list_connector_states(self) -> list[ConnectorStateModel]:
        r = self._request("GET", "/extensions/connectorstates")
        return [ConnectorStateModel.model_validate(s) for s in r.json()]

    def get_connector_states(
        self, connector_id: str
    ) -> list[ConnectorStateModel]:
        r = self._request(
            "GET", f"/extensions/connectorstates/{connector_id}"
        )
        return [ConnectorStateModel.model_validate(s) for s in r.json()]

    def add_connector_state(
        self, state: ConnectorStateModel
    ) -> ConnectorStateModel:
        r = self._request(
            "POST",
            "/extensions/connectorstates",
            json=state.model_dump(by_alias=True, exclude_none=True),
        )
        return ConnectorStateModel.model_validate(r.json())

    def update_connector_state(
        self, state_id: int, state: ConnectorStateModel
    ) -> ConnectorStateModel:
        r = self._request(
            "PUT",
            f"/extensions/connectorstates/{state_id}",
            json=state.model_dump(by_alias=True, exclude_none=True),
        )
        return ConnectorStateModel.model_validate(r.json())

    def delete_connector_state(self, state_id: int) -> None:
        self._request("DELETE", f"/extensions/connectorstates/{state_id}")

    def delete_all_connector_states(self) -> None:
        self._request("DELETE", "/extensions/connectorstates")

    def delete_connector_states_for(self, connector_id: str) -> None:
        self._request(
            "DELETE", f"/extensions/connectorstates/connector/{connector_id}"
        )

    # -----------------------------------------------------------------------
    # Extension statistics
    # -----------------------------------------------------------------------

    def get_statistics(self, extension_id: str) -> dict:
        r = self._request("GET", f"/extensions/{extension_id}/statistics")
        return r.json()

    # -----------------------------------------------------------------------
    # Extension manager
    # -----------------------------------------------------------------------

    def restart_service(self) -> None:
        self._request("PUT", "/extensionmanager:restartservice")

    # -----------------------------------------------------------------------
    # Packages
    # -----------------------------------------------------------------------

    def list_packages(self) -> list[PackageModel]:
        r = self._request("GET", "/packages")
        return [PackageModel.model_validate(p) for p in r.json()]

    def get_package(self, package_id: int) -> PackageModel:
        r = self._request("GET", f"/packages/{package_id}")
        return PackageModel.model_validate(r.json())

    def get_package_content(self, package_id: int) -> Base64FileModel:
        r = self._request("GET", f"/packages/{package_id}/content")
        return Base64FileModel.model_validate(r.json())

    def upload_package(self, file_model: Base64FileModel) -> PackageModel:
        r = self._request(
            "POST",
            "/packages:uploadbase64",
            json=file_model.model_dump(by_alias=True, exclude_none=True),
        )
        return PackageModel.model_validate(r.json())

    def replace_package(
        self, package_id: int, file_model: Base64FileModel
    ) -> PackageModel:
        r = self._request(
            "POST",
            f"/packages/{package_id}:uploadandreplacebase64",
            json=file_model.model_dump(by_alias=True, exclude_none=True),
        )
        return PackageModel.model_validate(r.json())

    def delete_package(self, package_id: int) -> None:
        self._request("DELETE", f"/packages/{package_id}")

    # -----------------------------------------------------------------------
    # Error / queue messages
    # -----------------------------------------------------------------------

    def get_error_messages(
        self, page_number: int = 1, page_size: int = 50
    ) -> list[dict]:
        r = self._request(
            "GET",
            "/extensions/error",
            params={"pageNumber": page_number, "pageSize": page_size},
        )
        return r.json()

    def get_queue_messages(
        self, page_number: int = 1, page_size: int = 50
    ) -> list[dict]:
        r = self._request(
            "GET",
            "/extensions/queue",
            params={"pageNumber": page_number, "pageSize": page_size},
        )
        return r.json()
