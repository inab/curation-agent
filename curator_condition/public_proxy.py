"""Loopback SOCKS5 proxy for a Chromium instance with public-web-only egress."""
import asyncio
import ipaddress
import socket
import struct
from contextlib import asynccontextmanager, suppress


async def relay(reader, writer):
    while chunk := await reader.read(65536):
        writer.write(chunk)
        await writer.drain()


async def connect_public(host, port):
    if port not in (80, 443):
        raise ValueError("Unsupported destination port")
    addresses = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError("Destination must be public")
    for family, _, _, _, address in addresses:
        try:
            return await asyncio.open_connection(address[0], port, family=family)
        except OSError:
            continue
    raise ConnectionError("Destination unreachable")


async def tunnel(reader, writer):
    peer = None
    tasks = []
    try:
        version, count = await reader.readexactly(2)
        methods = await reader.readexactly(count)
        if version != 5 or 0 not in methods:
            return
        writer.write(b"\x05\x00")
        await writer.drain()
        version, command, _, kind = await reader.readexactly(4)
        if version != 5 or command != 1:
            return
        if kind == 3:
            size = (await reader.readexactly(1))[0]
            host = (await reader.readexactly(size)).decode("ascii")
        elif kind in (1, 4):
            host = str(ipaddress.ip_address(await reader.readexactly(4 if kind == 1 else 16)))
        else:
            return
        port, = struct.unpack("!H", await reader.readexactly(2))
        upstream, peer = await asyncio.wait_for(connect_public(host, port), timeout=12)
        writer.write(b"\x05\x00\x00\x01" + bytes(6))
        await writer.drain()
        tasks = [asyncio.create_task(relay(reader, peer)), asyncio.create_task(relay(upstream, writer))]
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except (OSError, ValueError, asyncio.IncompleteReadError, asyncio.TimeoutError):
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for stream in (writer, peer):
            if stream:
                stream.close()
                with suppress(OSError):
                    await stream.wait_closed()


@asynccontextmanager
async def public_proxy():
    server = await asyncio.start_server(tunnel, "127.0.0.1", 0)
    async with server:
        port = server.sockets[0].getsockname()[1]
        yield f"socks5://127.0.0.1:{port}"
