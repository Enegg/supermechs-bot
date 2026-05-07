from collections import abc
from typing import ClassVar, Final, cast as type_cast, final

import aiohttp
import msgspec
import psutil

import disnake
from discord.entities import AbstractUser, NullUser
from disnake import Locale, LocalizationProtocol

from app.structs import ItemPack, SpritePack
from app.typeshed import Bot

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


@final
class AppState:
    bot: ClassVar[Bot]
    bot_user_info: ClassVar[BotUserInfo] = BotUserInfo()

    http_session: ClassVar[aiohttp.ClientSession]
    """App-lifetime HTTP session."""
    app_process: Final[psutil.Process] = psutil.Process()
    app_sloc: int = 0

    item_pack: ClassVar[ItemPack] = ItemPack()
    sprite_pack: ClassVar[SpritePack] = {}

    debug_log_components: ClassVar[bool] = False
    recently_loaded_plugin: ClassVar[str | None] = None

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
