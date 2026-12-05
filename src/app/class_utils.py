import reprlib
from collections import ChainMap, abc

import msgspec

_repr_obj = reprlib.Repr()
_repr_obj.maxdict = 20
limited_repr = _repr_obj.repr


def chain_maps[KT, VT](maps: abc.Sequence[abc.Mapping[KT, VT]], /) -> abc.Mapping[KT, VT]:
    if len(maps) == 0:
        return {}
    if len(maps) == 1:
        return maps[0]
    # ChainMap expects MutableMappings, but we only care about its immutable API
    return ChainMap(*maps)  # pyright: ignore[reportArgumentType]


def unset_to_default[T](v: T | msgspec.UnsetType, /, default: T = None) -> T:
    """Return `default` for `msgspec.UNSET`, `v` otherwise."""
    return default if v is msgspec.UNSET else v
