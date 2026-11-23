import datetime as dt
import enum
import math
from collections import abc
from difflib import SequenceMatcher
from functools import partial
from itertools import islice
from typing import Final, Literal, NamedTuple, cast as type_cast
from typing_extensions import TypedDict

from discord import (
    AnyEmoji,
    AutocompleteReturnType,
    ComponentLimits,
    CustomEmoji,
    InteractionLimits,
    markdown as md,
)
from disnake import Event, Localized, MessageFlags, OptionChoice
from disnake.ext import commands

from app import const, i18n, structs, stuff, ui
from app.assets import EMOJIS, ICONS, Colors
from app.commands.plugins_factory import create_plugin, create_plugin_handlers
from app.const import (
    ARENA_SIZE,
    LEGACY_PK_POWER,
    MAX_RANGE,
    MAX_RELOADED_ITEM_LEVEL,
    MAX_RELOADED_ITEM_RANK,
    MAXED_ARENA_BUFFS,
    FoodPower,
)
from app.core.state import State
from app.devtools import debug_components
from app.typeshed import CommandInteraction
from resources import HttpResource

import supermechs.all as sm
from supermechs import stats
from supermechs.enums import ItemElement, ItemRarity, ItemSlot, ItemStat

MAX_EMOJIS = 4
"""Threshold for multiple emojis shown inline in the stats field."""
LINES_PER_BUTTON = 2
# if we have space for it, add some padding for clarity
RANGE_DISPLAY_PADDING = 2

SLOT_CHOICES = (
    OptionChoice(Localized("Torso", key="CHOICE_TORSO"), ItemSlot.torso.name),
    OptionChoice(Localized("Legs", key="CHOICE_LEGS"), ItemSlot.legs.name),
    OptionChoice(Localized("Drone", key="CHOICE_DRONE"), ItemSlot.drone.name),
    OptionChoice(Localized("Side weapon", key="CHOICE_SIDE_WEAPON"), ItemSlot.side_weapon.name),
    OptionChoice(Localized("Top weapon", key="CHOICE_TOP_WEAPON"), ItemSlot.top_weapon.name),
    OptionChoice(Localized("Teleport", key="CHOICE_TELEPORT"), ItemSlot.teleport.name),
    OptionChoice(Localized("Charge Engine", key="CHOICE_CHARGE"), ItemSlot.charge.name),
    OptionChoice(Localized("Grappling Hook", key="CHOICE_HOOK"), ItemSlot.hook.name),
    OptionChoice(Localized("Shield", key="CHOICE_SHIELD"), ItemSlot.shield.name),
    OptionChoice(Localized("Module", key="CHOICE_MODULE"), ItemSlot.module.name),
    OptionChoice(Localized("Perk", key="CHOICE_PERK"), ItemSlot.perk.name),
)
ELEMENT_CHOICES = (
    OptionChoice(Localized("Physical", key="CHOICE_PHYS"), ItemElement.physical.name),
    OptionChoice(Localized("Explosive", key="CHOICE_EXPL"), ItemElement.explosive.name),
    OptionChoice(Localized("Electric", key="CHOICE_ELEC"), ItemElement.electric.name),
    OptionChoice(Localized("Combined", key="CHOICE_COMB"), ItemElement.combined.name),
    OptionChoice(Localized("Other", key="CHOICE_NONE"), ItemElement.other.name),
)
LEGACY_ELEMENT_CHOICES = (*ELEMENT_CHOICES[:3], ELEMENT_CHOICES[-1])
LEGACY_TIER_CHOICES = (
    OptionChoice(Localized("Common", key="CHOICE_C"), ItemRarity.common.name),
    OptionChoice(Localized("Rare", key="CHOICE_R"), ItemRarity.rare.name),
    OptionChoice(Localized("Epic", key="CHOICE_E"), ItemRarity.epic.name),
    OptionChoice(Localized("Legendary", key="CHOICE_L"), ItemRarity.legendary.name),
    OptionChoice(Localized("Mythical", key="CHOICE_M"), ItemRarity.mythical.name),
)
TIER_CHOICES = (
    *LEGACY_TIER_CHOICES,
    OptionChoice(Localized("Divine", key="CHOICE_D"), ItemRarity.divine.name),
    OptionChoice(Localized("Perk", key="CHOICE_P"), ItemRarity.perk.name),
)


class FilledOptions(TypedDict, total=False, closed=True):
    slot: str
    element: str
    rarity: str


def format_real(num: int | float, decimals: int) -> str:
    num = round(float(num), decimals)

    if num.is_integer():
        return f"{num:.0f}"

    return f"{num:.{decimals}f}"


# https://en.wikipedia.org/wiki/Metric_prefix
METRIC_SUFFIXES = ("", "k", "M", "G", "T")
# abbreviate at 5+ digits
METRIC_FORMAT_THRESHOLD = 1e4


def format_real_to_metric(n: int | float, /) -> str:
    """Format a number with a k/M/… metric suffix for `abs(n) >= 1e4`.

    >>> format_real_to_metric(-9999)
    "-9,999"
    >>> format_real_to_metric(10_000)
    "10k"
    >>> format_real_to_metric(1.2e6)
    "1.2M"
    """
    if abs(n) < METRIC_FORMAT_THRESHOLD:
        return f"{n:,}"

    exp = math.floor(math.log(abs(n), 1e3))
    exp = min(exp, len(METRIC_SUFFIXES) - 1)
    return format_real(n / math.pow(1e3, exp), 1) + METRIC_SUFFIXES[exp]


def divmod_round(x: int, y: int, f: float, /) -> tuple[int, int]:
    """Like divmod, but if `x%y >= y*f`, returns `(a//b+1, 0)`."""
    a, b = divmod(x, y)
    if b >= y * f:
        return a + 1, 0
    return a, b


def format_damage_default(lo: int, hi: int, /) -> str:
    if hi and lo != hi:
        return f"{lo}-{hi}"

    return str(lo)


def format_damage_average(lo: int | float, hi: int | float, /, *, decimals: int = 1) -> str:
    mean = (lo + hi) / 2
    dev = math.sqrt(((lo - mean) ** 2 + (hi - mean) ** 2) / 2) / mean * 100.0
    str_mean = format_real(mean, 1)
    str_dev = format_real(dev, decimals)
    return f"{str_mean} ±{str_dev}%"


def format_range(lo: int, hi: int, /) -> str:
    if hi <= 0:
        return f"{lo}+"

    if lo == hi:
        return str(lo)

    return f"{lo}-{hi}"


