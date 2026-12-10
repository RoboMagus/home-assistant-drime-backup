"""DataUpdateCoordinator for Drime."""

from __future__ import annotations

import logging

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DrimeApiClientAuthenticationError
from .const import CONF_EXTRA_PATHS, CONF_EXTRA_WORKSPACE_IDS, CONF_USER_ID
from .data import ActiveBackupData, DrimeConfigEntry, DrimeData, WorkspaceUsage

LOGGER = logging.getLogger(__name__)


class DrimeUpdateCoordinator(DataUpdateCoordinator[DrimeData]):
    """Class to manage fetching data from the API."""

    active_backup: ActiveBackupData | None = None
    config_entry: DrimeConfigEntry
    degraded_api: bool = False

    async def _async_update_data(self) -> DrimeData:
        """Update data via library."""
        try:
            space_usage = await self.config_entry.runtime_data.client.get_space_usage()

            folder_sizes = {}
            if not self.degraded_api:
                folders = (
                    await self.config_entry.runtime_data.client.get_folders(self.config_entry.data.get(CONF_USER_ID))
                ).get("folders", [])
                folder_hashes = [
                    self.config_entry.runtime_data.backup_folder.hash,
                    *self.config_entry.options.get(CONF_EXTRA_PATHS, {}).values(),
                ]
                folder_sizes = {
                    f["hash"]: f.get("file_size")
                    for f in folders
                    if f.get("type") == "folder" and f.get("hash") in folder_hashes
                }
                LOGGER.debug("Folder sizes: %r", folder_sizes)

            workspace_sizes = {}
            for wid in self.config_entry.options.get(CONF_EXTRA_WORKSPACE_IDS):
                workspace_usage = await self.config_entry.runtime_data.client.get_space_usage(wid)
                workspace_sizes[wid] = WorkspaceUsage.from_dict(workspace_usage["workspace"])

            return DrimeData(
                100 * space_usage["used"] / space_usage["available"],
                space_usage["used"],
                space_usage["available"],
                folder_sizes.get(self.config_entry.runtime_data.backup_folder.hash),
                folder_sizes,
                workspace_sizes,
            )
        except DrimeApiClientAuthenticationError as exception:
            LOGGER.exception("Drime authentication error. Please check API key permissions.")
            raise ConfigEntryAuthFailed from exception
        except Exception as exception:
            raise UpdateFailed from exception

    def update_active_backup(self, active_backup: ActiveBackupData | None) -> None:
        """Push active backup data from backup agent."""
        self.active_backup = active_backup
        self.async_update_listeners()
