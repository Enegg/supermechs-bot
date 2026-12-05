import datetime as dt
import logging
from collections import abc
from typing import NamedTuple

import msgspec
from monads.result import Err, Ok

from app import aio
from app.dto.gfx_v3 import GfxPackDto
from app.dto.pack_v3 import (
    ItemDto,
    ItemPackDto,
    LiteralElement,
    LiteralSlot,
    LiteralSubtype,
    LiteralTier,
)
from app.models.item_pack import ItemPack
from app.models.sprite_pack import SpritePack
from resources import AnyResource, HttpResource

from . import gfx, packs

import supermechs.all as sm

_LOG = logging.getLogger("managers")


def safe_decode[T](data: abc.Buffer | str, /, *, type: type[T]) -> T | None:
    try:
        return msgspec.json.decode(data, type=type)

    except msgspec.DecodeError as exc:
        _LOG.error("Could not decode %s:", type.__name__, exc_info=exc)
        return None


type ItemMapping = abc.Mapping[sm.Item.Id, sm.Item]
type SpriteCollection = abc.Sequence[SpriteData]


class SpriteData(NamedTuple):
    item_id: sm.Item.Id
    image: str
    tier: sm.Item.Rarity
    reloaded: bool


LITERAL_SLOT_TO_ENUM: abc.Mapping[LiteralSlot, sm.Item.Slot] = {
    "TORSO": sm.Item.Slot.torso,
    "LEGS": sm.Item.Slot.legs,
    "DRONE": sm.Item.Slot.drone,
    "SIDE_WEAPON": sm.Item.Slot.side_weapon,
    "TOP_WEAPON": sm.Item.Slot.top_weapon,
    "CHARGE_ENGINE": sm.Item.Slot.charge,
    "CHARGE": sm.Item.Slot.charge,
    "TELEPORTER": sm.Item.Slot.teleport,
    "GRAPPLING_HOOK": sm.Item.Slot.hook,
    "HOOK": sm.Item.Slot.hook,
    "SHIELD": sm.Item.Slot.shield,
    "MODULE": sm.Item.Slot.module,
    "PERK": sm.Item.Slot.perk,
    "KIT": sm.Item.Slot.kit,
}
LITERAL_ELEMENT_TO_ENUM: abc.Mapping[LiteralElement, sm.Item.Element] = {
    "OTHER": sm.Item.Element.other,
    "PHYSICAL": sm.Item.Element.physical,
    "EXPLOSIVE": sm.Item.Element.explosive,
    "ELECTRIC": sm.Item.Element.electric,
    "COMBINED": sm.Item.Element.combined,
}
LITERAL_SUBTYPE_TO_ENUM: abc.Mapping[LiteralSubtype | msgspec.UnsetType, sm.Item.Subtype] = {
    "POWER_KIT": sm.Item.Subtype.power_kit,
    "COLOR_KIT": sm.Item.Subtype.color_kit,
    "TRANSFORM_RELIC": sm.Item.Subtype.transform_relic,
    "ASCENSION_RELIC": sm.Item.Subtype.ascension_relic,
    "TORSO_PERK": sm.Item.Subtype.torso_perk,
    "GIANT_PERK": sm.Item.Subtype.giant_perk,
    "TINY_PERK": sm.Item.Subtype.tiny_perk,
    "HAT_PERK": sm.Item.Subtype.hat_perk,
    "SHOTS_PERK": sm.Item.Subtype.shot_perk,
    "MELEE_WEAPON": sm.Item.Subtype.none,
    msgspec.UNSET: sm.Item.Subtype.none,
}
LITERAL_TIER_TO_ENUM: abc.Mapping[LiteralTier, sm.Item.Rarity] = {
    "COMMON": sm.Item.Rarity.common,
    "RARE": sm.Item.Rarity.rare,
    "EPIC": sm.Item.Rarity.epic,
    "LEGENDARY": sm.Item.Rarity.legendary,
    "MYTHICAL": sm.Item.Rarity.mythical,
    "DIVINE": sm.Item.Rarity.divine,
    "PERK": sm.Item.Rarity.perk,
}


class ItemGroups(NamedTuple):
    reloaded: ItemMapping
    legacy: ItemMapping
    hidden: ItemMapping
    images: SpriteCollection


