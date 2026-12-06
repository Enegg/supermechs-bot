import logging

import anyio

from disnake.ext import commands

_LOG = logging.getLogger(__name__)
_SYNC_GUARD = anyio.ResourceGuard("syncing")
SYNC_FINISHED = anyio.Event()


async def sync_commands(bot: commands.InteractionBot, /) -> None:
    with _SYNC_GUARD:
        _LOG.info("Command sync initiated")
        await bot._prepare_application_commands()  # pyright: ignore[reportPrivateUsage]
        SYNC_FINISHED.set()
        _LOG.info("Command sync finished")
