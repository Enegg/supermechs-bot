import logging
import pathlib
from asyncio import AbstractEventLoop as AbstractEventLoop
from http import HTTPMethod as HTTPMethod, HTTPStatus as HTTPStatus
from typing import Any, Final, Self, cast as type_cast, overload

import aiohttp
import anyio
import anyio.to_thread
import attrs
import orjson
import yarl
from monads.result import Err, Ok, Result

from app.typeshed import AsyncFunc, StrPath
from app.utils import as_binary_unit
from resources import AnyResource, FileResource, HttpResource

_LOG = logging.getLogger("io")

session: Final[aiohttp.ClientSession]
"""Global HTTP session. Access via `from app import aio; aio.session`"""

type HttpReadError = aiohttp.ClientError | ResponseNotOk


async def amap[T, RetT](coro: AsyncFunc[[T], RetT], /, *args: T) -> list[RetT]:
    """Asynchronously map coroutine function over arguments."""
    out: list[RetT] = [type_cast("RetT", None)] * len(args)

    async def worker(index: int, arg: T) -> None:
        out[index] = await coro(arg)

    async with anyio.create_task_group() as tg:
        for i, arg in enumerate(args):
            tg.start_soon(worker, i, arg)

    return out


# fmt: off
@overload
async def gather[T1, T2](c1: AsyncFunc[[], T1], c2: AsyncFunc[[], T2], /) -> tuple[T1, T2]: ...
@overload
async def gather[T1, T2, T3](c1: AsyncFunc[[], T1], c2: AsyncFunc[[], T2], c3: AsyncFunc[[], T3], /) -> tuple[T1, T2, T3]: ...
@overload
async def gather[T1, T2, T3, T4](c1: AsyncFunc[[], T1], c2: AsyncFunc[[], T2], c3: AsyncFunc[[], T3], c4: AsyncFunc[[], T4], /) -> tuple[T1, T2, T3, T4]: ...
@overload
async def gather[T1, T2, T3, T4, Tn](c1: AsyncFunc[[], T1], c2: AsyncFunc[[], T2], c3: AsyncFunc[[], T3], c4: AsyncFunc[[], T4], /, *cs: AsyncFunc[[], Tn]) -> tuple[T1, T2, T3, T4, *tuple[Tn, ...]]: ...
# fmt: on
async def gather[T](*coros: AsyncFunc[[], T]) -> tuple[T, ...]:  # pyright: ignore[reportInconsistentOverload]
    out: list[T] = [type_cast("T", None)] * len(coros)

    async def worker(index: int, coro: AsyncFunc[[], T]) -> None:
        out[index] = await coro()

    async with anyio.create_task_group() as tg:
        for i, coro in enumerate(coros):
            tg.start_soon(worker, i, coro)

    return tuple(out)


def client_session(
    connector: aiohttp.BaseConnector | None = None, loop: AbstractEventLoop | None = None
) -> aiohttp.ClientSession:
    """Initialize application-scope :class:`~aiohttp.ClientSession`."""
    global session

    # see `aiohttp.payload.JsonPayload`
    # aiohttp wants dumps(Any) -> str, then encodes it
    @attrs.define
    class _MockStr:
        proxied_bytes: bytes

        def encode(self, encoding: str = "", errors: str = "") -> bytes:
            return self.proxied_bytes

    def _dumps(obj: object, /) -> Any:
        return _MockStr(orjson.dumps(obj))

    session = aiohttp.ClientSession(
        connector=connector,
        connector_owner=connector is None,
        loop=loop,
        timeout=aiohttp.ClientTimeout(total=30),
        json_serialize=_dumps,
    )
    return session


async def read_path(path: StrPath, /) -> Result[bytes, OSError]:
    path = pathlib.Path(path)
    _LOG.info("Open path=%s", path)

    try:
        return Ok(await anyio.to_thread.run_sync(path.read_bytes))

    except OSError as exc:
        return Err(exc)


def _log_request(url: yarl.URL, method: HTTPMethod) -> None:
    _LOG.info("Request method=%s url=%s", method, url)


def _log_response(response: aiohttp.ClientResponse, /) -> None:
    _LOG.log(
        logging.INFO if response.status == HTTPStatus.OK else logging.WARNING,
        "Response method=%s url=%s status=%d type=%s length=%s (%s%sB)",
        response.method,
        response.url,
        response.status,
        response.content_type,
        response.content_length,
        *as_binary_unit(response.content_length or 0),
    )


@attrs.define(auto_exc=True)
class ResponseNotOk(OSError):
    status: HTTPStatus

    @classmethod
    def from_response(cls, response: aiohttp.ClientResponse, /) -> Self:
        return cls(HTTPStatus(response.status))


async def read_http(url: yarl.URL, /) -> Result[bytes, HttpReadError]:
    _log_request(url, HTTPMethod.GET)

    async with session.get(url) as response:
        _log_response(response)

        if response.status != HTTPStatus.OK:
            return Err(ResponseNotOk.from_response(response))

        try:
            content = await response.content.read()

        except aiohttp.ClientError as exc:
            return Err(exc)

    return Ok(content)


async def read_resource(resource: AnyResource, /) -> Result[bytes, HttpReadError | OSError]:
    match resource:
        case FileResource():
            return await read_path(resource.path)

        case HttpResource():
            return await read_http(resource.url)
