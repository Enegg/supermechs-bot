from collections import abc

import attrs

from app.utils import limited_repr
from resources import HttpResource

import supermechs.all as sm

# ------------------------------------------- item packs -------------------------------------------
type ItemMapping = abc.Mapping[sm.Item.Id, sm.Item]


@attrs.frozen(kw_only=True)
class ItemPack:
    """Mapping-like container of items."""

    reloaded_items: ItemMapping = attrs.field(factory=dict, repr=limited_repr)
    legacy_items: ItemMapping = attrs.field(factory=dict, repr=limited_repr)
    hidden_items: ItemMapping = attrs.field(factory=dict, repr=limited_repr)


type SpriteKey = tuple[sm.Item.Id, sm.Item.Rarity]
type SpritePack = abc.Mapping[SpriteKey, HttpResource]
