import logging
from collections import abc
from typing import TYPE_CHECKING, assert_type as assert_static_type

import disnake
from disnake.ext import commands

if TYPE_CHECKING:
    import _typeshed

__all__ = (
    "AsyncFunc",
    "Bot",
    "CommandInteraction",
    "ConvertibleToFloat",
    "ConvertibleToInt",
    "Factory",
    "Interaction",
    "MessageInteraction",
    "ModalInteraction",
    "StrPath",
    "SupportsGe",
    "SupportsGt",
    "SupportsLe",
    "SupportsLt",
    "assert_static_type",
)

type Factory[RetT] = abc.Callable[[], RetT]
"""0-argument callable returning an object of given type."""
type StrPath = _typeshed.StrPath
"""Path-like or a string representing a path."""
type AsyncFunc[**P, RetT] = abc.Callable[P, abc.Awaitable[RetT]]
"""Function yielding an awaitable."""

type ConvertibleToInt = _typeshed.ConvertibleToInt
"""Value acceptable as an argument to `int()`."""
type ConvertibleToFloat = _typeshed.ConvertibleToFloat
"""Value acceptable as an argument to `float()`."""

type SupportsLt[T] = _typeshed.SupportsDunderLT[T]
"""Type implementing `__lt__`."""
type SupportsGt[T] = _typeshed.SupportsDunderGT[T]
"""Type implementing `__gt__`."""
type SupportsLe[T] = _typeshed.SupportsDunderLE[T]
"""Type implementing `__le__`."""
type SupportsGe[T] = _typeshed.SupportsDunderGE[T]
"""Type implementing `__ge__`."""

type LogFilterType = logging.Filter | abc.Callable[[logging.LogRecord], logging.LogRecord | bool]
"""Type of an object acceptable as a Filter."""

type Bot = commands.InteractionBot
type Interaction = disnake.Interaction[Bot]
type CommandInteraction = disnake.CommandInteraction[Bot]
type MessageInteraction = disnake.MessageInteraction[Bot]
type ModalInteraction = disnake.ModalInteraction[Bot]
