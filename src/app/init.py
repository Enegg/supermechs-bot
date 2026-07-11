# this is NOT meant to be __init__.py

import logging
import logging.handlers
import pathlib
import sys

from discord import markdown as md
from disnake import APISlashCommand, Client, HTTPException
from disnake.abc import Messageable
from disnake.ext import commands

from app.core import AppState
from app.core.log import JsonFormatter, normalize_record_path
from app.core.state import AppCommandIndex
from app.structs import ItemPack, SpritePack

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


def config_logging(logs_dir: pathlib.Path, /) -> None:
    """Configure the logging module."""
    app_rotating_file = logs_dir / "log.jsonl"
    disnake_rotating_file = logs_dir / "disnake_log.jsonl"
    logs_dir.mkdir(exist_ok=True, parents=True)

    simple_formatter = logging.Formatter(
        fmt="{asctime} [{levelname:^8}] [{pathname}:{lineno}] {message}",
        datefmt="%Y-%m-%d %H:%M:%S",
        style="{",
    )
    json_formatter = JsonFormatter(fmt_keys={
        "timestamp": "timestamp",
        "level": "levelname",
        "message": "message",
        "logger": "name",
        "module": "module",
        "function": "funcName",
        "line": "lineno",
    })  # fmt: skip

    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.level = logging.INFO
    stdout_handler.formatter = simple_formatter
    stdout_handler.filters = [normalize_record_path]

    app_file_handler = logging.handlers.RotatingFileHandler(
        app_rotating_file, maxBytes=1024 * 1024, backupCount=5, encoding="utf-8"
    )
    app_file_handler.level = logging.DEBUG
    app_file_handler.formatter = json_formatter
    app_file_handler.filters = [normalize_record_path]

    disnake_file_handler = logging.handlers.RotatingFileHandler(
        disnake_rotating_file, maxBytes=1024 * 1024, backupCount=5, encoding="utf-8"
    )
    disnake_file_handler.level = logging.DEBUG
    disnake_file_handler.formatter = json_formatter
    disnake_file_handler.filters = [normalize_record_path]

    disnake_logger = logging.getLogger("disnake")
    disnake_logger.level = logging.DEBUG
    disnake_logger.handlers = [disnake_file_handler]
    disnake_logger.propagate = False

    logging.root.level = logging.INFO
    logging.root.handlers = [stdout_handler, app_file_handler]
    logging.root.filters = [normalize_record_path]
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
