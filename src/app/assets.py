"""Various assets existing on discord side."""

import logging
from collections import abc
from typing import Any, Final

import attrs

from discord import AnyEmoji, CustomEmoji
from disnake import Color

from app import const, paths
from app.conversion import CONVERTER
from app.utils import chain_maps, read_and_parse_file
from resources import AnyResource, HttpResource

import supermechs.all as sm

_LOG = logging.getLogger("app.init")


@attrs.frozen
class Emojis:
    item_slot_torso: AnyEmoji = const.NULL_EMOJI
    item_slot_legs: AnyEmoji = const.NULL_EMOJI
    item_slot_drone: AnyEmoji = const.NULL_EMOJI
    item_slot_side_weapon: AnyEmoji = const.NULL_EMOJI
    item_slot_top_weapon: AnyEmoji = const.NULL_EMOJI
    item_slot_charge: AnyEmoji = const.NULL_EMOJI
    item_slot_teleport: AnyEmoji = const.NULL_EMOJI
    item_slot_hook: AnyEmoji = const.NULL_EMOJI
    item_slot_shield: AnyEmoji = const.NULL_EMOJI
    item_slot_module: AnyEmoji = const.NULL_EMOJI
    item_slot_perk: AnyEmoji = const.NULL_EMOJI
    item_slot_kit: AnyEmoji = const.NULL_EMOJI

    def get_item_slot(self, field: sm.Item.Slot, /) -> AnyEmoji:
        return getattr(self, "item_slot_" + field.name)

    mech_slot_right_side_weapon: AnyEmoji = const.NULL_EMOJI
    mech_slot_left_side_weapon: AnyEmoji = const.NULL_EMOJI
    mech_slot_right_top_weapon: AnyEmoji = const.NULL_EMOJI
    mech_slot_left_top_weapon: AnyEmoji = const.NULL_EMOJI

    element_other: AnyEmoji = const.NULL_EMOJI
    element_physical: AnyEmoji = const.NULL_EMOJI
    element_explosive: AnyEmoji = const.NULL_EMOJI
    element_electric: AnyEmoji = const.NULL_EMOJI
    element_combined: AnyEmoji = const.NULL_EMOJI

    def get_element(self, field: sm.Item.Element, /) -> AnyEmoji:
        return getattr(self, "element_" + field.name)

    tier_common: AnyEmoji = const.NULL_EMOJI
    tier_rare: AnyEmoji = const.NULL_EMOJI
    tier_epic: AnyEmoji = const.NULL_EMOJI
    tier_legendary: AnyEmoji = const.NULL_EMOJI
    tier_mythical: AnyEmoji = const.NULL_EMOJI
    tier_divine: AnyEmoji = const.NULL_EMOJI
    tier_perk: AnyEmoji = const.NULL_EMOJI
    tier_common_hollow: AnyEmoji = const.NULL_EMOJI
    tier_rare_hollow: AnyEmoji = const.NULL_EMOJI
    tier_epic_hollow: AnyEmoji = const.NULL_EMOJI
    tier_legendary_hollow: AnyEmoji = const.NULL_EMOJI
    tier_mythical_hollow: AnyEmoji = const.NULL_EMOJI
    tier_divine_hollow: AnyEmoji = const.NULL_EMOJI
    tier_perk_hollow: AnyEmoji = const.NULL_EMOJI

    def get_tier_circle(self, field: sm.Item.Rarity, /) -> AnyEmoji:
        return getattr(self, f"tier_{field.name}")

    def get_tier_ring(self, field: sm.Item.Rarity, /) -> AnyEmoji:
        return getattr(self, f"tier_{field.name}_hollow")

    card_common: AnyEmoji = const.NULL_EMOJI
    card_rare: AnyEmoji = const.NULL_EMOJI
    card_epic: AnyEmoji = const.NULL_EMOJI
    card_legendary: AnyEmoji = const.NULL_EMOJI
    card_mythical: AnyEmoji = const.NULL_EMOJI

    def get_card[T](self, field: sm.Item.Rarity, /, default: T = None) -> AnyEmoji | T:
        if field <= sm.Item.Rarity.mythical:
            return getattr(self, "card_" + field.name)
        return default

    power_kit_common: AnyEmoji = const.NULL_EMOJI
    power_kit_rare: AnyEmoji = const.NULL_EMOJI
    stat_power: AnyEmoji = const.NULL_EMOJI

    stat_weight: AnyEmoji = const.NULL_EMOJI
    stat_hit_points: AnyEmoji = const.NULL_EMOJI
    stat_energy_capacity: AnyEmoji = const.NULL_EMOJI
    stat_energy_regeneration: AnyEmoji = const.NULL_EMOJI
    stat_heat_capacity: AnyEmoji = const.NULL_EMOJI
    stat_heat_cooling: AnyEmoji = const.NULL_EMOJI
    stat_physical_resistance: AnyEmoji = const.NULL_EMOJI
    stat_explosive_resistance: AnyEmoji = const.NULL_EMOJI
    stat_electric_resistance: AnyEmoji = const.NULL_EMOJI
    stat_bullets_capacity: AnyEmoji = const.NULL_EMOJI
    stat_rockets_capacity: AnyEmoji = const.NULL_EMOJI
    stat_walk: AnyEmoji = const.NULL_EMOJI
    stat_jump: AnyEmoji = const.NULL_EMOJI
    stat_physical_damage: AnyEmoji = const.NULL_EMOJI
    stat_physical_resistance_damage: AnyEmoji = const.NULL_EMOJI
    stat_electric_damage: AnyEmoji = const.NULL_EMOJI
    stat_energy_damage: AnyEmoji = const.NULL_EMOJI
    stat_energy_capacity_damage: AnyEmoji = const.NULL_EMOJI
    stat_regeneration_damage: AnyEmoji = const.NULL_EMOJI
    stat_electric_resistance_damage: AnyEmoji = const.NULL_EMOJI
    stat_explosive_damage: AnyEmoji = const.NULL_EMOJI
    stat_heat_damage: AnyEmoji = const.NULL_EMOJI
    stat_heat_capacity_damage: AnyEmoji = const.NULL_EMOJI
    stat_cooling_damage: AnyEmoji = const.NULL_EMOJI
    stat_explosive_resistance_damage: AnyEmoji = const.NULL_EMOJI
    stat_range: AnyEmoji = const.NULL_EMOJI
    stat_push: AnyEmoji = const.NULL_EMOJI
    stat_pull: AnyEmoji = const.NULL_EMOJI
    stat_recoil: AnyEmoji = const.NULL_EMOJI
    stat_advance: AnyEmoji = const.NULL_EMOJI
    stat_retreat: AnyEmoji = const.NULL_EMOJI
    stat_uses: AnyEmoji = const.NULL_EMOJI
    stat_backfire: AnyEmoji = const.NULL_EMOJI
    stat_repair: AnyEmoji = const.NULL_EMOJI
    stat_heat_generation: AnyEmoji = const.NULL_EMOJI
    stat_energy_cost: AnyEmoji = const.NULL_EMOJI
    stat_bullets_cost: AnyEmoji = const.NULL_EMOJI
    stat_rockets_cost: AnyEmoji = const.NULL_EMOJI
    stat_block_percentage: AnyEmoji = const.NULL_EMOJI

    def get_stat(self, field: sm.enums.ItemStat, /) -> AnyEmoji:
        return getattr(self, "stat_" + field.name)

    buff_energy_capacity: AnyEmoji = const.NULL_EMOJI
    buff_energy_regeneration: AnyEmoji = const.NULL_EMOJI
    buff_energy_damage: AnyEmoji = const.NULL_EMOJI
    buff_heat_capacity: AnyEmoji = const.NULL_EMOJI
    buff_heat_cooling: AnyEmoji = const.NULL_EMOJI
    buff_heat_damage: AnyEmoji = const.NULL_EMOJI
    buff_physical_damage: AnyEmoji = const.NULL_EMOJI
    buff_explosive_damage: AnyEmoji = const.NULL_EMOJI
    buff_electric_damage: AnyEmoji = const.NULL_EMOJI
    buff_physical_resistance: AnyEmoji = const.NULL_EMOJI
    buff_explosive_resistance: AnyEmoji = const.NULL_EMOJI
    buff_electric_resistance: AnyEmoji = const.NULL_EMOJI
    buff_total_hp: AnyEmoji = const.NULL_EMOJI
    buff_backfire_reduction: AnyEmoji = const.NULL_EMOJI
    buff_damage_vs_titans: AnyEmoji = const.NULL_EMOJI

    def get_buff(self, field: sm.enums.ArenaShopCategory, /) -> AnyEmoji:
        return getattr(self, "buff_" + field.name)

    ranks: abc.Sequence[AnyEmoji] = ()

    def get_rank[T](self, rank: int, /, default: T = None) -> AnyEmoji | T:
        if rank < len(self.ranks):
            return self.ranks[rank]
        return default

    currency_gold: AnyEmoji = const.NULL_EMOJI
    currency_tokens: AnyEmoji = const.NULL_EMOJI

    arena_position_empty: AnyEmoji = const.NULL_EMOJI
    arena_position_corner: AnyEmoji = const.NULL_EMOJI