def format_range_display(item: sm.Item, stats: sm.ItemStats, /) -> str:
    damage_emoji = EMOJIS.get_element(item.element).mention
    empty_emoji = EMOJIS.arena_position_empty.mention

    lo = stats.range_min - 1
    hi = MAX_RANGE if stats.range_max <= 0 else stats.range_max

    # ... <dmg> <slot> <dmg> ...
    if item.slot_id is sm.Item.Slot.teleport and hi <= MAX_RANGE // 2:
        r = hi - lo
        return (
            empty_emoji * RANGE_DISPLAY_PADDING
            + damage_emoji * r
            + EMOJIS.item_slot_teleport.mention
            + damage_emoji * r
            + empty_emoji * RANGE_DISPLAY_PADDING
        )

    # <retreat/recoil> ... <slot> ... <advance> ... <dmg> ... <end>
    range_display: list[str] = []
    if stats.retreat != 0:
        range_display.append(EMOJIS.stat_retreat.mention)
        range_display.append(empty_emoji * (stats.retreat - 1))
    elif stats.recoil != 0:
        range_display.append(EMOJIS.stat_recoil.mention)
        range_display.append(empty_emoji * (stats.recoil - 1))

    range_display.append(EMOJIS.get_item_slot(item.slot_id).mention)
    # if advance would appear after beginning of damage range, don't show it
    if stats.advance != 0 and stats.advance < stats.range_min:
        range_display.append(empty_emoji * (stats.advance - 1))
        range_display.append(EMOJIS.stat_advance.mention)

    range_display.append(
        empty_emoji * (lo - stats.advance if stats.advance < stats.range_min else lo)
    )
    range_display.append(damage_emoji * (hi - lo))
    width = (stats.retreat or stats.recoil) + max(hi, stats.advance)
    if width > ARENA_SIZE // 2:
        range_display.append(empty_emoji * (MAX_RANGE - width))
        range_display.append(EMOJIS.arena_position_corner.mention)
    else:
        range_display.append(empty_emoji * RANGE_DISPLAY_PADDING)

    return "".join(range_display)


def format_stats(
    item: sm.Item, item_stats: sm.ItemStats, gettext: i18n.GetText, *, avg: bool
) -> tuple[list[str], list[str]]:
    def fmte(emoji: str, value: int | str, stat_key: ItemStat, /) -> str:
        return f"{emoji} **{value}** {gettext.get_stat_name(stat_key)}"

    def fmt(value: int | str, stat_key: ItemStat, /) -> str:
        return fmte(EMOJIS.get_stat(stat_key).mention, value, stat_key)

    format_damage: abc.Callable[[int, int], str] = (
        format_damage_average if avg else format_damage_default
    )

    stats_lines: list[str] = []
    costs_lines: list[str] = []

    # fmt: off
    if item_stats.weight:
        stats_lines.append(fmt(item_stats.weight, ItemStat.weight))
    if item_stats.hit_points:
        stats_lines.append(fmt(item_stats.hit_points, ItemStat.hit_points))
    if item_stats.energy_capacity:
        stats_lines.append(fmt(item_stats.energy_capacity, ItemStat.energy_capacity))
    if item_stats.energy_regeneration:
        stats_lines.append(fmt(item_stats.energy_regeneration, ItemStat.energy_regeneration))
    if item_stats.heat_capacity:
        stats_lines.append(fmt(item_stats.heat_capacity, ItemStat.heat_capacity))
    if item_stats.heat_cooling:
        stats_lines.append(fmt(item_stats.heat_cooling, ItemStat.heat_cooling))
    if item_stats.physical_resistance:
        stats_lines.append(fmt(item_stats.physical_resistance, ItemStat.physical_resistance))
    if item_stats.explosive_resistance:
        stats_lines.append(fmt(item_stats.explosive_resistance, ItemStat.explosive_resistance))
    if item_stats.electric_resistance:
        stats_lines.append(fmt(item_stats.electric_resistance, ItemStat.electric_resistance))
    if item_stats.bullets_capacity:
        stats_lines.append(fmt(item_stats.bullets_capacity, ItemStat.bullets_capacity))
    if item_stats.rockets_capacity:
        stats_lines.append(fmt(item_stats.rockets_capacity, ItemStat.rockets_capacity))
    if item_stats.physical_damage_min:
        stats_lines.append(fmt(format_damage(item_stats.physical_damage_min, item_stats.physical_damage_max), ItemStat.physical_damage))
    if item_stats.physical_resistance_damage:
        stats_lines.append(fmt(item_stats.physical_resistance_damage, ItemStat.physical_resistance_damage))
    if item_stats.electric_damage_min:
        stats_lines.append(fmt(format_damage(item_stats.electric_damage_min, item_stats.electric_damage_max), ItemStat.electric_damage))
    if item_stats.energy_damage:
        stats_lines.append(fmt(item_stats.energy_damage, ItemStat.energy_damage))
    if item_stats.energy_capacity_damage:
        stats_lines.append(fmt(item_stats.energy_capacity_damage, ItemStat.energy_capacity_damage))
    if item_stats.regeneration_damage:
        stats_lines.append(fmt(item_stats.regeneration_damage, ItemStat.regeneration_damage))
    if item_stats.electric_resistance_damage:
        stats_lines.append(fmt(item_stats.electric_resistance_damage, ItemStat.electric_resistance_damage))
    if item_stats.explosive_damage_min:
        stats_lines.append(fmt(format_damage(item_stats.explosive_damage_min, item_stats.explosive_damage_max), ItemStat.explosive_damage))
    if item_stats.heat_damage:
        stats_lines.append(fmt(item_stats.heat_damage, ItemStat.heat_damage))
    if item_stats.heat_capacity_damage:
        stats_lines.append(fmt(item_stats.heat_capacity_damage, ItemStat.heat_capacity_damage))
    if item_stats.cooling_damage:
        stats_lines.append(fmt(item_stats.cooling_damage, ItemStat.cooling_damage))
    if item_stats.explosive_resistance_damage:
        stats_lines.append(fmt(item_stats.explosive_resistance_damage, ItemStat.explosive_resistance_damage))
    if item_stats.walk:
        stats_lines.append(fmt(item_stats.walk, ItemStat.walk))
    if item_stats.jump:
        stats_lines.append(fmt(item_stats.jump, ItemStat.jump))
    if item_stats.range_min:
        stats_lines.append(fmt(format_range(item_stats.range_min, item_stats.range_max), ItemStat.range))
    if item_stats.push:
        count = 1 if item_stats.push > MAX_EMOJIS else item_stats.push
        stats_lines.append(fmte(str(EMOJIS.stat_push) * count, item_stats.push, ItemStat.push))
    if item_stats.pull:
        count = 1 if item_stats.pull > MAX_EMOJIS else item_stats.pull
        stats_lines.append(fmte(str(EMOJIS.stat_pull) * count, item_stats.pull, ItemStat.pull))
    if item_stats.recoil:
        stats_lines.append(fmt(item_stats.recoil, ItemStat.recoil))
    if item_stats.advance:
        stats_lines.append(fmt(item_stats.advance, ItemStat.advance))
    if item_stats.retreat:
        stats_lines.append(fmt(item_stats.retreat, ItemStat.retreat))
    if item_stats.range_min or item_stats.retreat:
        stats_lines.append(format_range_display(item, item_stats))
    if item_stats.repair:
        stats_lines.append(fmt(item_stats.repair, ItemStat.repair))
    if item_stats.block_percentage:
        stats_lines.append(fmte(EMOJIS.stat_block_percentage.mention, f"{item_stats.block_percentage}%", ItemStat.block_percentage))
    if item_stats.heat_per_block and item_stats.hit_points_per_block:
        stats_lines.append(f"{EMOJIS.stat_heat_generation} **{item_stats.heat_per_block}** Heat per {EMOJIS.stat_hit_points} **{item_stats.hit_points_per_block}** damage blocked")
    if item_stats.energy_per_block and item_stats.hit_points_per_block:
        stats_lines.append(f"{EMOJIS.stat_energy_cost} **{item_stats.energy_per_block}** Energy per {EMOJIS.stat_hit_points} **{item_stats.hit_points_per_block}** damage blocked")
    if item_stats.uses:
        count = 1 if item_stats.uses > MAX_EMOJIS else item_stats.uses
        costs_lines.append(fmte(str(EMOJIS.stat_uses) * count, item_stats.uses, ItemStat.uses))
    if item_stats.backfire:
        costs_lines.append(fmt(item_stats.backfire, ItemStat.backfire))
    if item_stats.heat_generation:
        costs_lines.append(fmt(item_stats.heat_generation, ItemStat.heat_generation))
    if item_stats.energy_cost:
        costs_lines.append(fmt(item_stats.energy_cost, ItemStat.energy_cost))
    if item_stats.bullets_cost:
        costs_lines.append(fmt(item_stats.bullets_cost, ItemStat.bullets_cost))
    if item_stats.rockets_cost:
        costs_lines.append(fmt(item_stats.rockets_cost, ItemStat.rockets_cost))
    if item_stats.advance or item_stats.retreat:
        # if item has no costs, don't put jump-required separately
        (costs_lines or stats_lines).append(f"{EMOJIS.stat_jump} **{gettext('item-lookup-jump-required')}**")
    # fmt: on
    return stats_lines, costs_lines


