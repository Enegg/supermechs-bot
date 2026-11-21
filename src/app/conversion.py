from typing import Any, Final, NotRequired
from typing_extensions import TypedDict

import cattrs

from discord.entities import AnyEmoji, CustomEmoji, UnicodeEmoji
from disnake import PartialEmoji

from resources import AnyResource, from_uri

CONVERTER: Final = cattrs.Converter()


def _structure_resource(value: Any, cls: type) -> AnyResource:
    assert isinstance(value, str)
    return from_uri(value)


CONVERTER.register_structure_hook_func(lambda x: x is AnyResource, _structure_resource)


class EmojiDict(TypedDict, closed=True):
    name: str
    id: NotRequired[int | None]
    animated: NotRequired[bool]


def structure_emoji(dto: str | EmojiDict, /) -> AnyEmoji:
    if isinstance(dto, str):
        partial_emoji = PartialEmoji.from_str(dto)

        if partial_emoji.id is None:
            return UnicodeEmoji(partial_emoji.name)
        return CustomEmoji(
            id=partial_emoji.id, name=partial_emoji.name, animated=partial_emoji.animated
        )

    assert isinstance(dto, dict)

    assert "name" in dto
    assert type(dto["name"]) is str

    if (id_ := dto.get("id")) is not None:
        assert type(id_) is int
        animated = dto.get("animated", False)
        assert type(animated) is bool
        return CustomEmoji(id=id_, name=dto["name"], animated=animated)

    return UnicodeEmoji(dto["name"])


def _structure_emoji(value: Any, cls: type) -> AnyEmoji:
    return structure_emoji(value)


CONVERTER.register_structure_hook_func(lambda x: x is AnyEmoji, _structure_emoji)


del _structure_resource
