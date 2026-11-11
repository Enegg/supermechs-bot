import enum
import importlib.util
import os
import pkgutil
import reprlib
import traceback
from collections import ChainMap, abc
from threading import Lock
from typing import (
    Any,
    Final,
    Literal,
    NamedTuple,
    NotRequired,
    TypedDict,
    get_args as get_type_args,
)

import anyio
import anyio.to_thread
import cattrs
import msgspec
from monads.result import Err, Ok, Result

from discord.entities import AnyEmoji, CustomEmoji, UnicodeEmoji
from disnake import PartialEmoji
from disnake.utils import utcnow as utcnow

from app import paths
from app.typeshed import StrPath
from resources import AnyResource, from_uri

__all__ = (
    "CONVERTER",
    "as_binary_unit",
    "async_result",
    "atoi_bin",
    "chain_maps",
    "format_exception",
    "get_source_stats",
    "limited_repr",
    "normalize_traceback",
    "strip_cwd",
    "try_enum",
    "unset_to_default",
    "utcnow",
    "walk_extensions",
)

# https://en.wikipedia.org/wiki/Binary_prefix
type BinaryPrefix = Literal["", "Ki", "Mi", "Gi", "Ti", "Pi", "Ei", "Zi", "Yi"]
BINARY_PREFIXES: abc.Sequence[BinaryPrefix] = get_type_args(BinaryPrefix.__value__)
assert BINARY_PREFIXES

_repr_obj = reprlib.Repr()
_repr_obj.maxdict = 20
limited_repr = _repr_obj.repr
del _repr_obj


def as_binary_unit(b: int, /, prefix: BinaryPrefix = "") -> tuple[int, BinaryPrefix]:
    """Return a tuple representing the value in a binary prefixed unit.

    >>> as_binary_unit(256 * 1024)
    (256, "Ki")

    The optional `prefix` offsets the returned prefix by associated exponent.

    >>> as_binary_unit(256 * 1024, "Gi")
    (256, "Ti")
    """
    if b < 0:
        msg = "Cannot fold negative value"
        raise ValueError(msg)

    # 0.bit_length() - 1 < 0
    if b == 0:
        return 0, BINARY_PREFIXES[0]

    try:
        initial_exponent = BINARY_PREFIXES.index(prefix)
    except ValueError:
        msg = f"Unknown binary prefix: {prefix!r}"
        raise ValueError(msg) from None

    exponent = min(
        (b.bit_length() - 1) // 10,
        len(BINARY_PREFIXES) - 1 - initial_exponent,
    )
    b >>= 10 * exponent
    return b, BINARY_PREFIXES[initial_exponent + exponent]


def atoi_bin(value: str, /) -> int:
    """Parse a string to int, with respect to its binary prefix (Ki/Mi/…).

    >>> atoi_bin("10MiB")
    10485760
    """
    i = len(value)

    for n, char in enumerate(value):
        if not char.isdecimal():
            i = n
            break

    if unit := value[i : i + 2]:
        value = value[:i]
        try:
            exp = BINARY_PREFIXES.index(unit, 1)

        except ValueError:
            msg = f"Unknown prefix: {unit!r}"
            raise ValueError(msg) from None

    else:
        exp = 0

    return int(value) << (10 * exp)


def normalize_traceback(tb: traceback.TracebackException, /) -> None:
    """Normalize a `TracebackException`.

    This makes file paths relative to the cwd.
    """
    if hasattr(tb, "filename"):  # 'filename' is only present for SyntaxErrors
        tb.filename = strip_cwd(tb.filename)

    for frame_summary in tb.stack:
        if frame_summary.filename.startswith("<"):
            continue

        try:
            frame_summary.filename = strip_cwd(frame_summary.filename)

        except ValueError:
            continue

    if tb.exceptions:
        for child_tb in tb.exceptions:
            normalize_traceback(child_tb)


def format_exception(exc: BaseException, /) -> str:
    """Format an exception's traceback into a string."""
    tb = traceback.TracebackException.from_exception(exc, compact=True)
    normalize_traceback(tb)
    return "".join(tb.format())


def strip_cwd(path: StrPath, /) -> str:
    """Make path relative to the cwd. `{cwd}/pth` becomes `pth`.

    Raises
    ------
    ValueError
        Path is not within the cwd.
    """
    return os.path.relpath(path, paths.CWD)


def walk_extensions(root_module: str, *, package: str | None = None) -> abc.Iterator[str]:
    if (spec := importlib.util.find_spec(root_module, package=package)) is None:
        msg = f"Unable to find root module '{root_module}'"
        raise ImportError(msg, name=root_module)

    if (paths := spec.submodule_search_locations) is None:
        msg = f"Module '{root_module}' is not a package"
        raise ImportError(msg, name=root_module)

    for _, sub_name, _ in pkgutil.iter_modules(paths, f"{spec.name}."):
        yield sub_name


def chain_maps[KT, VT](maps: abc.Sequence[abc.Mapping[KT, VT]], /) -> abc.Mapping[KT, VT]:
    """Chain multiple mappings, akin to :class:`collections.ChainMap`."""
    if len(maps) == 0:
        return {}
    if len(maps) == 1:
        return maps[0]
    # ChainMap expects MutableMappings, but we only care about its immutable API
    return ChainMap(*maps)  # pyright: ignore[reportArgumentType]


def unset_to_default[T](v: T | msgspec.UnsetType, /, default: T = None) -> T:
    """Return `default` when `v` is :data:`msgspec.UNSET`, `v` otherwise."""
    return default if v is msgspec.UNSET else v


class SourceStats(NamedTuple):
    file_count: int = 0
    total_chars: int = 0
    total_lines: int = 0
    significant_lines: int = 0
    classes: int = 0
    functions: int = 0


async def get_source_stats(directory: StrPath = ".", /) -> SourceStats:
    """Get statistics about python source files within a directory."""
    total_lines = total_chars = significant_lines = classes = functions = 0
    write_lock = Lock()

    def runner(path: StrPath, /) -> None:
        nonlocal total_lines, total_chars, significant_lines, classes, functions
        file_lines = file_chars = file_sig_lines = file_classes = file_functions = 0

        with open(path, encoding="utf-8") as file:  # noqa: PTH123
            for line in file:
                file_chars += len(line)
                file_lines += 1

                stripped_line = line.lstrip()
                if not stripped_line:
                    continue
                if not stripped_line.startswith(("#", '"""')):
                    file_sig_lines += 1
                if stripped_line.startswith("class "):
                    file_classes += 1
                if stripped_line.startswith(("def ", "async def ")):
                    file_functions += 1

        with write_lock:
            total_lines += file_lines
            total_chars += file_chars
            significant_lines += file_sig_lines
            classes += file_classes
            functions += file_functions

    file_count = 0

    async with anyio.create_task_group() as tg:
        async for path in anyio.Path(directory).glob("**/*.py"):
            tg.start_soon(anyio.to_thread.run_sync, runner, path)
            file_count += 1

    return SourceStats(file_count, total_chars, total_lines, significant_lines, classes, functions)


def try_enum[E: enum.Enum](key: str, enum_type: type[E]) -> E | None:
    try:
        return enum_type[key]
    except KeyError:
        return None


async def async_result[T, E: BaseException](
    coro: abc.Awaitable[T], /, *excs: type[E]
) -> Result[T, E]:
    try:
        return Ok(await coro)

    except excs as err:
        return Err(err)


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
