import aiohttp
import asyncio
import logging
import json
from urllib.parse import quote
from datetime import datetime, timedelta
from typing import Dict, Optional
from utils.proxy_rotator import ProxyRotator
from utils.user_agent_rotator import UserAgentRotator
from config import REQUEST_DELAY, RETRY_ATTEMPTS

logger = logging.getLogger(__name__)


class MPStatParser:
    def __init__(self, proxy_rotator: ProxyRotator, ua_rotator: UserAgentRotator):
        self.proxy_rotator = proxy_rotator
        self.ua_rotator = ua_rotator
        self.cookies_file = 'mpstats.json'

    def _load_cookies(self) -> Dict:
        try:
            with open(self.cookies_file, 'r') as file:
                data = json.load(file)
                return {cookie['name']: cookie['value'] for cookie in data['cookies']}
        except Exception as e:
            logger.error(f"Ошибка загрузки cookies: {e}")
            return {}

    def _get_dates(self, period: str = "month"):
        today = datetime.today()
        if period == "month":
            first_day_last_month = today.replace(day=1) - timedelta(days=1)
            date_from = first_day_last_month.replace(day=1)
            date_to = today
        elif period == "year":
            date_from = today - timedelta(days=365)
            date_to = today
        else:
            date_from = today - timedelta(days=30)
            date_to = today

        return date_from.strftime('%Y-%m-%d'), date_to.strftime('%Y-%m-%d')

    def _get_image_url(self, sku: int) -> str:
        vol = sku // 100000
        part = sku // 1000

        host_map = {
            (0, 143): "https://basket-01.wb.ru",
            (144, 287): "https://basket-02.wb.ru",
            (288, 431): "https://basket-03.wb.ru",
            (432, 719): "https://basket-04.wb.ru",
            (720, 1007): "https://basket-05.wb.ru",
            (1008, 1061): "https://basket-06.wb.ru",
            (1062, 1115): "https://basket-07.wb.ru",
            (1116, 1169): "https://basket-08.wb.ru",
            (1170, 1313): "https://basket-09.wb.ru",
            (1314, 1601): "https://basket-10.wb.ru",
            (1602, 1655): "https://basket-11.wb.ru",
            (1656, 1919): "https://basket-12.wb.ru",
            (1920, 2045): "https://basket-13.wb.ru"
        }

        host = "https://basket-14.wb.ru"
        for (min_vol, max_vol), host_url in host_map.items():
            if min_vol <= vol <= max_vol:
                host = host_url
                break

        return f"{host}/vol{vol}/part{part}/{sku}/images/big/1.webp"

    async def parse(self, query: str, period: str = "month") -> Optional[Dict]:
        logger.info(f"Начинаем парсинг для запроса: {query} ({period})")

        for attempt in range(RETRY_ATTEMPTS):
            try:
                result = await self._perform_query(query, period)
                if result:
                    logger.info(f"{period} найдено {len(result.get('top_10_items', []))} товаров")
                    return result
                else:
                    logger.warning(f"Попытка {attempt + 1} не удалась")
                    await asyncio.sleep(REQUEST_DELAY * (attempt + 1))
            except Exception as e:
                logger.error(f"Ошибка на попытке {attempt + 1}: {e}")
                await asyncio.sleep(REQUEST_DELAY * (attempt + 1))

        logger.error(f"Все попытки исчерпаны для '{query}' ({period})")
        return None

    async def _perform_query(self, query: str, period: str) -> Optional[Dict]:
        encoded_query = quote(query)
        date_from, date_to = self._get_dates(period)
        cookies = self._load_cookies()

        if not cookies:
            logger.error("проверить cookies")
            return None

        proxy = await self.proxy_rotator.get_random_proxy()
        user_agent = self.ua_rotator.get_random_agent()

        headers = {
            "Accept": "application/json, text/plain, */*",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Accept-Language": "ru,ru-RU;q=0.9",
            "Content-Type": "application/json",
            "Origin": "https://mpstats.io",
            "Referer": "https://mpstats.io/",
            "User-Agent": user_agent,
        }

        url_1 = f"https://mpstats.io/api/public/data/pages/wb/bysearch?query={encoded_query}"

        timeout = aiohttp.ClientTimeout(total=30)

        try:
            async with aiohttp.ClientSession(
                    headers=headers,
                    timeout=timeout,
                    cookies=cookies
            ) as session:
                async with session.get(url_1, proxy=proxy) as response_1:
                    if response_1.status != 200:
                        logger.error(f"Первый запрос вернул {response_1.status}")
                        return None

                    data_1 = await response_1.json()
                    tpl_value = data_1.get("tpls", "")

                    if not tpl_value:
                        logger.error("Не получен tpl из первого запроса")
                        return None

                    url_2 = f"https://mpstats.io/api/wb/get/search?d1={date_from}&d2={date_to}&path={encoded_query}"

                    payload = {
                        "startRow": 0,
                        "endRow": 3000,
                        "rowGroupCols": [],
                        "pivotCols": [],
                        "pivotMode": False,
                        "sortModel": [{"sort": "desc", "colId": "sales"}],
                        "tpl": tpl_value,
                        "valueCols": []
                    }

                    async with session.post(url_2, json=payload, proxy=proxy) as response_2:
                        if response_2.status != 200:
                            logger.error(f"Второй запрос вернул {response_2.status}")
                            return None

                        data_2 = await response_2.json()
                        return self._process_response(data_2)

        except Exception as e:
            logger.error(f"Ошибка запроса: {e}")
            if proxy:
                await self.proxy_rotator.mark_proxy_failed(proxy)
            return None

    def _process_response(self, response_data: Dict) -> Dict:
        total_sales = 0
        total_revenue = 0
        total_price = 0
        total_items_sold = 0
        items = []

        for item in response_data.get('data', []):
            name = item.get('name', "")
            sku = item.get("id", "")
            price = item.get("basic_price", 0)
            sales = item.get("sales", 0)
            revenue = item.get("revenue", 0)

            if sales > 0:
                total_sales += sales
                total_revenue += revenue
                total_price += price
                total_items_sold += 1
                items.append({
                    "name": name,
                    "sku": sku,
                    "price": price,
                    "sales": sales,
                    "revenue": revenue,
                    "image_url": self._get_image_url(sku),
                    "product_url": f"https://www.wildberries.ru/catalog/{sku}/detail.aspx"
                })

        average_price = round(total_price / total_items_sold, 2) if total_items_sold > 0 else 0

        return {
            "total_sales": total_sales,
            "total_revenue": total_revenue,
            "average_price": average_price,
            "top_10_items": sorted(items, key=lambda x: x["revenue"], reverse=True)[:10]
        }