def has_damage_spread(stats: sm.ItemStats, /) -> bool:
    return (
        stats.physical_damage_min != stats.physical_damage_max
        or stats.explosive_damage_min != stats.explosive_damage_max
        or stats.electric_damage_min != stats.electric_damage_max
    )


def has_damage(stats: sm.ItemStats, /) -> bool:
    return (
        stats.physical_damage_min != 0
        or stats.explosive_damage_min != 0
        or stats.electric_damage_min != 0
    )


def has_buff_affected_stats(stats: sm.ItemStats, /) -> bool:
    return (
        stats.energy_capacity != 0
        or stats.energy_regeneration != 0
        or stats.energy_damage != 0
        or stats.heat_capacity != 0
        or stats.heat_cooling != 0
        or stats.heat_damage != 0
        or stats.physical_damage_min != 0
        or stats.explosive_damage_min != 0
        or stats.electric_damage_min != 0
        or stats.physical_resistance != 0
        or stats.explosive_resistance != 0
        or stats.electric_resistance != 0
        or stats.backfire != 0
    )


def embed_emoji_name(emoji: AnyEmoji, value: int) -> AnyEmoji:
    """Prefix custom emoji's name with an integer value. Does nothing for normal emojis."""
    if isinstance(emoji, CustomEmoji):
        return emoji.__replace__(name=f"{value:_}_{emoji.name}")
    return emoji


def text_into_sections(
    lines: abc.Sequence[str], buttons: abc.Sequence[ui.ActionButton], lines_per_button: int = 2
) -> list[ui.Section]:
    buttons = list(reversed(buttons))
    sections: list[ui.Section] = []

    i = 0
    while buttons and (start := lines_per_button * i) < len(lines):
        button = buttons.pop()
        sections.append(ui.Section(
            ui.TextDisplay(
                "\n".join(lines[start : lines_per_button * (i + 1) if buttons else len(lines)])
            ),
            accessory=button,
        ))  # fmt: skip
        i += 1

    while buttons:
        sections.append(ui.Section(ui.TextDisplay("\u2800"), accessory=buttons.pop()))

    return sections


plugin = create_plugin(__name__)


class ReloadedUIContext(NamedTuple):
    item_id: sm.Item.Id
    stage_index: int
    level_index: int
    levels_page: int
    damage_average: bool = False
    buffs_enabled: bool = False
    damage_vs_titan: bool = False


class ReloadedComponentIds:
    prefix: Final = "item-lookup"

    stage_select: Final = "stages"
    level_select: Final = "levels"
    buffs_button: Final = "buffs"
    avg_button: Final = "avg"
    titan_button: Final = "dvt"

    type AnyId = Literal["stages", "levels", "buffs", "avg", "dvt"]


def level_to_rank_emoji[T](level_index: int, default: T = None) -> AnyEmoji | T:
    factor = MAX_RELOADED_ITEM_RANK / MAX_RELOADED_ITEM_LEVEL
    new_index = math.floor(level_index * factor)
    return EMOJIS.get_rank(new_index, default)


class MatchQuality(enum.IntEnum):
    # match order:
    # 1. name == query (caseless)
    exact = enum.auto()
    # 2. Overcharged Rocket Battery => "ORB" == query (caseless)
    acronym = enum.auto()
    # 3. name.startswith(query); for multi-word names this also considers inner words
    prefix = enum.auto()
    # 4. query in name
    substring = enum.auto()
    # 5. Levenshtein distance
    fuzzy = enum.auto()


class ItemMatch(NamedTuple):
    name: str
    quality: MatchQuality
    word_index: int = 0
    fuzzy_score: float = 0.0


def acronym_of(name: str, /) -> str | None:
    """Return an acronym of a name, or None if there's only one capital letter in the name.

    >>> print(acronym_of("Overcharged Rocket Battery"))
    orb
    >>> print(acronym_of("Single"))
    None
    """
    if not name:
        return None
    if name[0].isupper() and name[1:].islower():
        # don't bother with single capital letters
        return None
    # names which are partially acronyms are fine
    return "".join(filter(str.isupper, name)).lower()


