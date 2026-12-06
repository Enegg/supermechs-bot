import attrs

from supermechs.enums import ArenaShopCategory

__all__ = ("ArenaShop",)


@attrs.define(kw_only=True)
class ArenaShop[T]:
    Category = ArenaShopCategory

    energy_capacity: T
    energy_regeneration: T
    energy_damage: T
    heat_capacity: T
    heat_cooling: T
    heat_damage: T
    physical_damage: T
    explosive_damage: T
    electric_damage: T
    physical_resistance: T
    explosive_resistance: T
    electric_resistance: T
    fuel_capacity: T
    fuel_regeneration: T
    total_hp: T
    damage_vs_titans: T
    backfire_reduction: T

    def __getitem__(self, category: ArenaShopCategory, /) -> T:
        return getattr(self, category.name)
