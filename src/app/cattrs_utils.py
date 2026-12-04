from typing import Any, Final, NewType, NotRequired
from typing_extensions import TypedDict

import cattrs

from discord import AnyEmoji, CustomEmoji, UnicodeEmoji
from disnake import PartialEmoji

from app.utils import atoi_bin
from resources import AnyResource, from_uri

ByteSize = NewType("ByteSize", int)

CONVERTER: Final = cattrs.Converter()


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


def _structure_resource(value: Any, cls: type) -> AnyResource:
    assert type(value) is str
    return from_uri(value)


CONVERTER.register_structure_hook_func(lambda x: x is AnyResource, _structure_resource)


def _structure_emoji(value: Any, cls: type) -> AnyEmoji:
    return structure_emoji(value)


CONVERTER.register_structure_hook_func(lambda x: x is AnyEmoji, _structure_emoji)


@CONVERTER.register_structure_hook
def _structure_binary_int(value: Any, _: object) -> ByteSize:
    try:
        return ByteSize(int(value))

    except (ValueError, TypeError):
        pass

    if not isinstance(value, str):
        msg = f"Invalid type: {value!r}"
        raise TypeError(msg) from None

    return ByteSize(atoi_bin(value))


del _structure_resource, _structure_binary_int