@attrs.frozen
class Icons:
    item_slot_torso: AnyResource | None = None
    item_slot_legs: AnyResource | None = None
    item_slot_drone: AnyResource | None = None
    item_slot_side_weapon: AnyResource | None = None
    item_slot_top_weapon: AnyResource | None = None
    item_slot_charge: AnyResource | None = None
    item_slot_teleport: AnyResource | None = None
    item_slot_hook: AnyResource | None = None
    item_slot_shield: AnyResource | None = None
    item_slot_module: AnyResource | None = None
    item_slot_perk: AnyResource | None = None
    item_slot_kit: AnyResource | None = None

    mech_slot_right_side_weapon: AnyResource | None = None
    mech_slot_left_side_weapon: AnyResource | None = None
    mech_slot_right_top_weapon: AnyResource | None = None
    mech_slot_left_top_weapon: AnyResource | None = None

    def get_item_slot(self, field: sm.Item.Slot, /) -> AnyResource | None:
        icon: AnyResource | None = getattr(self, "item_slot_" + field.name)

        if icon is not None:
            return icon

        emoji = EMOJIS.get_item_slot(field)

        if not isinstance(emoji, CustomEmoji):
            return None

        return HttpResource.from_uri(
            f"{const.DISCORD_CDN}/emojis/{emoji.id}.webp{'?animated=true' if emoji.animated else ''}"
        )


