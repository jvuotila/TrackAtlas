"""Owner authorization and the in-memory vault lifecycle."""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import Awaitable, Callable
from datetime import UTC, tzinfo
from enum import StrEnum
from functools import partial
from pathlib import Path
from sqlite3 import (
    SQLITE_CANTOPEN,
    SQLITE_FULL,
    SQLITE_IOERR,
    SQLITE_NOMEM,
    SQLITE_PERM,
    SQLITE_READONLY,
    Connection,
)
from typing import Any, Literal, NotRequired, TypedDict, TypeGuard, cast

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util
from sqlcipher3 import dbapi2 as sqlcipher

from .activity_metrics import GPXPreview, TCXPreview, preview_gpx, preview_recording
from .activity_query import (
    MAP_QUALITY_LEVELS,
    ActivityFilters,
    ActivitySpeeds,
    BulkDeleteError,
    BulkDeleteRequest,
    MapDetail,
    MapResultCache,
    activity_detail,
    activity_detail_metrics,
    bulk_delete_activities,
    library_map,
    list_activities,
)
from .backup_input import BackupBackendUnavailable
from .classifications import (
    BulkClassificationEdit,
    Classification,
    ClassificationError,
    ClassificationKind,
    add_missing_year_tags,
    bulk_edit_activity_links,
    category_color,
    delete_classification,
    list_classifications,
    save_classification,
)
from .gpx import GPXError, GPXLimitError
from .import_archive import ArchivePreview, InvalidArchive, preview_archive
from .poster import PosterActivity, poster_activity
from .poster_styles import delete_style, list_styles, save_style
from .recovery_backup import (
    create_recovery_backup,
    is_recovery_backup,
    restore_recovery_backup,
)
from .recovery_slots import (
    open_compatible_vault,
    prepare_recovery_vault,
    recovery_enabled,
    replace_passphrase_slot,
    verify_compatible_passphrase,
    verify_recovery_key,
)
from .reports import HighlightMetric, ReportKind, ReportMode, UsageReport, usage_report
from .road_matching import (
    ROAD_MATCH_PORT,
    ROAD_PROFILES,
    RoadMatcherUnavailable,
    async_match_roads,
    has_road_match,
    road_candidates,
    road_preference,
    road_source,
    save_road_matches,
    set_road_preferences,
)
from .staged_backup import EncryptedBackupStage
from .storage import (
    DATABASE,
    RESTORE_INPUT_ERRORS,
    STORAGE_ERRORS,
    ActivityMetadata,
    GPXFile,
    GPXFilePage,
    ImportChoices,
    ImportResult,
    VaultArchive,
    archive_vault,
    attach_activity_source,
    change_vault_passphrase,
    create_temporary_encrypted_backup,
    create_vault,
    delete_activity,
    delete_vault_archive,
    ensure_activity_metrics,
    import_gpx,
    import_recording,
    list_gpx_files,
    list_vault_archives,
    load_vault_owner,
    prepare_archived_vault,
    publish_restore_candidate,
    read_activity_metadata,
    read_original_activity,
    restore_candidate_from_stage,
    save_activity_metadata,
)
from .tcx import TCXUnsupported

IDLE_MINUTES = (0, 5, 15, 30, 1440, 10080, 43200)
RETRY_SECONDS = 5
USER_OPTIONS = "vault_users"
PANEL_LANGUAGES = ("auto", "en", "fi", "sv")


class Transport(StrEnum):
    """Server-classified transport for a vault request."""

    SECURE = "secure"
    LOCAL_HTTP = "local_http"
    OTHER_HTTP = "other_http"


class VaultError(Exception):
    """Safe error for an authenticated request."""

    def __init__(self, code: str, status: int) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


class HeatmapStyle(TypedDict):
    """Optional custom endpoints and number of intermediate colors."""

    start: str | None
    end: str | None
    steps: int


def parse_heatmap_style(
    start: object, end: object, steps: object
) -> HeatmapStyle | None:
    """Validate a heatmap preference from the API or stored options."""
    start_color = category_color(start)
    end_color = category_color(end)
    if (
        (start is not None and start_color is None)
        or (end is not None and end_color is None)
        or type(steps) is not int
        or not 0 <= steps <= 10
    ):
        return None
    return {"start": start_color, "end": end_color, "steps": steps}


class PlannerLayers(TypedDict):
    """Non-sensitive display choices for the local route planner."""

    gates: bool
    dark: bool
    condition: bool
    hillshade: bool
    terrain: bool
    pavement_roads: NotRequired[bool]
    pavement_cycling: NotRequired[bool]
    pavement_gravel: NotRequired[bool]


def parse_planner_layers(value: object) -> PlannerLayers | None:
    """Accept only the supported layer switches, with boolean values."""
    existing = {"gates", "dark", "condition", "hillshade", "terrain"}
    pavement = {"pavement_roads", "pavement_cycling", "pavement_gravel"}
    if (
        not isinstance(value, dict)
        or value.keys() not in (existing, existing | pavement)
        or not all(isinstance(enabled, bool) for enabled in value.values())
    ):
        return None
    return cast(PlannerLayers, value)


def valid_top_speed_limit(value: object) -> TypeGuard[int]:
    """Accept only non-negative whole km/h representable in the panel."""
    return type(value) is int and 0 <= value <= 2**53 - 1


class VaultStatus(TypedDict):
    """Non-sensitive lifecycle state shown to the authorized caller."""

    state: str
    idle_minutes: int
    local_http_enabled: bool
    osm_allowed: bool
    language: str
    road_matching_enabled: NotRequired[bool]
    road_matching_active: NotRequired[bool]
    road_matching_profile: NotRequired[str]
    map_radius_km: NotRequired[int]
    map_fit: NotRequired[bool]
    map_quality: NotRequired[str]
    heatmap_style: NotRequired[HeatmapStyle]
    planner_layers: NotRequired[PlannerLayers]
    planner_active: NotRequired[bool]
    top_speed_display_limit_kmh: NotRequired[int]
    top_speed_display_limit_enabled: NotRequired[bool]
    recovery_configured: bool


