import pytest_asyncio
from aiohttp import web


@pytest_asyncio.fixture
async def aiohttp_server(unused_tcp_port_factory):
    runners: list[web.AppRunner] = []

    async def factory(app: web.Application) -> str:
        port = unused_tcp_port_factory()
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", port)
        await site.start()
        runners.append(runner)
        return f"http://127.0.0.1:{port}"

    yield factory

    for runner in runners:
        await runner.cleanup()
