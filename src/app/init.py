# this is NOT meant to be __init__.py

import logging
import logging.config
from pathlib import Path

import rtoml

from discord import markdown as md
from disnake import APISlashCommand, Client, HTTPException
from disnake.abc import Messageable
from disnake.ext import commands

from app.core import AppState
from app.core.log import patch_file_handler
from app.core.state import AppCommandIndex
from app.structs import ItemPack, SpritePack
from app.typeshed import StrPath

_LOG = logging.getLogger(__name__)


async def sync_commands(bot: commands.InteractionBot, /) -> None:
    _LOG.info("Command sync initiated")
    await bot._prepare_application_commands()  # pyright: ignore[reportPrivateUsage]
    _LOG.info("Command sync finished")

    AppState.global_command_mentions.clear()

    connection = bot._connection  # pyright: ignore[reportPrivateUsage]

    for command in connection._global_application_commands.values():  # pyright: ignore[reportPrivateUsage]
        if not isinstance(command, APISlashCommand):
            continue

        AppState.global_command_mentions[command.name] = md.command_mention(command)

    for guild_id, guild_commands in connection._guild_application_commands.items():  # pyright: ignore[reportPrivateUsage]
        for command in guild_commands.values():
            if not isinstance(command, APISlashCommand):
                continue

            index = AppCommandIndex(name=command.name, guild_id=guild_id)
            AppState.guild_command_mentions[index] = md.command_mention(command)


def config_logging(path: StrPath, /) -> None:
    """Configure the logging module."""
    config = rtoml.load(Path(path))["logging"]
    patch_file_handler()
    logging.config.dictConfig(config)
    logging.captureWarnings(True)


def set_sprite_pack(pack: SpritePack, /) -> None:
    _LOG.info("Storing sprite pack: images=%d", len(pack))
    AppState.sprite_pack = pack


def set_item_pack(pack: ItemPack, /) -> None:
    _LOG.info(
        "Storing item pack: reloaded=%d, legacy=%d",
        len(pack.reloaded_items),
        len(pack.legacy_items),
    )
    AppState.item_pack = pack


async def setup_logs_channel(client: Client, channel_id: int) -> None:
    try:
        channel = await client.fetch_channel(channel_id)

    except HTTPException as exc:
        _LOG.error("Fetching logs channel failed", exc_info=exc)
        return

    if not isinstance(channel, Messageable):
        _LOG.error(
            "Channel is not Messageable: type=%s",
            # abc.PrivateChannel does not expose .type, but DMChannel does
            channel.type.name,  # pyright: ignore[reportAttributeAccessIssue, reportUnknownArgumentType]
        )
        return

    _LOG.info("Logs channel: #%s", channel.name)
    AppState.logs_channel = channel
