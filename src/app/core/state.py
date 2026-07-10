from collections import abc
from typing import ClassVar, Final, Literal, NamedTuple, cast as type_cast, final

import msgspec
import psutil

import discord.markdown as md
import disnake
from discord.entities import AbstractUser, NullUser
from disnake import ApplicationCommandInteraction, Locale, LocalizationProtocol
from disnake.abc import Messageable

from app.aio import HTTPSession
from app.structs import ItemPack, SpriteKey, SpritePack
from app.typeshed import Bot, Interaction
from resources import HttpResource

import supermechs.all as sm

__all__ = ("AppState",)


class LocaleInfo(msgspec.Struct):
    english_name: str
    local_name: str
    flag_emoji: str | None = None
    region: str | None = None


class BotUserInfo(msgspec.Struct):
    owner: AbstractUser = NullUser
    team: disnake.Team | None = None
    bot_public: bool = False


type CommandName = Literal["item", "legacy-item"]


class AppCommandIndex(NamedTuple):
    name: str
    guild_id: int


@final
class AppState:
    bot: ClassVar[Bot]
    bot_user_info: ClassVar[BotUserInfo] = BotUserInfo()

    http_session: ClassVar[HTTPSession]
    """App-lifetime HTTP session."""
    app_process: Final[psutil.Process] = psutil.Process()
    app_sloc: int = 0

    item_pack: ClassVar[ItemPack] = ItemPack()
    sprite_pack: ClassVar[SpritePack] = {}

    debug_log_components: ClassVar[bool] = False
    recently_loaded_plugin: ClassVar[str | None] = None

    global_command_mentions: Final[abc.MutableMapping[str, str]] = {}
    guild_command_mentions: Final[abc.MutableMapping[AppCommandIndex, str]] = {}
    logs_channel: ClassVar[Messageable | None] = None

    @final
    class I18n:
        type LocalePair[KT] = tuple[KT, Locale]

        stats: Final[abc.MutableMapping[LocalePair[str], str]] = {}
        messages: Final[abc.MutableMapping[LocalePair[str], str]] = {}
        locale_info: Final[abc.MutableMapping[Locale, LocaleInfo]] = {}

        command_locale: Final[abc.MutableMapping[str, abc.Mapping[str, str]]] = {}
        # provider only needs .get(_: str, /) -> Mapping[str, str] | None
        localization_provider: Final[LocalizationProtocol] = type_cast(
            "LocalizationProtocol", command_locale
        )
        locale_override: ClassVar[Locale | None] = None


def get_command_mention(name: CommandName, /, inter: Interaction) -> str:
    # CommandInteraction carries enough data to reliably create a command mention
    if isinstance(inter, ApplicationCommandInteraction):
        return md.command_mention(inter.data)

    # other interaction types (Message, Modal) do not provide enough info to reliably lookup
    # the exact command that has initially sent a message. Therefore, we just try to lookup
    # a global command first, then try looking for a guild-specific one.
    if (mention := AppState.global_command_mentions.get(name)) is not None:
        return mention

    if inter.guild_id is not None:
        mention = AppState.guild_command_mentions.get(
            AppCommandIndex(name=name, guild_id=inter.guild_id)
        )

        if mention is not None:
            return mention

    return f"/{name}"


def get_image_url(key: SpriteKey, /) -> str | None:
    resource = AppState.sprite_pack.get(key)

    if isinstance(resource, HttpResource):
        return resource.uri

    return None


def filter_items(
    slot: str | None = None,
    element: str | None = None,
    rarity: str | None = None,
    legacy: bool = False,
) -> abc.Generator[sm.Item]:
    filters: list[abc.Callable[[sm.Item], bool]] = []

    if slot is not None:
        target_slot = sm.Item.Slot[slot]
        filters.append(lambda item: item.slot_id is target_slot)

    if element is not None:
        target_element = sm.Item.Element[element]
        filters.append(lambda item: item.element is target_element)

    if rarity is not None:
        min_tier = sm.Item.Rarity[rarity]
        filters.append(lambda item: item.stages[0].tier >= min_tier)

    bank = AppState.item_pack.legacy_items if legacy else AppState.item_pack.reloaded_items

    if not filters:
        yield from bank.values()
        return

    for item in bank.values():
        if all(f(item) for f in filters):
            yield item