def get_ratio(name: str, matcher: SequenceMatcher[str], cutoff: float) -> float:
    matcher.set_seq1(name)

    if (score := matcher.real_quick_ratio()) < cutoff:
        return score

    if (score := matcher.quick_ratio()) < cutoff:
        return score

    return matcher.ratio()


def find_matches(
    item_names: abc.Iterable[str], query: str, cutoff: float = 2 / 3
) -> list[ItemMatch]:
    # TODO: operate on "tokens", i.e. "HeronMark" should be seen as-if it was ["Heron", "Mark"]
    query_lowercase = query.casefold()

    results: list[ItemMatch] = []

    seq_matcher = SequenceMatcher(b=query_lowercase)

    for name in item_names:
        name_lowercase = name.casefold()

        if name_lowercase.startswith(query_lowercase):
            results.append(ItemMatch(
                name=name,
                quality=MatchQuality.exact
                if len(name_lowercase) == len(query_lowercase)
                else MatchQuality.prefix,
            ))  # fmt: skip
            continue

        if acronym_of(name) == query_lowercase:
            results.append(ItemMatch(name, quality=MatchQuality.acronym))
            continue

        last_space_index = 0
        # in "my new item", "new" is word_index == 1
        word_index = 0

        while (last_space_index := name_lowercase.find(" ", last_space_index) + 1) != 0:
            word_index += 1
            if name_lowercase.startswith(query_lowercase, last_space_index):
                results.append(ItemMatch(name, MatchQuality.prefix, word_index=word_index))
                break
        else:
            # this is effectively `query_lowercase in name_lowercase`, but also finds number of spaces
            if (query_index := name_lowercase.find(query_lowercase)) != -1:
                results.append(ItemMatch(
                    name,
                    quality=MatchQuality.substring,
                    # number of spaces preceeding the match == index of first matching word
                    word_index=name_lowercase.count(" ", None, query_index),
                ))  # fmt: skip
                continue

            ratios = [
                get_ratio(name_part, seq_matcher, cutoff) for name_part in name_lowercase.split(" ")
            ]

            best_ratio = max(ratios)
            if best_ratio > cutoff:
                results.append(
                    ItemMatch(
                        name,
                        quality=MatchQuality.fuzzy,
                        word_index=ratios.index(best_ratio),
                        fuzzy_score=best_ratio,
                    )
                )

    results.sort(key=lambda s: (-s.quality, -s.word_index, s.fuzzy_score), reverse=True)
    return results


def item_name_autocomplete(
    inter: CommandInteraction, input: str, reloaded: bool
) -> AutocompleteReturnType:
    """Autocomplete for items with regard for slot, element & rarity."""
    state = State.magically_get_state()
    filled_options: FilledOptions = type_cast("FilledOptions", inter.filled_options)

    items = stuff.filter_items(
        state.item_pack.reloaded_items if reloaded else state.item_pack.legacy_items,
        slot=filled_options.get("slot"),
        element=filled_options.get("element"),
        rarity=filled_options.get("rarity"),
    )
    names = (item.name for item in items)
    input = input.strip()

    if not input:
        return list(islice(names, InteractionLimits.autocomplete_options))

    matching = find_matches(names, input)
    del matching[InteractionLimits.autocomplete_options :]
    return [match.name for match in matching]


@plugin.slash_command(name="item")
async def slash_item(
    inter: CommandInteraction,
    name: str = commands.Param(autocomplete=partial(item_name_autocomplete, reloaded=True)),
    slot: str | None = commands.Param(None, choices=SLOT_CHOICES),
    element: str | None = commands.Param(None, choices=ELEMENT_CHOICES),
    rarity: str | None = commands.Param(None, choices=TIER_CHOICES),
) -> None:
    """Lookup item info. {{ ITEM }}

    Parameters
    ----------
    name:
        The name of the item. {{ ITEM_NAME }}
    slot:
        Limit suggestions to this item slot. {{ ITEM_SLOT }}
    element:
        Limit suggestions to this element. {{ ITEM_ELEMENT }}
    rarity:
        Remove suggestions below this rarity. {{ ITEM_TIER }}
    """  # noqa: D400
    state = State.magically_get_state()
    gettext = i18n.get_gettext(inter, state)

    for item in stuff.filter_items(state.item_pack.reloaded_items, slot, element, rarity):
        if item.name == name:
            break

    else:
        msg = gettext("unknown-item-name", name=name)
        raise commands.UserInputError(msg)

    stage_index = len(item.stages) - 1
    levels = item.stages[stage_index].levels
    ctx = ReloadedUIContext(
        item_id=item.id,
        stage_index=stage_index,
        level_index=len(levels) - 1,
        levels_page=ui.option_to_page_count(len(levels)),
    )
    container = get_reloaded_item_summary(gettext, item, ctx, state.sprite_pack)
    if __debug__:
        debug_components(container, state.debug)
    await inter.response.send_message(
        components=container, flags=MessageFlags(is_components_v2=True)
    )


