import asyncio
import random
import aiohttp
import logging
from typing import List, Optional, Dict
from config import PROXY_LIST

logger = logging.getLogger(__name__)


class ProxyRotator:
    def __init__(self, proxy_list: List[str] = None):
        self.proxy_list = proxy_list or PROXY_LIST.copy()
        self.current_index = 0
        self.working_proxies = []
        self.failed_proxies = set()
        self.lock = asyncio.Lock()

    async def check_proxy(self, proxy: str, timeout: int = 10) -> bool:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                        'http://httpbin.org/ip',
                        proxy=proxy,
                        timeout=aiohttp.ClientTimeout(total=timeout)
                ) as response:
                    if response.status == 200:
                        data = await response.json()
                        logger.info(f"Прокси {proxy} работает. IP: {data.get('origin')}")
                        return True
        except Exception as e:
            logger.warning(f"Прокси {proxy} не работает: {e}")
            return False

        return False

    async def initialize_working_proxies(self):
        logger.info("Проверка прокси")

        tasks = []
        for proxy in self.proxy_list:
            task = asyncio.create_task(self.check_proxy(proxy))
            tasks.append((proxy, task))

        results = await asyncio.gather(*[task for _, task in tasks], return_exceptions=True)

        self.working_proxies = []
        for i, (proxy, _) in enumerate(tasks):
            if results[i] is True:
                self.working_proxies.append(proxy)

        if not self.working_proxies:
            logger.error("Ни один из прокси не работает")
        else:
            logger.info(f"Найдено {len(self.working_proxies)} работающих прокси")

    async def get_next_proxy(self) -> Optional[str]:
        async with self.lock:
            if not self.working_proxies:
                return None

            proxy = self.working_proxies[self.current_index]
            self.current_index = (self.current_index + 1) % len(self.working_proxies)
            return proxy

    async def get_random_proxy(self) -> Optional[str]:
        if not self.working_proxies:
            return None
        return random.choice(self.working_proxies)

    async def mark_proxy_failed(self, proxy: str):
        async with self.lock:
            if proxy in self.working_proxies:
                self.working_proxies.remove(proxy)
                self.failed_proxies.add(proxy)
                logger.warning(f"Прокси {proxy} помечен как неработающий")

    async def get_proxy_for_request(self) -> Optional[str]:
        for _ in range(3):
            proxy = await self.get_next_proxy()
            if proxy and await self.check_proxy(proxy, timeout=5):
                return proxy
            elif proxy:
                await self.mark_proxy_failed(proxy)

        return None
