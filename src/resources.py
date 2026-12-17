from pathlib import Path
from typing import Final, Self, final

import attrs
from yarl import URL

__all__ = ("AnyResource", "FileResource", "HttpResource", "from_uri")

type AnyResource = HttpResource | FileResource


def from_uri(uri: str, /) -> AnyResource:
    if uri.startswith(("https:", "http:")):
        return HttpResource.from_uri(uri)

    if uri.startswith("file:"):
        return FileResource.from_uri(uri)

    msg = f"Unknown protocol: {uri!r}"
    raise ValueError(msg)


@final
@attrs.frozen
class HttpResource:
    """Web resource from the `http(s)://` protocol."""

    url: Final[URL]

    @property
    def uri(self) -> str:
        return str(self.url)

    @classmethod
    def from_uri(cls, uri: str, /) -> Self:
        return cls(URL(uri))


@final
@attrs.frozen
class FileResource:
    """Local resource from the `file://` protocol."""

    path: Final[Path]

    @property
    def uri(self) -> str:
        return self.path.as_uri()

    @classmethod
    def from_uri(cls, uri: str, /) -> Self:
        return cls(Path.from_uri(uri))