async def on_reloaded_lookup_interaction(inter: ui.MessageInteraction) -> None:
    state = State.magically_get_state()
    component, ctx = parse_reloaded_component_id(inter.data.custom_id)
    gettext = i18n.get_gettext(inter, state)
    item_pack = state.item_pack
    # If the bot (re)starts with a new item pack, and a summary of an item from previous
    # pack persists, interaction with it may lead to following scenarios:
    try:
        item = item_pack.reloaded_items[ctx.item_id]

    # 1. The ID is invalid. Can't do much but disabling the view and/or sending a message:
    except KeyError:
        await inter.response.edit_message(components=ui.Container(
            ui.TextDisplay(gettext("item-lookup-item-not-available", command=stuff.get_command_mention("item", inter, state))),
            accent_colour=Colors.error,
        ))  # fmt: skip
        return

    # 2. The ID is valid. It may point to the same or a different item; the data may contain fewer stages/levels.
    # We will assume that if either of the indices doesn't match, it's a different item:
    if (
        len(item.stages) < ctx.stage_index
        or len(item.stages[ctx.stage_index].levels) < ctx.level_index
    ):
        valid_stage_index = min(ctx.stage_index, len(item.stages) - 1)
        valid_level_index = min(ctx.level_index, len(item.stages[valid_stage_index].levels) - 1)
        # TODO: deduce levels_page from level_index
        ctx = ctx.__replace__(
            stage_index=valid_stage_index, level_index=valid_level_index, levels_page=0
        )
        await inter.response.edit_message(
            components=get_reloaded_item_summary(gettext, item, ctx, state.sprite_pack)
        )
        # we cannot easily tell if the item has not changed. (save for parsing the message and comparing item names)
        # If it did, it's going to confuse the user, so lets inform them (even if it didn't)
        await inter.followup.send(
            gettext(
                "item-lookup-item-changed-info",
                command=stuff.get_command_mention("item", inter, state),
            ),
            ephemeral=True,
        )
        return

    # NOTE: using __replace__ directly due to copy.replace(**kwargs: Any)
    match component:
        case ReloadedComponentIds.stage_select:
            assert inter.values
            [option_value] = inter.values
            new_stage_index = int(option_value, 16)

            if new_stage_index > ctx.stage_index:
                ctx = ctx.__replace__(stage_index=new_stage_index, level_index=0, levels_page=1)

            else:
                total_levels = len(item.stages[new_stage_index].levels)
                ctx = ctx.__replace__(
                    stage_index=new_stage_index,
                    level_index=total_levels - 1,
                    levels_page=ui.option_to_page_count(total_levels),
                )

        case ReloadedComponentIds.level_select:
            assert inter.values
            [option_value] = inter.values

            if option_value == "$u":
                ctx = ctx.__replace__(levels_page=ctx.levels_page - 1)

            elif option_value == "$d":
                ctx = ctx.__replace__(levels_page=ctx.levels_page + 1)

            else:
                ctx = ctx.__replace__(level_index=int(option_value))

        case ReloadedComponentIds.buffs_button:
            ctx = ctx.__replace__(buffs_enabled=not ctx.buffs_enabled)

        case ReloadedComponentIds.avg_button:
            ctx = ctx.__replace__(damage_average=not ctx.damage_average)

        case ReloadedComponentIds.titan_button:
            ctx = ctx.__replace__(damage_vs_titan=not ctx.damage_vs_titan)

        case _:
            plugin.logger.warning(
                "%s - unknown component: %r", ReloadedComponentIds.prefix, component
            )

    container = get_reloaded_item_summary(gettext, item, ctx, state.sprite_pack)
    if __debug__:
        debug_components(container, state.debug)
    await inter.response.edit_message(components=container)


def get_item_stats(item: sm.Item, ctx: "ReloadedUIContext | LegacyUIContext", /) -> sm.ItemStats:
    base_stats = item.stages[ctx.stage_index].levels[ctx.level_index].stats

    if not ctx.buffs_enabled:
        return base_stats

    total = [base_stats, stats.bonus_item_stats(base_stats, MAXED_ARENA_BUFFS)]

    if ctx.damage_vs_titan:
        total.append(stats.bonus_damage_vs_titan(base_stats, MAXED_ARENA_BUFFS))

    return stats.combine(total)


def make_reloaded_component_id(component: str, ctx: ReloadedUIContext) -> str:
    flags = ctx.damage_average | ctx.buffs_enabled << 1 | ctx.damage_vs_titan << 2
    return f"{ReloadedComponentIds.prefix}:{component}:{ctx.item_id:x}:{ctx.stage_index}:{ctx.level_index}:{ctx.levels_page}:{flags:x}"


def parse_reloaded_component_id(
    id: str, /
) -> tuple[ReloadedComponentIds.AnyId | str, ReloadedUIContext]:
    _, component, item_id, stage_index, level_index, levels_page, flags = id.split(":", 6)
    flags = int(flags, 16)
    return (
        component,
        ReloadedUIContext(
            item_id=sm.Item.Id(int(item_id, 16)),
            stage_index=int(stage_index),
            level_index=int(level_index),
            levels_page=int(levels_page),
            damage_average=flags & 1 == 1,
            buffs_enabled=flags >> 1 & 1 == 1,
            damage_vs_titan=flags >> 2 & 1 == 1,
        ),
    )


