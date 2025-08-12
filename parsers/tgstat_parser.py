import aiohttp
import asyncio
import logging
from bs4 import BeautifulSoup
from typing import List, Dict, Optional
from utils.proxy_rotator import ProxyRotator
from utils.user_agent_rotator import UserAgentRotator
from config import REQUEST_DELAY, RETRY_ATTEMPTS

logger = logging.getLogger(__name__)


class TGStatParser:
    def __init__(self, proxy_rotator: ProxyRotator, ua_rotator: UserAgentRotator):
        self.proxy_rotator = proxy_rotator
        self.ua_rotator = ua_rotator
        self.base_url = "https://tgstat.ru/channels/global-search"

    async def parse(self, query: str) -> List[Dict]:
        logger.info(f"Начинаем парсинг для запроса: {query}")

        for attempt in range(RETRY_ATTEMPTS):
            try:
                html = await self._fetch_html(query)
                if html:
                    results = self._parse_html(html)
                    logger.info(f"Найдено {len(results)} каналов")
                    return results
                else:
                    logger.warning(f"Попытка {attempt + 1} не удалась")
                    await asyncio.sleep(REQUEST_DELAY * (attempt + 1))
            except Exception as e:
                logger.error(f" Ошибка на попытке {attempt + 1}: {e}")
                await asyncio.sleep(REQUEST_DELAY * (attempt + 1))

        logger.error(f" Ошибка запроса {query}'")
        return []

    async def _fetch_html(self, query: str) -> Optional[str]:
        """Получить HTML страницу с результатами поиска"""
        proxy = await self.proxy_rotator.get_random_proxy()
        user_agent = self.ua_rotator.get_random_agent()

        headers = {
            'User-Agent': user_agent,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
            'Accept-Language': 'ru,en-US;q=0.7,en;q=0.3',
            'Accept-Encoding': 'gzip, deflate, br',
            'Content-Type': 'application/x-www-form-urlencoded',
            'Origin': 'https://tgstat.ru',
            'Referer': 'https://tgstat.ru/channels',
        }

        data = {'query': query}

        timeout = aiohttp.ClientTimeout(total=30)
        connector = aiohttp.TCPConnector(ssl=False)

        try:
            async with aiohttp.ClientSession(
                    headers=headers,
                    timeout=timeout,
                    connector=connector
            ) as session:
                async with session.post(
                        self.base_url,
                        data=data,
                        proxy=proxy
                ) as response:
                    if response.status == 200:
                        return await response.text()
                    elif response.status == 403:
                        logger.warning(f"Ошибка в прокси {proxy}")
                        if proxy:
                            await self.proxy_rotator.mark_proxy_failed(proxy)
                        return None
                    else:
                        logger.warning(f" {response.status}")
                        return None
        except Exception as e:
            logger.error(f"Ошибка запроса {e}")
            if proxy:
                await self.proxy_rotator.mark_proxy_failed(proxy)
            return None

    def _parse_html(self, html: str) -> List[Dict]:
        soup = BeautifulSoup(html, "html.parser")
        channels = soup.find_all("div", class_="media-body")

        results = []
        for channel in channels:
            try:
                link_tag = channel.find("a")
                if link_tag and "href" in link_tag.attrs:
                    link = link_tag["href"]

                    if link.startswith("https//tgstat.ru"):
                        link = "https://tgstat.ru" + link[len("https//tgstat.ru"):]
                    elif not link.startswith("https://"):
                        link = "https://tgstat.ru" + link
                else:
                    link = None

                title_tag = channel.find("h5")
                title = title_tag.text.strip() if title_tag else None

                subscribers_tag = channel.find("b")
                subscribers = subscribers_tag.text.strip() if subscribers_tag else None

                if title:
                    results.append({
                        "title": title,
                        "link": link,
                        "subscribers": subscribers
                    })
            except Exception as e:
                logger.warning(f"Ошибка парсинга {e}")
                continue

        return results
