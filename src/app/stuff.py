import enum
from collections import abc
from difflib import SequenceMatcher
from typing import NamedTuple

import discord.markdown as md
from disnake import ApplicationCommandInteraction

from app import structs
from app.core.state import State
from app.typeshed import Interaction
from resources import HttpResource

import supermechs.all as sm


def get_command_mention(name: structs.CommandName, /, inter: Interaction, state: State) -> str:
    # CommandInteraction carries enough data to reliably create a command mention
    if isinstance(inter, ApplicationCommandInteraction):
        return md.command_mention(inter.data)

    # other interaction types (Message, Modal) do not provide enough info to reliably lookup
    # the exact command that has initially sent a message. Therefore, we just try to lookup
    # a global command first, then try looking for a guild-specific one.
    if (mention := state.global_command_mentions.get(name)) is not None:
        return mention

    if inter.guild_id is not None:
        mention = state.guild_command_mentions.get(
            structs.AppCommandIndex(name=name, guild_id=inter.guild_id)
        )

        if mention is not None:
            return mention

    return f"/{name}"


def get_image_url(key: structs.SpriteKey, /, sprite_pack: structs.SpritePack) -> str | None:
    resource = sprite_pack.images.get(key)

    if isinstance(resource, HttpResource):
        return resource.uri

    return None


def filter_items(
    items: abc.Mapping[sm.Item.Id, sm.Item],
    /,
    slot: str | None = None,
    element: str | None = None,
    rarity: str | None = None,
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

    if not filters:
        yield from items.values()
        return

    for item in items.values():
        if all(f(item) for f in filters):
            yield item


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


def get_ratio(name: str, matcher: SequenceMatcher[str], cutoff: float = 0.3) -> float:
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