def get_reloaded_item_summary(
    gettext: i18n.GetText, item: sm.Item, ctx: ReloadedUIContext, sprite_pack: structs.SpritePack
) -> ui.Container:
    stage = item.stages[ctx.stage_index]
    levels = stage.levels
    item_stats = get_item_stats(item, ctx)
    container, add_component = ui.container(accent_color=Colors.get_tier(stage.tier))

    # ------------------------------------- title, description -------------------------------------
    subtitle_parts: list[str] = []

    if item.element is not sm.Item.Element.other:
        subtitle_parts.append(item.element.name)

    subtitle_parts.append(item.slot_id.name.replace("_", " "))
    subtitle_parts[0] = subtitle_parts[0].capitalize()

    transform_range = "".join(
        EMOJIS.get_tier_circle(stage.tier).mention
        if i == ctx.stage_index
        else (EMOJIS.get_tier_ring(stage.tier).mention)
        for i, stage in enumerate(item.stages)
    )
    is_max_level: Final = ctx.level_index == len(levels) - 1
    is_max_stage: Final = ctx.stage_index == len(item.stages) - 1
    power_level = "max" if is_max_stage and is_max_level else str(levels[ctx.level_index].level)
    title_lines = [
        f"## {item.name}",
        f"*{' '.join(subtitle_parts)}*",
        f"-# {transform_range}",
        f"{gettext('item-lookup-power-level')}: **{power_level}** {level_to_rank_emoji(ctx.level_index, const.NULL_EMOJI)}",
    ]

    # - - - - - - - - - - - - - - - - - - - - power required - - - - - - - - - - - - - - - - - - - -
    if power_required := levels[ctx.level_index].power_required:
        # energizing
        power_line = (
            f"{gettext('item-lookup-power-required')}: "
            f"**{format_real_to_metric(power_required)}**"
            f"{embed_emoji_name(EMOJIS.stat_power, power_required)}"
        )

        target_is_pk = item.subtype is sm.Item.Subtype.power_kit
        rare_pk_power = FoodPower.rare_pk_to_pk if target_is_pk else FoodPower.rare_pk
        common_pk_power = FoodPower.common_pk_to_pk if target_is_pk else FoodPower.common_pk

        rare_pks, power = divmod_round(power_required, rare_pk_power, 0.95)
        common_pks, power = divmod_round(power, common_pk_power, 0.95)
        rare_items, power = divmod_round(power, FoodPower.rare_item, 0.8)
        common_items, leftover = divmod_round(power, FoodPower.common_item, 0.75)

        power_kits: list[str] = []

        if rare_pks:
            power_kits.append(f"**{rare_pks}**×{EMOJIS.power_kit_rare}")  # noqa: RUF001
        if common_pks:
            power_kits.append(f"**{common_pks}**×{EMOJIS.power_kit_common}")  # noqa: RUF001
        if rare_items:
            power_kits.append(f"**{rare_items}**×{EMOJIS.card_rare}")  # noqa: RUF001
        if common_items:
            power_kits.append(f"**{common_items}**×{EMOJIS.card_common}")  # noqa: RUF001
        if leftover and power_kits:
            power_kits.append(f"+**{leftover}**")

        if power_kits:
            power_line += f"({' '.join(power_kits)})"

        title_lines.append(power_line)

    # - - - - - - - - - - - - - - - - - - - - - gold costs - - - - - - - - - - - - - - - - - - - - -
    if cumulative_gold_cost := sum(levels[i].upgrade_gold_cost for i in range(ctx.level_index)):
        title_lines.append(
            f"{gettext('item-lookup-total-upgrade-cost')}: "
            f"**{format_real_to_metric(cumulative_gold_cost)}** "
            f"{embed_emoji_name(EMOJIS.currency_gold, cumulative_gold_cost)}"
        )

    if is_max_level and not is_max_stage:
        if stage.evolution_gold_cost:
            title_lines.append(
                f"{gettext('item-lookup-evolution-cost')}: "
                f"**{format_real_to_metric(stage.evolution_gold_cost)}** "
                f"{embed_emoji_name(EMOJIS.currency_gold, stage.evolution_gold_cost)}"
            )
        elif stage.ascension_gold_cost:
            title_lines.append(
                f"{gettext('item-lookup-ascension-cost')}: "
                f"**{format_real_to_metric(stage.ascension_gold_cost)}** "
                f"{embed_emoji_name(EMOJIS.currency_gold, stage.ascension_gold_cost)}"
            )

    title = ui.TextDisplay("\n".join(title_lines))

    match ICONS.get_item_slot(item.slot_id):
        case HttpResource(url):
            add_component(ui.Section(title, accessory=ui.thumbnail(url)))

        case _:
            add_component(title)

    # ------------------------------------------- stats --------------------------------------------
    if item.subtype is sm.Item.Subtype.power_kit:
        boost_power = levels[ctx.level_index].power_contribution
        add_component(ui.TextDisplay(
            f"{EMOJIS.stat_power} **{boost_power}** {gettext('boost-power')}"
        ))  # fmt: skip
    else:
        stats_lines, costs_lines = format_stats(item, item_stats, gettext, avg=ctx.damage_average)

        if not (stats_lines or costs_lines):
            add_component(ui.TextDisplay(f"-# {gettext('item-lookup-no-stats')}"))

        else:
            buttons: list[ui.ActionButton] = []

            if has_buff_affected_stats(item_stats):
                buttons.append(ui.ActionButton(
                    label=gettext("item-lookup-ui-buffs"),
                    style=ui.ButtonStyle.green if ctx.buffs_enabled else ui.ButtonStyle.gray,
                    emoji="⚔️",
                    custom_id=make_reloaded_component_id(ReloadedComponentIds.buffs_button, ctx),
                ))  # fmt: skip
            if has_damage_spread(item_stats):
                buttons.append(ui.ActionButton(
                    label=gettext("item-lookup-ui-damage-avg"),
                    style=ui.ButtonStyle.green if ctx.damage_average else ui.ButtonStyle.gray,
                    emoji=EMOJIS.get_element(item.element).to_partial(),
                    custom_id=make_reloaded_component_id(ReloadedComponentIds.avg_button, ctx),
                ))  # fmt: skip
            if has_damage(item_stats):
                buttons.append(ui.ActionButton(
                    label=gettext("item-lookup-ui-damage-vs-titans"),
                    style=ui.ButtonStyle.green if ctx.buffs_enabled and ctx.damage_vs_titan else ui.ButtonStyle.gray,
                    disabled=not ctx.buffs_enabled,
                    emoji=EMOJIS.get_element(item.element).to_partial(),
                    custom_id=make_reloaded_component_id(ReloadedComponentIds.titan_button, ctx),
                ))  # fmt: skip

            main_stats = stats_lines or costs_lines
            main_stats.insert(0, f"**{gettext('item-lookup-stats-header')}:**")

            if not buttons:
                add_component(ui.TextDisplay("\n".join(main_stats)))
            else:
                deficit = len(buttons) * LINES_PER_BUTTON - len(main_stats)

                if deficit > 0 and main_stats is stats_lines and costs_lines:
                    main_stats.extend(costs_lines[:deficit])
                    del costs_lines[:deficit]

                container.children.extend(text_into_sections(main_stats, buttons, LINES_PER_BUTTON))

            if stats_lines and costs_lines:
                add_component(ui.Separator(divider=False))
                add_component(ui.TextDisplay("\n".join(costs_lines)))

    # ------------------------------------------- image --------------------------------------------
    if (sprite_url := stuff.get_image_url((item.id, stage.tier), sprite_pack)) is not None:
        add_component(ui.MediaGallery(ui.media_gallery_item(sprite_url)))
    else:
        add_component(ui.TextDisplay(f"*{gettext('item-lookup-no-image')}*"))

    # ---------------------------------------- stage select ----------------------------------------
    if len(item.stages) > 1:
        add_component(ui.ActionRow(ui.StringSelect(
            options=[
                ui.SelectOption(
                    label=gettext.get_tier_name(stage.tier).capitalize(),
                    value=f"{i:x}",
                    emoji=(
                        EMOJIS.get_tier_circle(stage.tier)
                        if i == ctx.stage_index
                        else EMOJIS.get_tier_ring(stage.tier)
                    ).to_partial(),
                    default=i == ctx.stage_index,
                )
                for i, stage in enumerate(item.stages)
            ],
            placeholder=gettext("item-lookup-ui-tier-select-placeholder"),
            custom_id=make_reloaded_component_id(ReloadedComponentIds.stage_select, ctx),
        )))  # fmt: skip

    # ---------------------------------------- level select ----------------------------------------
    if len(levels) > 1:
        page_index = ctx.levels_page - 1
        start, end = ui.get_options_slice_for_page(len(levels), page_index)
        level_options: list[ui.SelectOption] = []
        if start != 0:
            prev_start, prev_end = ui.get_options_slice_for_page(len(levels), page_index - 1)
            level_options.append(ui.SelectOption(
                label=gettext("item-lookup-ui-select-next-label", min=prev_start + 1, max=prev_end),
                value="$u",
                emoji="🔺",
            ))  # fmt: skip
        level_options += [
            ui.SelectOption(
                label=gettext("item-lookup-ui-level-select-label", level=level.level),
                value=str(i),
                emoji=None if (emoji := level_to_rank_emoji(i)) is None else emoji.to_partial(),
                default=i == ctx.level_index,
            )
            for i, level in enumerate(
                levels if start == 0 and end == len(levels) else levels[start:end], start=start
            )
        ]
        if end != len(levels):
            next_start, next_end = ui.get_options_slice_for_page(len(levels), page_index + 1)
            level_options.append(ui.SelectOption(
                label=gettext("item-lookup-ui-select-next-label", min=next_start + 1, max=next_end),
                value="$d",
                emoji="🔻",
            ))  # fmt: skip

        add_component(ui.ActionRow(ui.StringSelect(
            options=level_options,
            placeholder=gettext("item-lookup-ui-level-select-placeholder"),
            custom_id=make_reloaded_component_id(ReloadedComponentIds.level_select, ctx),
        )))  # fmt: skip

    # ------------------------------------- tips, release date -------------------------------------
    tip_display: list[str] = []

    if power_required >= METRIC_FORMAT_THRESHOLD or cumulative_gold_cost >= METRIC_FORMAT_THRESHOLD:
        tip_display.append(
            f"-# tip: press {EMOJIS.stat_power} or {EMOJIS.currency_gold} to view the exact values!"
        )
    if item.release_date is not None:
        when = gettext(
            "item-lookup-released"
            if item.release_date < dt.datetime.now(tz=dt.UTC)
            else "item-lookup-releases"
        )
        tip_display.append(f"-# {when} {md.format_dt(item.release_date, 'R')}")

    if tip_display:
        add_component(ui.TextDisplay("\n".join(tip_display)))
    return container


