from collections import abc
from typing import Final, Literal, NamedTuple

from discord import markdown as md
from disnake import APISlashCommand, ApplicationCommandInteraction
from disnake.ext import commands

from app.typeshed import Interaction

type CommandName = Literal["item", "legacy-item"]


class AppCommandIndex(NamedTuple):
    name: str
    guild_id: int


_GLOBAL_COMMANDS: Final[abc.Mapping[str, str]] = {}
_GUILD_COMMANDS: Final[abc.Mapping[AppCommandIndex, str]] = {}


def command_mention(name: CommandName, /, inter: Interaction) -> str:
    # CommandInteraction carries enough data to reliably create a command mention
    if isinstance(inter, ApplicationCommandInteraction):
        return md.command_mention(inter.data)

    # other interaction types (Message, Modal) do not provide enough info to reliably lookup
    # the exact command that has initially sent a message. Therefore, we just try to lookup
    # a global command first, then try looking for a guild-specific one.
    if (mention := _GLOBAL_COMMANDS.get(name)) is not None:
        return mention

    if inter.guild_id is not None:
        mention = _GUILD_COMMANDS.get(AppCommandIndex(name=name, guild_id=inter.guild_id))

        if mention is not None:
            return mention

    return f"/{name}"


async def populate(bot: commands.InteractionBot, /) -> None:
    from . import sync  # noqa: PLC0415

    await sync.SYNC_FINISHED.wait()

    connection = bot._connection  # pyright: ignore[reportPrivateUsage]

    for command in connection._global_application_commands.values():  # pyright: ignore[reportPrivateUsage]
        if not isinstance(command, APISlashCommand):
            continue

        _GLOBAL_COMMANDS[command.name] = md.command_mention(command)

    for guild_id, guild_commands in connection._guild_application_commands.items():  # pyright: ignore[reportPrivateUsage]
        for command in guild_commands.values():
            if not isinstance(command, APISlashCommand):
                continue

            index = AppCommandIndex(name=command.name, guild_id=guild_id)
            _GUILD_COMMANDS[index] = md.command_mention(command)
