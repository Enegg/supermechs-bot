import enum
import pathlib
from typing import Any, Final, NotRequired
from typing_extensions import TypedDict

import cattrs
import msgspec
import rtoml

from discord.entities import AnyEmoji, CustomEmoji, UnicodeEmoji
from disnake import PartialEmoji

from app.typeshed import ResultTuple, StrPath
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


del _structure_resource, _structure_emoji


def unset_to_default[T](v: T | msgspec.UnsetType, /, default: T = None) -> T:
    """Return `default` when `v` is :data:`msgspec.UNSET`, `v` otherwise."""
    return default if v is msgspec.UNSET else v


def try_enum[E: enum.Enum](member_name: str, enum_type: type[E]) -> E | None:
    try:
        return enum_type[member_name]
    except KeyError:
        return None


def read_and_parse_file[T](
    path: StrPath, /, *, type: type[T]
) -> ResultTuple[T, OSError | rtoml.TomlParsingError | msgspec.DecodeError]:
    path = pathlib.Path(path)

    match path.suffix:
        case ".toml":
            try:
                toml_text = path.read_text(encoding="utf-8")
            except OSError as exc:
                return None, exc

            try:
                toml_dict = rtoml.loads(toml_text)
            except rtoml.TomlParsingError as exc:
                return None, exc

            try:
                obj = msgspec.convert(toml_dict, type=type)
            except msgspec.DecodeError as exc:
                return None, exc

            return obj, None

        case ".json":
            try:
                json_bytes = path.read_bytes()
            except OSError as exc:
                return None, exc

            try:
                obj = msgspec.json.decode(json_bytes, type=type)
            except msgspec.DecodeError as exc:
                return None, exc

            return obj, None

        case unknown:
            return None, OSError(f"Unknown file type: {unknown!r}")