class Colors:
    tier_common: Final = Color.from_hex("#B1B1B1")
    tier_rare: Final = Color.from_hex("#55ACEE")
    tier_epic: Final = Color.from_hex("#CC41CC")
    tier_legendary: Final = Color.from_hex("#E0A23C")
    tier_mythical: Final = Color.from_hex("#FE6333")
    tier_divine: Final = Color.from_hex("#FFFFFF")
    tier_perk: Final = Color.from_hex("#FFFF33")

    @classmethod
    def get_tier(cls, field: sm.Item.Rarity, /) -> Color:
        return getattr(cls, "tier_" + field.name)

    element_other: Final = Color.from_hex("#323232")
    element_physical: Final = Color.from_hex("#FFB800")
    element_explosive: Final = Color.from_hex("#B71010")
    element_electric: Final = Color.from_hex("#106ED8")
    element_combined: Final = Color.from_hex("#211D1D")

    @classmethod
    def get_element(cls, field: sm.Item.Element, /) -> Color:
        return getattr(cls, "element_" + field.name)

    error: Final = Color.from_hex("#FF0000")
    warning: Final = Color.from_hex("#FFBB00")
    info: Final = Color.from_hex("#0088FF")


@attrs.frozen
class Assets:
    frantic_gifs: abc.Sequence[str]


def load_assets() -> tuple[Emojis, Icons, Assets]:
    match read_and_parse_file(paths.ASSETS_TOML, type=abc.Mapping[str, Any]):
        case None, exc:
            _LOG.error("Failed to read %r:", paths.ASSETS_TOML, exc_info=exc)
            return Emojis(), Icons(), Assets(())

        case assets_data, None:
            pass

    sources: list[abc.Mapping[str, str]] = []

    emojis_overrides: abc.Mapping[str, str] | None = assets_data.get("emoji_overrides")

    if emojis_overrides is not None:
        sources.append(emojis_overrides)

    match read_and_parse_file(paths.EMOJIS_TOML, type=abc.Mapping[str, Any]):
        case None, FileNotFoundError():
            _LOG.warning("%s doesn't exist", paths.EMOJIS_TOML)
        case None, exc:
            _LOG.warning("Failed to read emoji cache:", exc_info=exc)
        case emoji_cache_data, None:
            sources.append(emoji_cache_data)

    emojis = CONVERTER.structure(chain_maps(sources), Emojis)
    assets = CONVERTER.structure(assets_data["misc"], Assets)
    icons = CONVERTER.structure(assets_data["icon_overrides"], Icons)

    return emojis, icons, assets


EMOJIS, ICONS, ASSETS = load_assets()