class LegacyUIContext(NamedTuple):
    item_id: sm.Item.Id
    level_index: int
    damage_average: bool = False
    buffs_enabled: bool = False

    stage_index = 0
    damage_vs_titan = False


class LegacyComponentIds:
    prefix: Final = "legacy-item-lookup"

    level_select: Final = "levels"
    buffs_button: Final = "buffs"
    avg_button: Final = "avg"

    type AnyId = Literal["levels", "buffs", "avg"]


@plugin.slash_command(name="legacy-item")
async def slash_legacy_item(
    inter: CommandInteraction,
    name: str = commands.Param(autocomplete=partial(item_name_autocomplete, reloaded=False)),
    slot: str | None = commands.Param(None, choices=SLOT_CHOICES),
    element: str | None = commands.Param(None, choices=LEGACY_ELEMENT_CHOICES),
    rarity: str | None = commands.Param(None, choices=LEGACY_TIER_CHOICES),
) -> None:
    """Lookup legacy item info.

    Parameters
    ----------
    name:
        The name of the item. {{ ITEM_NAME }}
    slot:
        Limit suggestions to this item slot. {{ ITEM_SLOT }}
    element:
        Limit suggestions to this element. {{ ITEM_ELEMENT }}
    rarity:
        Remove suggestions below this rarity. {{ ITEM_TIER }}
    """
    state = State.magically_get_state()
    gettext = i18n.get_gettext(inter, state)

    for item in stuff.filter_items(state.item_pack.legacy_items, slot, element, rarity):
        if item.name == name:
            break

    else:
        msg = gettext("unknown-item-name", name=name)
        raise commands.UserInputError(msg)

    ctx = LegacyUIContext(item_id=item.id, level_index=0)
    container = get_legacy_item_summary(gettext, item, ctx, state.sprite_pack)
    if __debug__:
        debug_components(container, state.debug)
    await inter.response.send_message(
        components=container, flags=MessageFlags(is_components_v2=True)
    )


async def on_legacy_lookup_interaction(inter: ui.MessageInteraction) -> None:
    state = State.magically_get_state()
    component, ctx = parse_legacy_component_id(inter.data.custom_id)
    gettext = i18n.get_gettext(inter, state)
    item_pack = state.item_pack
    # If the bot (re)starts with a new item pack, and a summary of an item from previous
    # pack persists, interaction with it may lead to following scenarios:
    try:
        item = item_pack.legacy_items[ctx.item_id]

    # 1. The ID is invalid. Can't do much but disabling the view and/or sending a message:
    except KeyError:
        await inter.response.edit_message(components=ui.Container(
            ui.TextDisplay(
                gettext("item-lookup-item-not-available", command=stuff.get_command_mention("legacy-item", inter, state))
            ),
            accent_colour=Colors.error,
        ))  # fmt: skip
        return

    # 2. The ID is valid. It may point to the same or a different item; the data may contain fewer levels.
    # We will assume that if the index doesn't match, it's a different item:
    if len(item.stages[0].levels) < ctx.level_index:
        valid_level_index = min(ctx.level_index, len(item.stages[0].levels) - 1)
        ctx = ctx.__replace__(level_index=valid_level_index)
        await inter.response.edit_message(
            components=get_legacy_item_summary(gettext, item, ctx, state.sprite_pack)
        )
        # we cannot easily tell if the item has not changed. (save for parsing the message and comparing item names)
        # If it did, it's going to confuse the user, so lets inform them (even if it didn't)
        await inter.followup.send(
            gettext(
                "item-lookup-item-changed-info",
                command=stuff.get_command_mention("legacy-item", inter, state),
            ),
            ephemeral=True,
        )
        return

    # NOTE: using __replace__ directly due to copy.replace(**kwargs: Any)
    match component:
        case LegacyComponentIds.level_select:
            assert inter.values
            [option_value] = inter.values
            ctx = ctx.__replace__(level_index=int(option_value))

        case LegacyComponentIds.buffs_button:
            ctx = ctx.__replace__(buffs_enabled=not ctx.buffs_enabled)

        case LegacyComponentIds.avg_button:
            ctx = ctx.__replace__(damage_average=not ctx.damage_average)

        case _:
            plugin.logger.warning(
                "%s - unknown component: %r", LegacyComponentIds.prefix, component
            )

    container = get_legacy_item_summary(gettext, item, ctx, state.sprite_pack)
    if __debug__:
        debug_components(container, state.debug)
    await inter.response.edit_message(components=container)


def make_legacy_component_id(component: str, ctx: LegacyUIContext) -> str:
    flags = ctx.damage_average | ctx.buffs_enabled << 1
    return f"{LegacyComponentIds.prefix}:{component}:{ctx.item_id:x}:{ctx.level_index}:{flags:x}"


def parse_legacy_component_id(id: str, /) -> tuple[LegacyComponentIds.AnyId | str, LegacyUIContext]:
    _, component, item_id, level_index, flags = id.split(":", 4)
    flags = int(flags, 16)
    return (
        component,
        LegacyUIContext(
            item_id=sm.Item.Id(int(item_id, 16)),
            level_index=int(level_index),
            damage_average=flags & 1 == 1,
            buffs_enabled=flags >> 1 & 1 == 1,
        ),
    )


