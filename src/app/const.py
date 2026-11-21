import sys
from collections import abc
from typing import Final

import psutil

import disnake
from discord import UnicodeEmoji

import supermechs.all as sm
from supermechs.stats import AnyBonus, FlatBonus, MultiplierBonus

APP_PROCESS: Final = psutil.Process()
DISNAKE_URL: Final = "https://github.com/DisnakeDev/disnake"
DISNAKE_VERSION: Final = disnake.__version__
FALLBACK_LOCALE: Final = disnake.Locale.en_US
PYTHON_VERSION: Final = ".".join(map(str, sys.version_info[:3]))
NULL_EMOJI: Final = UnicodeEmoji("❔")
DISCORD_CDN: Final = disnake.Asset.BASE


class Ansi:
    # https://xscript.net/ansi-color-codes
    RESET: Final = "\x1b[0m"

    class Style:
        BOLD: Final = "\x1b[1m"
        DIM: Final = "\x1b[2m"
        ITALIC: Final = "\x1b[3m"
        UNDERLINE: Final = "\x1b[4m"
        STRIKETHROUGH: Final = "\x1b[9m"

    class Fore:
        BLACK: Final = "\x1b[30m"
        RED: Final = "\x1b[31m"
        GREEN: Final = "\x1b[32m"
        YELLOW: Final = "\x1b[33m"
        BLUE: Final = "\x1b[34m"
        MAGENTA: Final = "\x1b[35m"
        CYAN: Final = "\x1b[36m"
        WHITE: Final = "\x1b[37m"

        BRIGHT_BLACK: Final = "\x1b[90m"
        BRIGHT_RED: Final = "\x1b[91m"
        BRIGHT_GREEN: Final = "\x1b[92m"
        BRIGHT_YELLOW: Final = "\x1b[93m"
        BRIGHT_BLUE: Final = "\x1b[94m"
        BRIGHT_MAGENTA: Final = "\x1b[95m"
        BRIGHT_CYAN: Final = "\x1b[96m"
        BRIGHT_WHITE: Final = "\x1b[97m"

        @staticmethod
        def rgb(r: int, g: int, b: int, /) -> str:
            """24-bit color. r, g, b must be in range 0-255."""
            return f"\x1b[38;2;{r};{g};{b}m"

    class Back:
        BLACK: Final = "\x1b[40m"
        RED: Final = "\x1b[41m"
        GREEN: Final = "\x1b[42m"
        YELLOW: Final = "\x1b[43m"
        BLUE: Final = "\x1b[44m"
        MAGENTA: Final = "\x1b[45m"
        CYAN: Final = "\x1b[46m"
        WHITE: Final = "\x1b[47m"

        BRIGHT_BLACK: Final = "\x1b[100m"
        BRIGHT_RED: Final = "\x1b[101m"
        BRIGHT_GREEN: Final = "\x1b[102m"
        BRIGHT_YELLOW: Final = "\x1b[103m"
        BRIGHT_BLUE: Final = "\x1b[104m"
        BRIGHT_MAGENTA: Final = "\x1b[105m"
        BRIGHT_CYAN: Final = "\x1b[106m"
        BRIGHT_WHITE: Final = "\x1b[107m"

        @staticmethod
        def rgb(r: int, g: int, b: int, /) -> str:
            """24-bit color. r, g, b must be in range 0-255."""
            return f"\x1b[48;2;{r};{g};{b}m"


ARENA_BONUSES: Final = sm.ArenaShop[abc.Sequence[AnyBonus]](
    energy_capacity     =MultiplierBonus.from_percentages(0,  1,  3,  5,  7,  9,  11,  13,  15,  17,  20),
    energy_regeneration =MultiplierBonus.from_percentages(0,  1,  3,  5,  7,  9,  11,  13,  15,  17,  20),
    energy_damage       =MultiplierBonus.from_percentages(0,  1,  3,  5,  7,  9,  11,  13,  15,  17,  20),
    heat_capacity       =MultiplierBonus.from_percentages(0,  1,  3,  5,  7,  9,  11,  13,  15,  17,  20),
    heat_cooling        =MultiplierBonus.from_percentages(0,  1,  3,  5,  7,  9,  11,  13,  15,  17,  20),
    heat_damage         =MultiplierBonus.from_percentages(0,  1,  3,  5,  7,  9,  11,  13,  15,  17,  20),
    physical_damage     =MultiplierBonus.from_percentages(0,  1,  3,  5,  7,  9,  11,  13,  15,  17,  20),
    explosive_damage    =MultiplierBonus.from_percentages(0,  1,  3,  5,  7,  9,  11,  13,  15,  17,  20),
    electric_damage     =MultiplierBonus.from_percentages(0,  1,  3,  5,  7,  9,  11,  13,  15,  17,  20),
    physical_resistance =MultiplierBonus.from_percentages(0,  2,  6, 10, 14, 18,  22,  26,  30,  34,  40),
    explosive_resistance=MultiplierBonus.from_percentages(0,  2,  6, 10, 14, 18,  22,  26,  30,  34,  40),
    electric_resistance =MultiplierBonus.from_percentages(0,  2,  6, 10, 14, 18,  22,  26,  30,  34,  40),
    fuel_capacity       =FlatBonus.from_values(0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    fuel_regeneration   =MultiplierBonus.from_percentages(0, 1, 3,  5,  7,  9, 11, 13, 15, 17, 20, 23),
    total_hp            =FlatBonus.from_values(0, 10, 30, 60, 90, 120, 150, 180, 220, 260, 300, 350),
    damage_vs_titans    =MultiplierBonus.from_percentages(0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
    backfire_reduction  =MultiplierBonus.from_percentages(0, -1, -3, -5, -7, -9, -11, -13, -15, -17, -20),
)  # fmt: skip
MAXED_ARENA_BUFFS: Final = sm.ArenaShop[AnyBonus](
    **{
        category.name: getattr(ARENA_BONUSES, category.name)[-1]
        for category in sm.ArenaShop.Category
    }
)


class FoodPower:
    common_item: Final = 400
    rare_item: Final = 1_760
    common_pk: Final = 10_000
    rare_pk: Final = 50_000

    common_pk_to_pk: Final = common_pk // 10 * 11  # +10%
    rare_pk_to_pk: Final = rare_pk // 10 * 11  # +10%


MAX_RELOADED_ITEM_RANK = 13
MAX_RELOADED_ITEM_LEVEL = 50
LEGACY_PK_POWER = 76_800
ARENA_SIZE = 10
# since your mech always occupies one spot in the arena, the range is N-1
MAX_RANGE = ARENA_SIZE - 1
