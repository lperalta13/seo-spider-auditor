import asyncio
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import aiohttp
import structlog

logger = structlog.get_logger(__name__)


class RobotsCache:
    def __init__(self, timeout_s: int = 10) -> None:
        self.timeout_s = timeout_s
        self._cache: dict[str, RobotFileParser] = {}

    async def is_allowed(self, url: str, user_agent: str) -> bool:
        parser = await self._get_parser(url)
        return parser.can_fetch(user_agent, url)

    async def _get_parser(self, url: str) -> RobotFileParser:
        parsed = urlparse(url)
        cache_key = parsed.netloc.lower()

        if cache_key not in self._cache:
            self._cache[cache_key] = await self._fetch_parser(parsed)

        return self._cache[cache_key]

    async def _fetch_parser(self, parsed_url) -> RobotFileParser:
        robots_url = f"{parsed_url.scheme}://{parsed_url.netloc}/robots.txt"
        parser = RobotFileParser()
        parser.set_url(robots_url)

        try:
            async with aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.timeout_s),
            ) as session:
                async with session.get(robots_url) as response:
                    if response.status >= 400:
                        parser.parse([])
                    else:
                        parser.parse((await response.text()).splitlines())
        except (aiohttp.ClientError, asyncio.TimeoutError) as exc:
            logger.warning("robots_fetch_failed", url=robots_url, error=str(exc))
            parser.parse([])

        logger.info("robots_cached", url=robots_url)
        return parser