def get_legacy_item_summary(
    gettext: i18n.GetText, item: sm.Item, ctx: LegacyUIContext, sprite_pack: structs.SpritePack
) -> ui.Container:
    tier = item.stages[0].tier
    levels = item.stages[0].levels
    assert len(levels) <= ComponentLimits.string_select_options  # TODO: guard this better
    item_stats = get_item_stats(item, ctx)

    # ------------------------------------- title, description -------------------------------------
    subtitle_parts: list[str] = ["Legacy"]

    if item.element is not sm.Item.Element.other:
        subtitle_parts.append(item.element.name)

    subtitle_parts.append(item.slot_id.name.replace("_", " "))

    power_level = (
        "max" if ctx.level_index == len(levels) - 1 else str(levels[ctx.level_index].level)
    )
    if (tier_emoji := EMOJIS.get_card(tier)) is None:
        tier_emoji = EMOJIS.get_tier_circle(tier)

    rank_emoji = EMOJIS.get_rank(ctx.level_index, const.NULL_EMOJI)
    title_lines = [
        f"## {item.name}",
        f"*{' '.join(subtitle_parts)}* {tier_emoji}",
        f"{gettext('item-lookup-power-level')}: **{power_level}** {rank_emoji}",
    ]

    # - - - - - - - - - - - - - - - - - - - - power required - - - - - - - - - - - - - - - - - - - -
    if power_required := levels[ctx.level_index].power_required:
        # energizing
        power_line = [
            f"{gettext('item-lookup-power-required')}: "
            f"**{format_real_to_metric(power_required)}**"
            f"{embed_emoji_name(EMOJIS.stat_power, power_required)}"
        ]

        if legacy_pks := divmod_round(power_required, LEGACY_PK_POWER, 0.9)[0]:
            power_line.append(f"(**{legacy_pks}**×{EMOJIS.power_kit_common})")  # noqa: RUF001

        title_lines.append("".join(power_line))

    if cumulative_gold_cost := sum(levels[i].upgrade_gold_cost for i in range(ctx.level_index)):
        title_lines.append(
            f"{gettext('item-lookup-total-upgrade-cost')}: "
            f"**{format_real_to_metric(cumulative_gold_cost)}** "
            f"{embed_emoji_name(EMOJIS.currency_gold, cumulative_gold_cost)}"
        )

    title = ui.TextDisplay("\n".join(title_lines))
    container, add_component = ui.container(accent_color=Colors.get_tier(tier))

    match ICONS.get_item_slot(item.slot_id):
        case HttpResource(url):
            add_component(ui.Section(title, accessory=ui.thumbnail(url)))

        case _:
            add_component(title)

    # ------------------------------------------- stats --------------------------------------------
    if item.subtype is sm.Item.Subtype.power_kit:
        boost_power = levels[ctx.level_index].power_contribution
        add_component(ui.TextDisplay(
            f"{EMOJIS.stat_power} **{boost_power}** {gettext('boost-power')}"
        ))  # fmt: skip
    else:
        stats_lines, costs_lines = format_stats(item, item_stats, gettext, avg=ctx.damage_average)

        if not (stats_lines or costs_lines):
            add_component(ui.TextDisplay(f"-# {gettext('item-lookup-no-stats')}"))

        else:
            buttons: list[ui.ActionButton] = []

            if has_buff_affected_stats(item_stats):
                buttons.append(ui.ActionButton(
                    label=gettext("item-lookup-ui-buffs"),
                    style=ui.ButtonStyle.green if ctx.buffs_enabled else ui.ButtonStyle.gray,
                    emoji="⚔️",
                    custom_id=make_legacy_component_id(LegacyComponentIds.buffs_button, ctx),
                ))  # fmt: skip
            if has_damage_spread(item_stats):
                buttons.append(ui.ActionButton(
                    label=gettext("item-lookup-ui-damage-avg"),
                    style=ui.ButtonStyle.green if ctx.damage_average else ui.ButtonStyle.gray,
                    emoji=EMOJIS.get_element(item.element).to_partial(),
                    custom_id=make_legacy_component_id(LegacyComponentIds.avg_button, ctx),
                ))  # fmt: skip

            main_stats = stats_lines or costs_lines
            main_stats.insert(0, f"**{gettext('item-lookup-stats-header')}:**")

            if not buttons:
                add_component(ui.TextDisplay("\n".join(main_stats)))
            else:
                deficit = len(buttons) * LINES_PER_BUTTON - len(main_stats)

                if deficit > 0 and main_stats is stats_lines and costs_lines:
                    main_stats.extend(costs_lines[:deficit])
                    del costs_lines[:deficit]

                container.children.extend(text_into_sections(main_stats, buttons, LINES_PER_BUTTON))

            if stats_lines and costs_lines:
                add_component(ui.Separator(divider=False))
                add_component(ui.TextDisplay("\n".join(costs_lines)))

    # ------------------------------------------- image --------------------------------------------
    if (sprite_url := stuff.get_image_url((item.id, tier), sprite_pack)) is not None:
        add_component(ui.MediaGallery(ui.media_gallery_item(sprite_url)))
    else:
        add_component(ui.TextDisplay(f"*{gettext('item-lookup-no-image')}*"))

    # ---------------------------------------- level select ----------------------------------------
    if len(levels) > 1:
        add_component(ui.ActionRow(ui.StringSelect(
            options=[
                ui.SelectOption(
                    label=gettext("item-lookup-ui-level-select-label", level=level.level),
                    value=str(i),
                    emoji=None if (emoji := EMOJIS.get_rank(i)) is None else emoji.to_partial(),
                    default=i == ctx.level_index,
                )
                for i, level in enumerate(levels)
            ],
            placeholder=gettext("item-lookup-ui-level-select-placeholder"),
            custom_id=make_legacy_component_id(LegacyComponentIds.level_select, ctx),
        )))  # fmt: skip

    # --------------------------------------------- tip --------------------------------------------
    if power_required >= METRIC_FORMAT_THRESHOLD:
        add_component(
            ui.TextDisplay(f"-# tip: press {EMOJIS.stat_power} to view exact power required!")
        )
    return container


@plugin.listener(Event.message_interaction)
async def _(inter: ui.MessageInteraction) -> None:
    if inter.data.custom_id.startswith(ReloadedComponentIds.prefix):
        await on_reloaded_lookup_interaction(inter)

    elif inter.data.custom_id.startswith(LegacyComponentIds.prefix):
        await on_legacy_lookup_interaction(inter)


setup, teardown = create_plugin_handlers(plugin)