class Vault:
    """Serialize access to one vault and keep unlocking material in SQLCipher."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry[VaultRuntime],
        directory: Path,
        *,
        user_id: str | None = None,
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.directory = directory
        self.user_id = user_id
        self.owner: str | None = None
        self.available = True
        self._active = True
        self._database: Connection | None = None
        self._recovery_enabled = False
        self._pending_recovery: tuple[str, str] | None = None
        self._pending_recovery_timeout: asyncio.TimerHandle | None = None
        self._mutex = asyncio.Lock()
        self._cancel_idle: Callable[[], None] | None = None
        self._generation = 0
        self._retry_after = 0.0
        self._upload_pending = False
        self._map_view: tuple[ActivityFilters, bool] | None = None
        self._map_cache = MapResultCache()
        self._road_task: asyncio.Task[Any] | None = None

    async def async_load(self) -> None:
        """Load the public owner binding. A damaged vault remains unavailable."""
        try:
            self.owner = await self.hass.async_add_executor_job(
                load_vault_owner, self.directory, self.user_id
            )
            if self.owner is not None:
                self._recovery_enabled = await self.hass.async_add_executor_job(
                    recovery_enabled, self.directory
                )
            if self.user_id is not None and self.owner not in (None, self.user_id):
                self.available = False
        except STORAGE_ERRORS:
            self.available = False

    async def _is_eligible_user(self, user_id: str) -> bool:
        user = await self.hass.auth.async_get_user(user_id)
        return bool(user and user.is_active and not user.system_generated)

    async def _authorize(self, user_id: str) -> None:
        if not self._active:
            raise VaultError("not_loaded", 503)
        expected_owner = self.user_id or self.owner
        if expected_owner is not None and expected_owner != user_id:
            raise VaultError("forbidden", 403)
        if not await self._is_eligible_user(user_id):
            if self.owner == user_id:
                await self._close()
            raise VaultError("forbidden", 403)
        if not self._active:
            raise VaultError("not_loaded", 503)
        if not self.available:
            raise VaultError("vault_unavailable", 503)

    def _options(self) -> dict[str, object]:
        if self.user_id is None:
            return dict(self.entry.options)
        return dict(self.entry.options.get(USER_OPTIONS, {}).get(self.user_id, {}))

    def _store_options(self, options: dict[str, object]) -> None:
        if self.user_id is not None:
            per_user = dict(self.entry.options.get(USER_OPTIONS, {}))
            if options:
                per_user[self.user_id] = options
            else:
                per_user.pop(self.user_id, None)
            options = dict(self.entry.options)
            if per_user:
                options[USER_OPTIONS] = per_user
            else:
                options.pop(USER_OPTIONS, None)
        self.hass.config_entries.async_update_entry(self.entry, options=options)

    def _idle_minutes(self) -> int:
        value = self._options().get("idle_minutes")
        return value if type(value) is int and value in IDLE_MINUTES else 15

    def _status(self) -> VaultStatus:
        if self.owner is None:
            state = "uninitialized"
        elif self._database is None:
            state = "locked"
        else:
            state = "unlocked"
        status: VaultStatus = {
            "state": state,
            "idle_minutes": self._idle_minutes(),
            "local_http_enabled": self._local_http_enabled(),
            "osm_allowed": self._options().get("allow_osm") is True,
            "language": "auto",
            "recovery_configured": self._recovery_enabled,
        }
        options = self._options()
        language = options.get("language")
        if isinstance(language, str):
            status["language"] = language if language in PANEL_LANGUAGES else "en"
        radius = options.get("map_radius_km")
        if type(radius) is int and 1 <= radius <= 1000:
            status["map_radius_km"] = radius
        if options.get("map_fit") is True:
            status["map_fit"] = True
        quality = options.get("map_quality")
        if isinstance(quality, str) and quality in MAP_QUALITY_LEVELS:
            status["map_quality"] = quality
        heatmap = options.get("heatmap_style")
        if isinstance(heatmap, dict):
            style = parse_heatmap_style(
                heatmap.get("start"), heatmap.get("end"), heatmap.get("steps")
            )
            if style is not None:
                status["heatmap_style"] = style
        status["planner_active"] = options.get("planner_active") is True
        planner_layers = parse_planner_layers(options.get("planner_layers"))
        if planner_layers is not None:
            status["planner_layers"] = planner_layers
        display_limit = options.get("top_speed_display_limit_kmh")
        if valid_top_speed_limit(display_limit):
            status["top_speed_display_limit_kmh"] = display_limit
        display_limit_enabled = options.get("top_speed_display_limit_enabled")
        if isinstance(display_limit_enabled, bool):
            status["top_speed_display_limit_enabled"] = display_limit_enabled
        profile = options.get("road_matching_profile")
        if profile in ROAD_PROFILES:
            status["road_matching_profile"] = profile
        if self._database is not None and self._road_task is not None:
            status["road_matching_active"] = True
        if ROAD_MATCH_PORT in self.hass.data:
            status["road_matching_enabled"] = (
                self._options().get("use_road_matches") is True
            )
        return status

    def _local_http_enabled(self) -> bool:
        return (
            self.owner is not None and self._options().get("allow_local_http") is True
        )

    def _require_transport(
        self, transport: Transport, *, setup_opt_in: bool = False
    ) -> None:
        if transport is Transport.SECURE:
            return
        if transport is Transport.LOCAL_HTTP and (
            setup_opt_in or self._local_http_enabled()
        ):
            return
        raise VaultError("secure_transport", 400)

    def _store_transport(self, enabled: bool) -> None:
        options = self._options()
        if enabled:
            options["allow_local_http"] = True
        else:
            options.pop("allow_local_http", None)
        self._store_options(options)

    async def async_set_local_http(
        self, user_id: str, transport: Transport, enabled: bool
    ) -> VaultStatus:
        """Change the configured owner's transport policy without sending a key."""
        async with self._mutex:
            await self._authorize(user_id)
            if transport is Transport.OTHER_HTTP:
                raise VaultError("secure_transport", 400)
            if self.owner is None:
                raise VaultError("not_initialized", 409)
            if enabled != self._local_http_enabled():
                self._store_transport(enabled)
                await self._close()
            return self._status()

    async def async_status(self, user_id: str) -> VaultStatus:
        """Read status without extending the idle deadline."""
        async with self._mutex:
            await self._authorize(user_id)
            return self._status()

    async def async_initialize(
        self, user_id: str, passphrase: str, transport: Transport, *, local_http: bool
    ) -> VaultStatus:
        """Bind a new vault to the explicitly consenting user."""
        async with self._mutex:
            await self._authorize(user_id)
            if self.owner is not None:
                raise VaultError("already_initialized", 409)
            if local_http and transport is not Transport.LOCAL_HTTP:
                raise VaultError("invalid_request", 400)
            self._require_transport(transport, setup_opt_in=local_http)
            try:
                await self.hass.async_add_executor_job(
                    create_vault, self.directory, user_id, passphrase
                )
            except STORAGE_ERRORS:
                # Publishing may have succeeded before an I/O failure. Re-read
                # on reload and never retry creation automatically in this run.
                self.available = False
                raise VaultError("vault_unavailable", 503) from None
            self.owner = user_id
            await self._authorize(user_id)
            if local_http:
                self._store_transport(True)
            return self._status()

    async def async_unlock(
        self, user_id: str, passphrase: str, transport: Transport
    ) -> VaultStatus:
        """Open an existing vault after authenticating its stored owner."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self.owner is None:
                raise VaultError("not_initialized", 409)
            if self._database is not None:
                return self._status()
            clock = asyncio.get_running_loop()
            if clock.time() < self._retry_after:
                raise VaultError("try_later", 429)
            try:
                self._database = await self.hass.async_add_executor_job(
                    partial(
                        open_compatible_vault,
                        self.directory,
                        self.owner,
                        passphrase,
                        enabled=self._recovery_enabled,
                    )
                )
            except STORAGE_ERRORS:
                self._retry_after = clock.time() + RETRY_SECONDS
                raise VaultError("unlock_failed", 403) from None
            try:
                await self._authorize(user_id)
            except VaultError:
                await self._close()
                raise
            self._retry_after = 0
            self._schedule_idle()
            return self._status()

    async def async_lock(self, user_id: str, transport: Transport) -> VaultStatus:
        """Lock this vault for all sessions."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            await self._close()
            return self._status()

    def _clear_pending_recovery(self) -> None:
        self._pending_recovery = None
        if self._pending_recovery_timeout is not None:
            self._pending_recovery_timeout.cancel()
            self._pending_recovery_timeout = None

    async def async_start_recovery_setup(
        self, user_id: str, transport: Transport
    ) -> dict[str, str]:
        """Show a short-lived recovery key before any vault is changed."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None or self.owner is None:
                raise VaultError("vault_locked", 409)
            if self._recovery_enabled:
                raise VaultError("recovery_already_configured", 409)
            self._clear_pending_recovery()
            identifier, key = secrets.token_hex(16), secrets.token_hex(32)
            self._pending_recovery = (identifier, key)
            self._pending_recovery_timeout = asyncio.get_running_loop().call_later(
                300, self._clear_pending_recovery
            )
            self._schedule_idle()
            return {"id": identifier, "recovery_key": key}

    async def async_cancel_recovery_setup(
        self, user_id: str, transport: Transport, identifier: str
    ) -> None:
        """Discard the matching pending recovery key without changing the vault."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._pending_recovery and self._pending_recovery[0] == identifier:
                self._clear_pending_recovery()

    async def async_finish_recovery_setup(
        self, user_id: str, transport: Transport, identifier: str, passphrase: str
    ) -> VaultStatus:
        """Publish a verified candidate only after the owner saved the key."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None or self.owner is None:
                raise VaultError("vault_locked", 409)
            if self._recovery_enabled:
                raise VaultError("recovery_already_configured", 409)
            if (
                self._pending_recovery is None
                or self._pending_recovery[0] != identifier
            ):
                raise VaultError("recovery_setup_expired", 409)
            clock = asyncio.get_running_loop()
            if clock.time() < self._retry_after:
                raise VaultError("try_later", 429)
            key = self._pending_recovery[1]
            try:
                preparation = asyncio.ensure_future(
                    self.hass.async_add_executor_job(
                        prepare_recovery_vault,
                        self._database,
                        self.directory,
                        self.owner,
                        passphrase,
                        key,
                    )
                )
                try:
                    prepared = await asyncio.shield(preparation)
                except asyncio.CancelledError:
                    prepared = await asyncio.shield(preparation)
                    await self.hass.async_add_executor_job(prepared.temporary.cleanup)
                    raise
            except RESTORE_INPUT_ERRORS:
                self._retry_after = clock.time() + RETRY_SECONDS
                raise VaultError("unlock_failed", 403) from None
            except OSError:
                raise VaultError("restore_failed", 503) from None
            try:
                await self._authorize(user_id)
                await self._close()
                publication = asyncio.ensure_future(
                    self.hass.async_add_executor_job(
                        partial(
                            publish_restore_candidate,
                            Path(prepared.temporary.name),
                            self.directory,
                            user_id,
                            replace=True,
                        )
                    )
                )
                try:
                    await asyncio.shield(publication)
                except asyncio.CancelledError:
                    try:
                        await asyncio.shield(publication)
                    finally:
                        self.available = False
                    raise
                except STORAGE_ERRORS:
                    self.available = False
                    raise VaultError("restore_uncertain", 503) from None
                self._recovery_enabled = True
                self._retry_after = 0
                try:
                    await self._authorize(user_id)
                except VaultError:
                    self.available = False
                    raise VaultError("restore_uncertain", 503) from None
                return self._status()
            finally:
                try:
                    await self.hass.async_add_executor_job(prepared.temporary.cleanup)
                except OSError:
                    self.available = False
                    raise VaultError("restore_uncertain", 503) from None

    async def async_reset_passphrase(
        self, user_id: str, transport: Transport, recovery_key: str, new: str
    ) -> VaultStatus:
        """Replace a passphrase slot after authenticating the recovery key."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self.owner is None or not self._recovery_enabled:
                raise VaultError("recovery_unavailable", 409)
            clock = asyncio.get_running_loop()
            if clock.time() < self._retry_after:
                raise VaultError("try_later", 429)
            try:
                verification = asyncio.ensure_future(
                    self.hass.async_add_executor_job(
                        verify_recovery_key, self.directory, self.owner, recovery_key
                    )
                )
                try:
                    await asyncio.shield(verification)
                except asyncio.CancelledError:
                    await asyncio.shield(verification)
                    raise
            except STORAGE_ERRORS:
                self._retry_after = clock.time() + RETRY_SECONDS
                raise VaultError("unlock_failed", 403) from None
            await self._authorize(user_id)
            operation = asyncio.ensure_future(
                self.hass.async_add_executor_job(
                    partial(
                        replace_passphrase_slot,
                        self.directory,
                        self.owner,
                        recovery_key,
                        new,
                        recovery=True,
                    )
                )
            )
            try:
                await asyncio.shield(operation)
            except asyncio.CancelledError:
                try:
                    await asyncio.shield(operation)
                finally:
                    await self._close()
                raise
            except STORAGE_ERRORS:
                await self._close()
                raise VaultError("passphrase_change_uncertain", 503) from None
            await self._close()
            await self._authorize(user_id)
            self._retry_after = 0
            return self._status()

    async def async_abandon(self, user_id: str, transport: Transport) -> VaultStatus:
        """Archive the authenticated owner's locked vault for an explicit restart."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self.owner is None:
                raise VaultError("not_initialized", 409)
            if self._database is not None:
                raise VaultError("vault_not_locked", 409)
            await self._close()
            options = self._options()
            for name in ("allow_osm", "use_road_matches", "allow_local_http"):
                options.pop(name, None)
            self._store_options(options)
            alternate = (
                Path(self.hass.config.path(".storage", "trackatlas_vaults", user_id))
                if self.user_id is None
                else None
            )
            publication = asyncio.ensure_future(
                self.hass.async_add_executor_job(
                    partial(archive_vault, self.directory, user_id, alternate=alternate)
                )
            )
            try:
                await asyncio.shield(publication)
            except asyncio.CancelledError:
                try:
                    await asyncio.shield(publication)
                finally:
                    self.available = False
                raise
            except STORAGE_ERRORS:
                self.available = False
                raise VaultError("abandon_uncertain", 503) from None
            self.owner = None
            self._recovery_enabled = False
            self._retry_after = 0
            try:
                await self._authorize(user_id)
            except VaultError:
                self.available = False
                raise VaultError("abandon_uncertain", 503) from None
            return self._status()

    def _archive_transport(self, transport: Transport, local_http: bool) -> None:
        if local_http and (
            self.owner is not None or transport is not Transport.LOCAL_HTTP
        ):
            raise VaultError("invalid_request", 400)
        self._require_transport(transport, setup_opt_in=local_http)

    async def async_list_archives(
        self, user_id: str, transport: Transport, *, local_http: bool
    ) -> list[VaultArchive]:
        """List only this owner's recovery archives."""
        async with self._mutex:
            await self._authorize(user_id)
            self._archive_transport(transport, local_http)
            try:
                return await self.hass.async_add_executor_job(
                    list_vault_archives,
                    Path(self.hass.config.path(".storage")),
                    user_id,
                )
            except STORAGE_ERRORS:
                raise VaultError("archive_failed", 503) from None

    async def async_delete_archive(
        self, user_id: str, transport: Transport, archive_id: str
    ) -> None:
        """Delete a selected archive only for its unlocked owner."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None or self.owner is None:
                raise VaultError("vault_locked", 409)
            operation = asyncio.ensure_future(
                self.hass.async_add_executor_job(
                    delete_vault_archive,
                    Path(self.hass.config.path(".storage")),
                    user_id,
                    archive_id,
                )
            )
            try:
                await asyncio.shield(operation)
            except asyncio.CancelledError:
                await asyncio.shield(operation)
                raise
            except STORAGE_ERRORS:
                raise VaultError("archive_delete_uncertain", 503) from None
            await self._authorize(user_id)
            self._schedule_idle()

    async def async_restore_archive(
        self,
        user_id: str,
        passphrase: str,
        transport: Transport,
        archive_id: str,
        *,
        replace: bool,
        local_http: bool,
    ) -> VaultStatus:
        """Authenticate an archived vault copy before replacing the active vault."""
        async with self._mutex:
            await self._authorize(user_id)
            self._archive_transport(transport, local_http)
            if self.owner is not None and not replace:
                raise VaultError("already_initialized", 409)
            clock = asyncio.get_running_loop()
            if clock.time() < self._retry_after:
                raise VaultError("try_later", 429)
            try:
                await self.hass.async_add_executor_job(
                    partial(self.directory.parent.mkdir, parents=True, exist_ok=True)
                )
                preparation = asyncio.ensure_future(
                    self.hass.async_add_executor_job(
                        prepare_archived_vault,
                        Path(self.hass.config.path(".storage")),
                        self.directory,
                        user_id,
                        archive_id,
                        passphrase,
                    )
                )
                try:
                    temporary = await asyncio.shield(preparation)
                except asyncio.CancelledError:
                    temporary = await asyncio.shield(preparation)
                    await self.hass.async_add_executor_job(temporary.cleanup)
                    raise
            except RESTORE_INPUT_ERRORS:
                self._retry_after = clock.time() + RETRY_SECONDS
                raise VaultError("restore_invalid", 400) from None
            except OSError:
                raise VaultError("restore_failed", 503) from None
            except BackupBackendUnavailable:
                raise VaultError("restore_unavailable", 503) from None
            try:
                archive_recovery = await self.hass.async_add_executor_job(
                    recovery_enabled, Path(temporary.name)
                )
                await self._authorize(user_id)
                await self._close()
                options = self._options()
                options.pop("allow_osm", None)
                options.pop("use_road_matches", None)
                self._store_options(options)
                publication = asyncio.ensure_future(
                    self.hass.async_add_executor_job(
                        partial(
                            publish_restore_candidate,
                            Path(temporary.name),
                            self.directory,
                            user_id,
                            replace=replace,
                        )
                    )
                )
                try:
                    await asyncio.shield(publication)
                except asyncio.CancelledError:
                    try:
                        await asyncio.shield(publication)
                    finally:
                        self.available = False
                    raise
                except STORAGE_ERRORS:
                    self.available = False
                    raise VaultError("restore_uncertain", 503) from None
                self.owner = user_id
                self._recovery_enabled = archive_recovery
                if local_http:
                    self._store_transport(True)
                self._retry_after = 0
                try:
                    await self._authorize(user_id)
                except VaultError:
                    self.available = False
                    raise VaultError("restore_uncertain", 503) from None
                return self._status()
            finally:
                await self.hass.async_add_executor_job(temporary.cleanup)

    async def async_change_passphrase(
        self, user_id: str, current: str, new: str, transport: Transport
    ) -> VaultStatus:
        """Verify the current passphrase and re-encrypt the owner's open vault."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None or self.owner is None:
                raise VaultError("vault_locked", 409)
            clock = asyncio.get_running_loop()
            if clock.time() < self._retry_after:
                raise VaultError("try_later", 429)
            try:
                await self.hass.async_add_executor_job(
                    partial(
                        verify_compatible_passphrase,
                        self.directory,
                        self.owner,
                        current,
                        enabled=self._recovery_enabled,
                    )
                )
            except STORAGE_ERRORS:
                self._retry_after = clock.time() + RETRY_SECONDS
                raise VaultError("unlock_failed", 403) from None
            await self._authorize(user_id)
            change = (
                partial(
                    replace_passphrase_slot,
                    self.directory,
                    self.owner,
                    current,
                    new,
                    recovery=False,
                )
                if self._recovery_enabled
                else partial(
                    change_vault_passphrase,
                    self._database,
                    self.directory,
                    self.owner,
                    new,
                )
            )
            operation = asyncio.ensure_future(self.hass.async_add_executor_job(change))
            try:
                await asyncio.shield(operation)
            except asyncio.CancelledError:
                try:
                    await asyncio.shield(operation)
                finally:
                    await self._close()
                raise
            except STORAGE_ERRORS:
                await self._close()
                raise VaultError("passphrase_change_uncertain", 503) from None
            await self._authorize(user_id)
            self._retry_after = 0
            self._schedule_idle()
            return self._status()

    async def async_export_backup(
        self,
        user_id: str,
        passphrase: str,
        transport: Transport,
        send: Callable[[Path, Callable[[], Awaitable[None]]], Awaitable[None]],
        progress: Callable[[str, int, int], None] | None = None,
    ) -> None:
        """Create and transfer an encrypted snapshot while the vault is serialized."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None or self.owner is None:
                raise VaultError("vault_locked", 409)
            clock = asyncio.get_running_loop()
            if clock.time() < self._retry_after:
                raise VaultError("try_later", 429)
            verification = asyncio.ensure_future(
                self.hass.async_add_executor_job(
                    partial(
                        verify_compatible_passphrase,
                        self.directory,
                        self.owner,
                        passphrase,
                        enabled=self._recovery_enabled,
                    )
                )
            )
            try:
                await asyncio.shield(verification)
            except asyncio.CancelledError:
                try:
                    await asyncio.shield(verification)
                finally:
                    await self._close()
                raise
            except STORAGE_ERRORS:
                self._retry_after = clock.time() + RETRY_SECONDS
                raise VaultError("unlock_failed", 403) from None
            await self._authorize(user_id)
            backup = (
                create_recovery_backup
                if self._recovery_enabled
                else create_temporary_encrypted_backup
            )
            operation = asyncio.ensure_future(
                self.hass.async_add_executor_job(
                    backup,
                    self._database,
                    self.directory,
                    self.owner,
                    passphrase,
                    progress,
                )
            )
            try:
                temporary = await asyncio.shield(operation)
            except asyncio.CancelledError:
                try:
                    temporary = await asyncio.shield(operation)
                    await self.hass.async_add_executor_job(temporary.cleanup)
                finally:
                    await self._close()
                raise
            except STORAGE_ERRORS:
                raise VaultError("export_failed", 503) from None
            try:
                await self._authorize(user_id)
                await send(
                    Path(temporary.name)
                    / ("backup" if self._recovery_enabled else DATABASE),
                    lambda: self._authorize(user_id),
                )
                self._retry_after = 0
                self._schedule_idle()
            except asyncio.CancelledError:
                await self._close()
                raise
            finally:
                await self.hass.async_add_executor_job(temporary.cleanup)

    async def async_restore_backup(
        self,
        user_id: str,
        passphrase: str,
        transport: Transport,
        read: Callable[[EncryptedBackupStage], Awaitable[None]],
        *,
        replace: bool,
        local_http: bool = False,
        progress: Callable[[str, int, int], None] | None = None,
        recovery: bool = False,
        new_passphrase: str | None = None,
    ) -> VaultStatus:
        """Validate an upload and publish its encrypted vault for this owner."""
        async with self._mutex:
            await self._authorize(user_id)
            if local_http and (
                self.owner is not None or transport is not Transport.LOCAL_HTTP
            ):
                raise VaultError("invalid_request", 400)
            self._require_transport(transport, setup_opt_in=local_http)
            if self.owner is not None and not replace:
                raise VaultError("already_initialized", 409)
            clock = asyncio.get_running_loop()
            if clock.time() < self._retry_after:
                raise VaultError("try_later", 429)
            try:
                await self.hass.async_add_executor_job(
                    partial(self.directory.parent.mkdir, parents=True, exist_ok=True)
                )
                creation = asyncio.ensure_future(
                    self.hass.async_add_executor_job(
                        EncryptedBackupStage, self.directory.parent
                    )
                )
                try:
                    stage = await asyncio.shield(creation)
                except asyncio.CancelledError:
                    stage = await asyncio.shield(creation)
                    await self.hass.async_add_executor_job(stage.close)
                    raise
                candidate = None
                try:
                    await read(stage)
                    await self._authorize(user_id)
                    if progress is not None:
                        progress("restore_staging", 0, 0)
                    finish = asyncio.ensure_future(
                        self.hass.async_add_executor_job(stage.finish)
                    )
                    try:
                        await asyncio.shield(finish)
                    except asyncio.CancelledError:
                        await asyncio.shield(finish)
                        raise
                    if progress is not None:
                        progress("restore_checking", 0, 2)
                    detection = asyncio.ensure_future(
                        self.hass.async_add_executor_job(is_recovery_backup, stage)
                    )
                    try:
                        recovery_format = await asyncio.shield(detection)
                    except asyncio.CancelledError:
                        await asyncio.shield(detection)
                        raise
                    if recovery and not recovery_format:
                        raise VaultError("restore_invalid", 400)
                    context = (
                        restore_recovery_backup(
                            stage,
                            self.directory.parent,
                            user_id,
                            passphrase,
                            recovery=recovery,
                            new_passphrase=new_passphrase,
                            progress=progress,
                        )
                        if recovery_format
                        else restore_candidate_from_stage(
                            stage, self.directory.parent, user_id, passphrase, progress
                        )
                    )
                    preparation = asyncio.ensure_future(
                        self.hass.async_add_executor_job(context.__enter__)
                    )
                    try:
                        candidate = await asyncio.shield(preparation)
                    except asyncio.CancelledError:
                        try:
                            await asyncio.shield(preparation)
                            await self.hass.async_add_executor_job(
                                context.__exit__, None, None, None
                            )
                        finally:
                            await self._close()
                        raise
                finally:
                    try:
                        await self.hass.async_add_executor_job(stage.close)
                    except BaseException:
                        if candidate is not None:
                            await self.hass.async_add_executor_job(
                                context.__exit__, None, None, None
                            )
                        raise
            except sqlcipher.DatabaseError as error:
                code = getattr(error, "sqlite_errorcode", None)
                if isinstance(code, int) and code & 0xFF in (
                    SQLITE_CANTOPEN,
                    SQLITE_FULL,
                    SQLITE_IOERR,
                    SQLITE_NOMEM,
                    SQLITE_PERM,
                    SQLITE_READONLY,
                ):
                    raise VaultError("restore_failed", 503) from None
                self._retry_after = clock.time() + RETRY_SECONDS
                raise VaultError("restore_invalid", 400) from None
            except RESTORE_INPUT_ERRORS:
                self._retry_after = clock.time() + RETRY_SECONDS
                raise VaultError("restore_invalid", 400) from None
            except TimeoutError:
                raise
            except OSError:
                raise VaultError("restore_failed", 503) from None
            except BackupBackendUnavailable:
                raise VaultError("restore_unavailable", 503) from None
            try:
                if progress is not None:
                    progress("restore_publishing", 0, 0)
                await self._authorize(user_id)
                await self._close()
                options = self._options()
                options.pop("allow_osm", None)
                options.pop("use_road_matches", None)
                self._store_options(options)
                publication = asyncio.ensure_future(
                    self.hass.async_add_executor_job(
                        partial(
                            publish_restore_candidate,
                            candidate,
                            self.directory,
                            user_id,
                            replace=replace,
                        )
                    )
                )
                try:
                    await asyncio.shield(publication)
                except asyncio.CancelledError:
                    try:
                        await asyncio.shield(publication)
                    finally:
                        self.available = False
                    raise
                except STORAGE_ERRORS:
                    self.available = False
                    raise VaultError("restore_uncertain", 503) from None
                try:
                    self.owner = user_id
                    self._recovery_enabled = recovery_format
                    if local_http:
                        self._store_transport(True)
                    self._retry_after = 0
                    await self._authorize(user_id)
                    return self._status()
                except (VaultError, *STORAGE_ERRORS):
                    self.available = False
                    raise VaultError("restore_uncertain", 503) from None
            finally:
                try:
                    await self.hass.async_add_executor_job(
                        context.__exit__, None, None, None
                    )
                except OSError:
                    self.available = False
                    raise VaultError("restore_uncertain", 503) from None

    async def async_set_idle(
        self, user_id: str, minutes: int, transport: Transport
    ) -> VaultStatus:
        """Change the idle policy through the owner UI."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            self._store_options({**self._options(), "idle_minutes": minutes})
            self._schedule_idle()
            return self._status()

    async def async_set_osm_consent(
        self, user_id: str, transport: Transport, allowed: bool
    ) -> VaultStatus:
        """Remember the unlocked owner's OpenStreetMap preference."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            options = self._options()
            if allowed:
                options["allow_osm"] = True
            else:
                options.pop("allow_osm", None)
            self._store_options(options)
            return self._status()

    async def async_set_language(
        self, user_id: str, transport: Transport, language: str
    ) -> VaultStatus:
        """Save the owner's panel language preference."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            options = self._options()
            if language == "auto":
                options.pop("language", None)
            else:
                options["language"] = language
            self._store_options(options)
            return self._status()

    async def async_set_map_framing(
        self, user_id: str, transport: Transport, radius: int, fit: bool
    ) -> VaultStatus:
        """Save the owner's starting camera preference."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            options = self._options()
            options["map_radius_km"] = radius
            options["map_fit"] = fit
            self._store_options(options)
            return self._status()

    async def async_set_map_quality(
        self, user_id: str, transport: Transport, quality: str
    ) -> VaultStatus:
        """Save the owner's display detail preference."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            options = self._options()
            options["map_quality"] = quality
            self._store_options(options)
            return self._status()

    async def async_set_heatmap_style(
        self, user_id: str, transport: Transport, style: HeatmapStyle
    ) -> VaultStatus:
        """Save the owner's heatmap display preference."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            self._store_options({**self._options(), "heatmap_style": style})
            return self._status()

    async def async_set_planner_layers(
        self, user_id: str, transport: Transport, layers: PlannerLayers
    ) -> VaultStatus:
        """Save the owner's route planner display preferences."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            options = self._options()
            previous = parse_planner_layers(options.get("planner_layers"))
            self._store_options(
                {**options, "planner_layers": {**(previous or {}), **layers}}
            )
            return self._status()

    async def async_set_planner_active(
        self, user_id: str, transport: Transport, active: bool
    ) -> VaultStatus:
        """Remember whether the owner last selected the route planner."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            self._store_options({**self._options(), "planner_active": active})
            return self._status()

    async def async_set_top_speed_limit(
        self, user_id: str, transport: Transport, limit: int, enabled: bool
    ) -> VaultStatus:
        """Save the owner's detail-card display limit."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            self._store_options(
                {
                    **self._options(),
                    "top_speed_display_limit_kmh": limit,
                    "top_speed_display_limit_enabled": enabled,
                }
            )
            return self._status()

    async def async_set_road_matching(
        self,
        user_id: str,
        transport: Transport,
        enabled: bool | None = None,
        *,
        profile: str | None = None,
    ) -> VaultStatus:
        """Save preferences for the explicitly configured local matcher."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            if ROAD_MATCH_PORT not in self.hass.data:
                raise VaultError("roadMatchUnavailable", 503)
            options = self._options()
            if profile is not None:
                options["road_matching_profile"] = profile
            if enabled:
                options["use_road_matches"] = True
            elif enabled is False:
                options.pop("use_road_matches", None)
            self._store_options(options)
            return self._status()

    async def async_road_queue(
        self, user_id: str, transport: Transport, after: str
    ) -> dict[str, object]:
        """Read the global matching queue, independent of the current map."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            if ROAD_MATCH_PORT not in self.hass.data:
                raise VaultError("roadMatchUnavailable", 503)
            result = await self.hass.async_add_executor_job(
                road_candidates, self._database, after, 500
            )
            self._schedule_idle()
            return result

    async def async_road_preference(
        self, user_id: str, transport: Transport, activity_id: str
    ) -> str:
        """Read the matching choice, including exclusions hidden from the queue."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            profile, _ = await self.hass.async_add_executor_job(
                road_preference, self._database, activity_id
            )
            return profile

    async def async_set_road_preferences(
        self, user_id: str, transport: Transport, activity_ids: list[str], profile: str
    ) -> None:
        """Apply an explicit matching choice to the selected activities."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            if ROAD_MATCH_PORT not in self.hass.data:
                raise VaultError("roadMatchUnavailable", 503)
            if not await self.hass.async_add_executor_job(
                set_road_preferences, self._database, activity_ids, profile
            ):
                raise VaultError("file_not_found", 404)
            self._schedule_idle()

    async def async_match_activity(
        self, user_id: str, transport: Transport, activity_id: str, profile: str
    ) -> str:
        """Match one activity without holding the vault lock during network I/O."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            database = self._database
            if database is None:
                raise VaultError("vault_locked", 409)
            port = self.hass.data.get(ROAD_MATCH_PORT)
            if port is None:
                raise VaultError("roadMatchUnavailable", 503)
            if self._road_task is not None:
                raise VaultError("roadMatchBusy", 409)
            try:
                preference = await self.hass.async_add_executor_job(
                    road_preference, database, activity_id
                )
                if preference[0] != profile:
                    raise VaultError("roadMatchProfileChanged", 409)
                if await self.hass.async_add_executor_job(
                    has_road_match, database, activity_id, profile
                ):
                    return "cached"
                routes = await self.hass.async_add_executor_job(
                    road_source, database, activity_id
                )
            except STORAGE_ERRORS:
                raise VaultError("roadMatchFailed", 503) from None
            if not any(len(segment) > 1 for segment in routes.values()):
                raise VaultError("file_not_found", 404)
            task = asyncio.current_task()
            self._road_task = task
        try:
            matches = await async_match_roads(port, routes, profile)
            async with self._mutex:
                await self._authorize(user_id)
                self._require_transport(transport)
                if self._database is not database:
                    raise VaultError("vault_locked", 409)
                if preference != await self.hass.async_add_executor_job(
                    road_preference, database, activity_id
                ):
                    raise VaultError("roadMatchProfileChanged", 409)
                if not await self.hass.async_add_executor_job(
                    save_road_matches, database, activity_id, profile, matches
                ):
                    raise VaultError("file_not_found", 404)
                self._schedule_idle()
                self._map_cache.clear()
                return "matched" if matches else "unmatched"
        except RoadMatcherUnavailable:
            raise VaultError("roadMatchUnavailable", 503) from None
        except STORAGE_ERRORS:
            raise VaultError("roadMatchFailed", 503) from None
        finally:
            if self._road_task is task:
                self._road_task = None

    async def async_upload_gpx(
        self,
        user_id: str,
        transport: Transport,
        filename: str,
        read_body: Callable[[], Awaitable[bytes]],
        *,
        preview: bool,
        tag_by_year: bool = False,
        display_name: str | None = None,
        choices: ImportChoices | None = None,
        imported: list[str] | None = None,
    ) -> ImportResult | GPXPreview | TCXPreview | ArchivePreview:
        """Authorize before buffering and again before processing the upload."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            if self._upload_pending:
                raise VaultError("import_busy", 429)
            self._upload_pending = True
            generation = self._generation
        try:
            content = await read_body()
            async with self._mutex:
                await self._authorize(user_id)
                self._require_transport(transport)
                if self._database is None or generation != self._generation:
                    raise VaultError("import_interrupted", 409)
                suffix = filename.casefold().rsplit(".", 1)[-1]
                recording_format: Literal["fit", "tcx"] = (
                    "fit" if suffix == "fit" else "tcx"
                )
                try:
                    zone: tzinfo = UTC
                    if preview or tag_by_year:
                        zone = (
                            await dt_util.async_get_time_zone(
                                self.hass.config.time_zone
                            )
                            or UTC
                        )
                    if suffix not in {"gpx", "tcx", "fit"} and not (
                        preview and suffix == "zip"
                    ):
                        raise GPXError
                    if preview:
                        result: ImportResult | GPXPreview | TCXPreview | ArchivePreview
                        if suffix == "zip":
                            result = await self.hass.async_add_executor_job(
                                preview_archive, content
                            )
                        elif suffix in ("tcx", "fit"):
                            result = await self.hass.async_add_executor_job(
                                preview_recording,
                                self._database,
                                content,
                                zone,
                                recording_format,
                            )
                        else:
                            result = await self.hass.async_add_executor_job(
                                preview_gpx, self._database, content, zone
                            )
                    elif choices is not None and choices.attach_to:
                        result = await self.hass.async_add_executor_job(
                            attach_activity_source,
                            self._database,
                            filename,
                            content,
                            "gpx" if suffix == "gpx" else recording_format,
                            choices.attach_to,
                        )
                    elif suffix in ("tcx", "fit"):
                        result = await self.hass.async_add_executor_job(
                            import_recording,
                            self._database,
                            filename,
                            content,
                            zone if tag_by_year else None,
                            display_name,
                            choices,
                            imported if imported is not None else [],
                            recording_format,
                        )
                    elif tag_by_year or display_name is not None or choices is not None:
                        if choices is not None and choices.overrides.keys() - {0}:
                            raise VaultError("invalid_request", 400)
                        result = await self.hass.async_add_executor_job(
                            import_gpx,
                            self._database,
                            filename,
                            content,
                            zone if tag_by_year else None,
                            display_name,
                            choices,
                            imported,
                        )
                    elif imported is not None:
                        result = await self.hass.async_add_executor_job(
                            import_gpx,
                            self._database,
                            filename,
                            content,
                            None,
                            None,
                            None,
                            imported,
                        )
                    else:
                        result = await self.hass.async_add_executor_job(
                            import_gpx, self._database, filename, content
                        )
                except InvalidArchive:
                    raise VaultError("invalidArchive", 400) from None
                except TCXUnsupported:
                    raise VaultError("tcxUnsupported", 400) from None
                except GPXLimitError:
                    code = "archiveTooLarge" if suffix == "zip" else "gpx_limits"
                    raise VaultError(code, 413) from None
                except GPXError:
                    raise VaultError("invalid_gpx", 400) from None
                except ClassificationError as error:
                    raise VaultError(str(error), 422) from None
                except STORAGE_ERRORS:
                    raise VaultError("import_failed", 503) from None
                await self._authorize(user_id)
                self._schedule_idle()
                return result
        finally:
            self._upload_pending = False

    async def async_list_gpx_files(
        self, user_id: str, transport: Transport, before: int | None
    ) -> GPXFilePage:
        """Read only the caller's filenames while their vault is unlocked."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            try:
                page = await self.hass.async_add_executor_job(
                    list_gpx_files, self._database, before
                )
            except STORAGE_ERRORS:
                raise VaultError("list_failed", 503) from None
            await self._authorize(user_id)
            return page

    async def async_filter_activities(
        self,
        user_id: str,
        transport: Transport,
        filters: ActivityFilters,
        cursor: tuple[int, int, int] | None,
        include_map: bool = False,
        recorded_calendar: bool = False,
    ) -> dict[str, object]:
        """Run the calendar and classification query inside the unlocked vault."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            zone = await dt_util.async_get_time_zone(self.hass.config.time_zone) or UTC
            try:
                page = await self.hass.async_add_executor_job(
                    list_activities,
                    self._database,
                    filters,
                    cursor,
                    zone,
                    dt_util.now(zone).date(),
                    include_map,
                    recorded_calendar,
                )
            except STORAGE_ERRORS:
                raise VaultError("list_failed", 503) from None
            await self._authorize(user_id)
            return page

    async def async_library_map(
        self,
        user_id: str,
        transport: Transport,
        filters: ActivityFilters,
        heatmap: bool,
        *,
        restore: bool = False,
        remember: bool = False,
        detail: MapDetail | None = None,
        speed_bounds: bool = False,
        date_months: bool = False,
        focus_activity_id: str | None = None,
    ) -> dict[str, object]:
        """Read bounded library geometry under the same authorization as the list."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            if restore and self._map_view is not None:
                filters, heatmap = self._map_view
            zone = await dt_util.async_get_time_zone(self.hass.config.time_zone) or UTC
            try:
                options = self._options()
                quality = options.get("map_quality")
                if not isinstance(quality, str) or quality not in MAP_QUALITY_LEVELS:
                    quality = "balanced"
                operation = asyncio.ensure_future(
                    self.hass.async_add_executor_job(
                        library_map,
                        self._database,
                        filters,
                        zone,
                        dt_util.now(zone).date(),
                        heatmap,
                        detail,
                        ROAD_MATCH_PORT in self.hass.data
                        and options.get("use_road_matches") is True,
                        quality,
                        speed_bounds,
                        date_months,
                        focus_activity_id,
                        self._map_cache,
                    )
                )
                try:
                    result = await asyncio.shield(operation)
                except asyncio.CancelledError:
                    try:
                        await asyncio.shield(operation)
                    finally:
                        await self._close()
                    raise
            except STORAGE_ERRORS:
                raise VaultError("list_failed", 503) from None
            await self._authorize(user_id)
            if remember:
                self._map_view = filters, heatmap
            if restore:
                result["view"] = {
                    "mode": "heatmap" if heatmap else "routes",
                    "filters": {
                        **filters,
                        "missing": sorted(filters["missing"]),
                        "anchor": filters["anchor"].isoformat()
                        if filters["anchor"]
                        else None,
                        "start": filters["start"].isoformat()
                        if filters["start"]
                        else None,
                        "end": filters["end"].isoformat() if filters["end"] else None,
                    },
                }
            return result

    async def async_calculate_activity_metrics(
        self, user_id: str, transport: Transport, activity_id: str
    ) -> None:
        """Fill in missing derived values while the owner's vault is unlocked."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            try:
                found = await self.hass.async_add_executor_job(
                    ensure_activity_metrics, self._database, activity_id
                )
            except STORAGE_ERRORS:
                raise VaultError("metrics_failed", 503) from None
            await self._authorize(user_id)
            if not found:
                raise VaultError("file_not_found", 404)
            self._schedule_idle()

    async def async_activity_detail(
        self, user_id: str, transport: Transport, activity_id: str
    ) -> GPXFile:
        """Read a single activity while the owner's vault remains unlocked."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            zone = await dt_util.async_get_time_zone(self.hass.config.time_zone) or UTC
            try:
                result = await self.hass.async_add_executor_job(
                    activity_detail,
                    self._database,
                    activity_id,
                    zone,
                    dt_util.now(zone).date(),
                )
            except (*STORAGE_ERRORS, GPXError):
                raise VaultError("metrics_failed", 503) from None
            await self._authorize(user_id)
            if result is None:
                raise VaultError("file_not_found", 404)
            self._schedule_idle()
            return result

    async def async_activity_speeds(
        self,
        user_id: str,
        transport: Transport,
        activity_id: str,
        *,
        include_gradient: bool = False,
    ) -> ActivitySpeeds:
        """Read detail metrics for one saved activity."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            try:
                speeds = await self.hass.async_add_executor_job(
                    partial(
                        activity_detail_metrics,
                        self._database,
                        activity_id,
                        include_gradient=include_gradient,
                    )
                )
            except (*STORAGE_ERRORS, GPXError):
                raise VaultError("metrics_failed", 503) from None
            await self._authorize(user_id)
            if speeds is None:
                raise VaultError("file_not_found", 404)
            self._schedule_idle()
            return speeds

    async def async_usage_report(
        self,
        user_id: str,
        transport: Transport,
        mode: ReportMode,
        kind: ReportKind,
        category: str | None,
        tag: str | None,
        period: str | None,
        equipment: str | None = None,
        metric: HighlightMetric | None = None,
    ) -> UsageReport:
        """Calculate a report only while the authorized owner's vault is unlocked."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            zone = await dt_util.async_get_time_zone(self.hass.config.time_zone) or UTC
            try:
                result = await self.hass.async_add_executor_job(
                    usage_report,
                    self._database,
                    zone,
                    dt_util.now(zone).date(),
                    mode,
                    kind,
                    category,
                    tag,
                    period,
                    equipment,
                    metric,
                )
            except (*STORAGE_ERRORS, GPXError, ValueError):
                raise VaultError("metrics_failed", 503) from None
            await self._authorize(user_id)
            self._schedule_idle()
            return result

    async def async_poster_activity(
        self, user_id: str, transport: Transport, activity_id: str
    ) -> PosterActivity:
        """Read source-derived poster data while the owner's vault is unlocked."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            zone = await dt_util.async_get_time_zone(self.hass.config.time_zone) or UTC
            try:
                result = await self.hass.async_add_executor_job(
                    poster_activity, self._database, activity_id, zone
                )
            except (*STORAGE_ERRORS, GPXError):
                raise VaultError("metrics_failed", 503) from None
            await self._authorize(user_id)
            if result is None:
                raise VaultError("file_not_found", 404)
            self._schedule_idle()
            return result

    async def async_poster_styles(
        self,
        user_id: str,
        transport: Transport,
        action: str,
        name: str = "",
        settings: dict[str, object] | None = None,
        overwrite: bool = False,
    ) -> object:
        """Read or update named styles under the owner's vault lock."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            try:
                result: object
                if action == "list":
                    result = await self.hass.async_add_executor_job(
                        list_styles, self._database
                    )
                elif action == "save" and settings is not None:
                    result = await self.hass.async_add_executor_job(
                        save_style, self._database, name, settings, overwrite
                    )
                    if result == "exists":
                        raise VaultError("style_exists", 409)
                    if result == "limit":
                        raise VaultError("style_limit", 409)
                elif action == "delete":
                    result = await self.hass.async_add_executor_job(
                        delete_style, self._database, name
                    )
                    if not result:
                        raise VaultError("style_not_found", 404)
                else:
                    raise VaultError("invalid_request", 400)
            except STORAGE_ERRORS:
                raise VaultError("style_failed", 503) from None
            await self._authorize(user_id)
            self._schedule_idle()
            return result

    async def async_activity_metadata(
        self,
        user_id: str,
        transport: Transport,
        activity_id: str,
        update: ActivityMetadata | None,
    ) -> ActivityMetadata | None:
        """Read or edit metadata while holding the owner's unlocked vault."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            result = None
            try:
                if update is None:
                    result = await self.hass.async_add_executor_job(
                        read_activity_metadata, self._database, activity_id
                    )
                    outcome = "read" if result is not None else "missing"
                else:
                    outcome = await self.hass.async_add_executor_job(
                        save_activity_metadata, self._database, activity_id, update
                    )
            except ClassificationError as error:
                raise VaultError(str(error), 409) from None
            except STORAGE_ERRORS:
                raise VaultError("metadata_failed", 503) from None
            await self._authorize(user_id)
            if outcome == "missing":
                raise VaultError("file_not_found", 404)
            if outcome == "stale":
                raise VaultError("metadata_stale", 409)
            self._schedule_idle()
            return result

    async def async_classifications(
        self,
        user_id: str,
        transport: Transport,
        kind: ClassificationKind | None,
        item_id: str | None,
        name: str | None,
        confirmed_usage: int = 0,
        *,
        color: str | None = None,
        icon: str | None = None,
        include_last_used: bool = False,
    ) -> list[Classification] | str | None:
        """List or change labels only within the caller's unlocked vault."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            result: list[Classification] | str | None
            try:
                if kind is None:
                    zone = None
                    if include_last_used:
                        zone = (
                            await dt_util.async_get_time_zone(
                                self.hass.config.time_zone
                            )
                            or UTC
                        )
                    result = await self.hass.async_add_executor_job(
                        list_classifications, self._database, zone
                    )
                elif name is not None:
                    result = await self.hass.async_add_executor_job(
                        save_classification,
                        self._database,
                        kind,
                        item_id,
                        name,
                        color,
                        icon,
                    )
                else:
                    assert item_id is not None
                    await self.hass.async_add_executor_job(
                        delete_classification,
                        self._database,
                        kind,
                        item_id,
                        confirmed_usage,
                    )
                    if self._map_view is not None:
                        selected = self._map_view[0]["groups"][kind]
                        if item_id in selected:
                            selected.remove(item_id)
                    result = None
            except ClassificationError as error:
                code = str(error)
                raise VaultError(
                    code, 404 if code == "classification_missing" else 409
                ) from None
            except STORAGE_ERRORS:
                raise VaultError("classification_failed", 503) from None
            await self._authorize(user_id)
            self._schedule_idle()
            return result

    async def async_add_year_tags(self, user_id: str, transport: Transport) -> int:
        """Attach missing year labels in the owner's unlocked vault."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            zone = await dt_util.async_get_time_zone(self.hass.config.time_zone) or UTC
            try:
                changed = await self.hass.async_add_executor_job(
                    add_missing_year_tags, self._database, zone
                )
            except ClassificationError as error:
                raise VaultError(str(error), 422) from None
            except STORAGE_ERRORS:
                raise VaultError("classification_failed", 503) from None
            await self._authorize(user_id)
            self._schedule_idle()
            return changed

    async def async_bulk_activity_links(
        self, user_id: str, transport: Transport, edit: BulkClassificationEdit
    ) -> list[str]:
        """Keep the owner's selected activities serialized through a bulk save."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            try:
                changed = await self.hass.async_add_executor_job(
                    bulk_edit_activity_links,
                    self._database,
                    edit,
                )
            except ClassificationError as error:
                raise VaultError(str(error), 409) from None
            except STORAGE_ERRORS:
                raise VaultError("bulk_failed", 503) from None
            await self._authorize(user_id)
            self._schedule_idle()
            return changed

    async def async_delete_activity(
        self, user_id: str, transport: Transport, activity_id: str, revision: int
    ) -> None:
        """Serialize a confirmed deletion against import, export, and lock."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            self._map_cache.clear()
            try:
                outcome = await self.hass.async_add_executor_job(
                    delete_activity, self._database, activity_id, revision
                )
            except STORAGE_ERRORS:
                raise VaultError("delete_failed", 503) from None
            await self._authorize(user_id)
            if outcome == "missing":
                raise VaultError("file_not_found", 404)
            if outcome == "stale":
                raise VaultError("delete_stale", 409)
            self._schedule_idle()

    async def async_bulk_delete(
        self, user_id: str, transport: Transport, request: BulkDeleteRequest
    ) -> dict[str, int | str]:
        """Keep review and deletion scoped to the caller's unlocked vault."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            if request["activities"] is not None or request["token"] is not None:
                self._map_cache.clear()
            zone = await dt_util.async_get_time_zone(self.hass.config.time_zone) or UTC
            try:
                result = await self.hass.async_add_executor_job(
                    bulk_delete_activities,
                    self._database,
                    request,
                    zone,
                    dt_util.now(zone).date(),
                )
            except BulkDeleteError as error:
                raise VaultError(str(error), 409) from None
            except STORAGE_ERRORS:
                raise VaultError("delete_failed", 503) from None
            await self._authorize(user_id)
            self._schedule_idle()
            return result

    async def async_export_gpx(
        self,
        user_id: str,
        transport: Transport,
        activity_id: str,
        send: Callable[[bytes], Awaitable[None]],
        source_id: str | None = None,
    ) -> None:
        """Keep the vault serialized through the bounded original file transfer."""
        async with self._mutex:
            await self._authorize(user_id)
            self._require_transport(transport)
            if self._database is None:
                raise VaultError("vault_locked", 409)
            try:
                content = await self.hass.async_add_executor_job(
                    read_original_activity,
                    self._database,
                    activity_id,
                    source_id,
                )
            except STORAGE_ERRORS:
                raise VaultError("export_failed", 503) from None
            await self._authorize(user_id)
            if content is None:
                raise VaultError("file_not_found", 404)
            await send(content)
            self._schedule_idle()

    def _schedule_idle(self) -> None:
        if self._cancel_idle:
            self._cancel_idle()
            self._cancel_idle = None
        self._generation += 1
        generation = self._generation

        async def expire(_: object) -> None:
            async with self._mutex:
                if generation == self._generation:
                    await self._close()

        if minutes := self._idle_minutes():
            self._cancel_idle = async_call_later(self.hass, minutes * 60, expire)

    async def _close(self) -> None:
        self._clear_pending_recovery()
        self._map_view = None
        self._map_cache.clear()
        if self._road_task and self._road_task is not asyncio.current_task():
            self._road_task.cancel()
        self._generation += 1
        if self._cancel_idle:
            self._cancel_idle()
            self._cancel_idle = None
        if self._database is not None:
            database, self._database = self._database, None
            await self.hass.async_add_executor_job(database.close)

    async def async_owner_changed(self, event: Event[dict[str, str]]) -> None:
        """Lock when Home Assistant removes or revokes the active owner."""
        async with self._mutex:
            if (
                self.owner is not None
                and self.owner == event.data.get("user_id")
                and not await self._is_eligible_user(self.owner)
            ):
                await self._close()

    async def async_shutdown(self) -> None:
        """Reject new requests and close any open connection on unload or stop."""
        self._active = False
        async with self._mutex:
            await self._close()


class VaultRuntime:
    """Resolve vaults by authenticated HA user ID for one integration entry."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry[VaultRuntime]) -> None:
        self.hass = hass
        self.entry = entry
        self.directory = Path(hass.config.path(".storage", "trackatlas_vaults"))
        self.legacy = Vault(
            hass, entry, Path(hass.config.path(".storage", "trackatlas_vault"))
        )
        self._vaults: dict[str, Vault] = {}
        self._mutex = asyncio.Lock()
        self._active = True

    async def async_load(self) -> None:
        """Read the legacy binding so the upgrade can preserve the original vault."""

        def clean_options(options: dict[str, Any]) -> bool:
            changed = "track_highlight" in options
            options.pop("track_highlight", None)
            language = options.get("language")
            if isinstance(language, str) and language not in PANEL_LANGUAGES:
                options["language"] = "en"
                changed = True
            return changed

        options = dict(self.entry.options)
        changed = clean_options(options)
        user_options = options.get(USER_OPTIONS)
        if isinstance(user_options, dict):
            cleaned_users = dict(user_options)
            for user_id, value in user_options.items():
                if isinstance(value, dict):
                    cleaned = dict(value)
                    if clean_options(cleaned):
                        cleaned_users[user_id] = cleaned
                        changed = True
            if changed:
                options[USER_OPTIONS] = cleaned_users
        if changed:
            self.hass.config_entries.async_update_entry(self.entry, options=options)
        await self.legacy.async_load()
        if self.legacy.owner is not None:
            self._vaults[self.legacy.owner] = self.legacy

    async def async_vault(self, user_id: str) -> Vault:
        """Get the caller's vault, loading it only on first access."""
        if not (user_id.isascii() and user_id.isalnum() and len(user_id) <= 128):
            raise VaultError("forbidden", 403)
        async with self._mutex:
            if not self._active:
                raise VaultError("not_loaded", 503)
            if not self.legacy.available:
                # The original owner cannot be identified safely in this case.
                raise VaultError("vault_unavailable", 503)
            if user_id not in self._vaults:
                vault = Vault(
                    self.hass, self.entry, self.directory / user_id, user_id=user_id
                )
                await vault.async_load()
                self._vaults[user_id] = vault
            return self._vaults[user_id]

    async def async_owner_changed(self, event: Event[dict[str, str]]) -> None:
        """Lock the affected user's open vault on account revocation."""
        if vault := self._vaults.get(event.data.get("user_id", "")):
            await vault.async_owner_changed(event)

    async def async_shutdown(self) -> None:
        """Close all loaded vaults and prevent new vault requests."""
        self._active = False
        async with self._mutex:
            await asyncio.gather(
                *(vault.async_shutdown() for vault in self._vaults.values())
            )