def collect_items(item_dtos: abc.Sequence[ItemDto], /) -> ItemGroups:
    reloaded_items: ItemMapping = {}
    legacy_items: ItemMapping = {}
    hidden_items: ItemMapping = {}
    all_images: SpriteCollection = []

    for item_dto in item_dtos:
        stages: list[sm.Item.Stage] = []
        id = sm.Item.Id(item_dto.id)

        for stage_dto in item_dto.stages:
            tier = LITERAL_TIER_TO_ENUM[stage_dto.tier]
            all_images.append(SpriteData(id, stage_dto.image, tier, item_dto.reloaded))

            levels = [
                sm.Item.Stage.Level(
                    level=level_dto.display_level,
                    power_required=level_dto.min_power_to_have,
                    power_contribution=level_dto.power_contribution,
                    stats=sm.ItemStats(
                        weight=level_dto.stats.weight,
                        hit_points=level_dto.stats.hit_points,
                        energy_capacity=level_dto.stats.energy_capacity,
                        energy_regeneration=level_dto.stats.energy_regeneration,
                        heat_capacity=level_dto.stats.heat_capacity,
                        heat_cooling=level_dto.stats.heat_cooling,
                        physical_resistance=level_dto.stats.physical_resistance,
                        explosive_resistance=level_dto.stats.explosive_resistance,
                        electric_resistance=level_dto.stats.electric_resistance,
                        bullets_capacity=level_dto.stats.bullets_capacity,
                        rockets_capacity=level_dto.stats.rockets_capacity,
                        walk=level_dto.stats.walk,
                        jump=level_dto.stats.jump,
                        physical_damage_min=level_dto.stats.physical_damage[0],
                        physical_damage_max=level_dto.stats.physical_damage[1],
                        physical_resistance_damage=level_dto.stats.physical_resistance_damage,
                        electric_damage_min=level_dto.stats.electric_damage[0],
                        electric_damage_max=level_dto.stats.electric_damage[1],
                        energy_damage=level_dto.stats.energy_damage,
                        energy_capacity_damage=level_dto.stats.energy_capacity_damage,
                        regeneration_damage=level_dto.stats.energy_regeneration_damage,
                        electric_resistance_damage=level_dto.stats.electric_resistance_damage,
                        explosive_damage_min=level_dto.stats.explosive_damage[0],
                        explosive_damage_max=level_dto.stats.explosive_damage[1],
                        heat_damage=level_dto.stats.heat_damage,
                        heat_capacity_damage=level_dto.stats.heat_capacity_damage,
                        cooling_damage=level_dto.stats.heat_cooling_damage,
                        explosive_resistance_damage=level_dto.stats.explosive_resistance_damage,
                        range_min=level_dto.stats.range[0],
                        range_max=level_dto.stats.range[1],
                        push=level_dto.stats.push,
                        pull=level_dto.stats.pull,
                        recoil=level_dto.stats.recoil,
                        advance=level_dto.stats.advance,
                        retreat=level_dto.stats.retreat,
                        uses=level_dto.stats.uses,
                        backfire=level_dto.stats.backfire,
                        repair=level_dto.stats.repair,
                        heat_generation=level_dto.stats.heat_generation,
                        energy_cost=level_dto.stats.energy_cost,
                        bullets_cost=level_dto.stats.bullets_cost,
                        rockets_cost=level_dto.stats.rockets_cost,
                        hit_points_per_block=level_dto.stats.hp_per_block,
                        heat_per_block=level_dto.stats.heat_per_block,
                        energy_per_block=level_dto.stats.energy_per_block,
                        block_percentage=level_dto.stats.absorb_ratio,
                    ),
                    upgrade_gold_cost=level_dto.upgrade_gold_cost,
                )
                for level_dto in stage_dto.levels
            ]
            if not levels:
                levels.append(sm.Item.Stage.Level(level=1))

            stages.append(
                sm.Item.Stage(
                    tier=tier,
                    levels=tuple(levels),
                    evolution_gold_cost=stage_dto.evolution_gold_cost,
                    ascension_gold_cost=stage_dto.ascension_gold_cost,
                )
            )

        if not stages:
            stages.append(sm.Item.Stage(tier=sm.Item.Rarity.common, levels=[sm.Item.Stage.Level()]))

        item = sm.Item(
            id=id,
            name=item_dto.name,
            slot_id=LITERAL_SLOT_TO_ENUM[item_dto.slot_id],
            element=LITERAL_ELEMENT_TO_ENUM[item_dto.element],
            subtype=LITERAL_SUBTYPE_TO_ENUM[item_dto.subtype],
            stages=tuple(stages),
            release_date=(
                dt.datetime.fromtimestamp(item_dto.released_at, tz=dt.UTC)
                if item_dto.released_at
                else None
            ),
        )

        if item_dto.hidden:
            hidden_items[item.id] = item
        elif item_dto.reloaded:
            reloaded_items[item.id] = item
        else:
            legacy_items[item.id] = item

    return ItemGroups(
        reloaded=reloaded_items, legacy=legacy_items, hidden=hidden_items, images=all_images
    )


async def load_datapack(item_pack_uri: AnyResource, gfx_pack_uri: AnyResource | None, /) -> None:
    match await aio.read_resource(item_pack_uri):
        case Err(exc):
            _LOG.error(f"Could not read {item_pack_uri.uri}:", exc_info=exc)
            return

        case Ok(data):
            dto = safe_decode(data, type=ItemPackDto)

    if dto is None:
        return

    item_groups = collect_items(dto.items)
    item_pack = ItemPack(
        reloaded_items=item_groups.reloaded,
        legacy_items=item_groups.legacy,
        hidden_items=item_groups.hidden,
    )
    packs.store_item_pack(item_pack)

    if gfx_pack_uri is None:
        _LOG.warning(f"{gfx_pack_uri=}, graphics pack not configured")
        return

    match await aio.read_resource(gfx_pack_uri):
        case Err(exc):
            _LOG.error(f"Could not read {gfx_pack_uri.uri}:", exc_info=exc)
            return

        case Ok(gfx_data):
            gfx_dto = safe_decode(gfx_data, type=GfxPackDto)

    if gfx_dto is None:
        return

    image_resources: SpritePack = {}
    sprite_table = {(sprite.gfx, sprite.reloaded): sprite for sprite in gfx_dto.sprites}

    for image_data in item_groups.images:
        sprite_dto = sprite_table.get((image_data.image, image_data.reloaded))

        if sprite_dto is None:
            continue

        image_resources[image_data.item_id, image_data.tier] = HttpResource.from_uri(
            sprite_dto.image.replace("%url%", gfx_dto.base_url)
        )

    gfx.set_sprite_pack(image_resources)
