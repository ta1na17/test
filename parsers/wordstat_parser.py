import asyncio
import logging
import json
import urllib.parse
from playwright.async_api import async_playwright
from typing import Dict, Optional, List
from utils.proxy_rotator import ProxyRotator
from utils.user_agent_rotator import UserAgentRotator
from config import REQUEST_DELAY, RETRY_ATTEMPTS, WORDSTAT_SESSION_ID

logger = logging.getLogger(__name__)


class WordStatParser:
    def __init__(self, proxy_rotator: ProxyRotator, ua_rotator: UserAgentRotator):
        self.proxy_rotator = proxy_rotator
        self.ua_rotator = ua_rotator
        self.session_id = WORDSTAT_SESSION_ID

    async def parse(self, query: str) -> Dict:
        logger.info(f"Начинаем парсинг для запроса: {query}")

        results = {}

        main_result = await self._fetch_wordstat_data(query)
        if main_result:
            results[query] = main_result

        additional_words = ["купить", "духи", "мерч"]
        for word in additional_words:
            extended_query = f"{query} {word}"
            extended_result = await self._fetch_wordstat_data(extended_query)
            if extended_result:
                results[extended_query] = {"popular": extended_result.get("popular", [])}

        logger.info(f"Обработано {len(results)} запросов")
        return results

    async def _fetch_wordstat_data(self, query: str, wait_seconds: int = 10) -> Optional[Dict]:
        if not self.session_id:
            logger.error("session_id отсутствует")
            return None

        for attempt in range(RETRY_ATTEMPTS):
            try:
                async with async_playwright() as p:
                    proxy = await self.proxy_rotator.get_random_proxy()
                    proxy_config = None
                    if proxy:
                        proxy_parts = proxy.replace('http://', '').split(':')
                        if len(proxy_parts) == 2:
                            proxy_config = {
                                "server": f"<http://{proxy_parts > [0]}:{proxy_parts[1]}"
                            }

                    user_agent = self.ua_rotator.get_random_agent()

                    browser = await p.chromium.launch(
                        headless=True,
                        proxy=proxy_config
                    )

                    context = await browser.new_context(
                        user_agent=user_agent,
                        viewport={'width': 1920, 'height': 1080}
                    )

                    await context.add_cookies([{
                        "name": "Session_id",
                        "value": self.session_id,
                        "domain": "wordstat.yandex.ru",
                        "path": "/",
                        "httpOnly": True,
                        "secure": True,
                        "sameSite": "Lax"
                    }])

                    page = await context.new_page()

                    json_response = None

                    async def handle_response(response):
                        nonlocal json_response
                        if "/wordstat/api/search" in response.url:
                            try:
                                json_response = await response.json()
                                logger.info(f"Ответ получен для '{query}'")
                            except Exception as e:
                                logger.warning(f"Ошибка декодирования JSON: {e}")

                    page.on("response", handle_response)

                    encoded_query = urllib.parse.quote(query)
                    url = f"https://wordstat.yandex.ru/?region=all&view=table&words={encoded_query}"

                    await page.goto("https://wordstat.yandex.ru/", timeout=60000)
                    await page.goto(url, timeout=60000)

                    await asyncio.sleep(wait_seconds)

                    await context.close()
                    await browser.close()

                    if json_response:
                        return self._process_wordstat_response(json_response)
                    else:
                        logger.warning(f"Попытка {attempt + 1} не удалась для '{query}'")
                        await asyncio.sleep(REQUEST_DELAY * (attempt + 1))

            except Exception as e:
                logger.error(f"Ошибка на попытке {attempt + 1}: {e}")
                await asyncio.sleep(REQUEST_DELAY * (attempt + 1))

        logger.error(f"Все попытки исчерпаны для '{query}'")
        return None

    def _process_wordstat_response(self, json_data: Dict) -> Dict:
        try:
            popular_data = json_data.get("table", {}).get("tableData", {}).get("popular", [])
            additional_data = json_data.get("graph", {}).get("images", {}).get("timeSeries", {}).get("preparedValues",
                                                                                                     {})

            return {
                "popular": popular_data,
                "additional": additional_data
            }
        except Exception as e:
            logger.error(f"Ошибка обработки ответа: {e}")
            return {"popular": [], "additional": {}}
