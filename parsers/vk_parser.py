import aiohttp
import asyncio
import logging
from typing import List, Dict, Optional
from utils.proxy_rotator import ProxyRotator
from utils.user_agent_rotator import UserAgentRotator
from config import REQUEST_DELAY, RETRY_ATTEMPTS, VK_API_TOKEN

logger = logging.getLogger(__name__)


class VKParser:
    def __init__(self, proxy_rotator: ProxyRotator, ua_rotator: UserAgentRotator):
        self.proxy_rotator = proxy_rotator
        self.ua_rotator = ua_rotator
        self.token = VK_API_TOKEN
        self.api_version = "5.131"

    async def parse(self, query: str, count: int = 50) -> List[Dict]:
        logger.info(f"Начинаем парсинг для запроса: {query}")

        if not self.token:
            logger.error("Ошибка с апи токен")
            return []

        groups = await self._search_groups(query, count)
        if not groups:
            return []

        results = []
        for group in groups:
            try:
                group_data = await self._get_group_info(group["id"])
                if group_data and group_data.get("members_count", 0) >= 6000:
                    results.append(group_data)

                await asyncio.sleep(0.4)
            except Exception as e:
                logger.error(f"Ошибка обработки группы {group}: {e}")
                continue

        logger.info(f"Найдено {len(results)} подходящих групп")
        return results

    async def _search_groups(self, query: str, count: int) -> List[Dict]:
        url = "https://api.vk.com/method/groups.search"
        params = {
            "q": query,
            "count": min(count, 1000),
            "access_token": self.token,
            "v": self.api_version
        }

        response_data = await self._make_vk_request(url, params)
        if response_data and "response" in response_data:
            groups = response_data["response"].get("items", [])
            logger.info(f"🔍 VK: найдено {len(groups)} групп")
            return groups

        return []

    async def _get_group_info(self, group_id: int) -> Optional[Dict]:
        group_info = await self._get_group_stats(group_id)
        if not group_info:
            return None

        posts = await self._get_group_posts(group_id, 15)
        avg_views, avg_likes = self._analyze_posts(posts)

        return {
            "Название": group_info["name"],
            "Ссылка": group_info["url"],
            "Подписчики": group_info["members_count"],
            "Средние просмотры": avg_views,
            "Средние лайки": avg_likes
        }

    async def _get_group_stats(self, group_id: int) -> Optional[Dict]:
        url = "https://api.vk.com/method/groups.getById"
        params = {
            "group_id": group_id,
            "fields": "members_count,screen_name",
            "access_token": self.token,
            "v": self.api_version
        }

        response_data = await self._make_vk_request(url, params)
        if response_data and "response" in response_data and response_data["response"]:
            group = response_data["response"][0]
            return {
                "name": group.get("name"),
                "members_count": group.get("members_count"),
                "url": f"https://vk.com/{group.get('screen_name')}"
            }

        return None

    async def _get_group_posts(self, group_id: int, count: int = 15) -> List[Dict]:
        url = "https://api.vk.com/method/wall.get"
        params = {
            "owner_id": f"-{group_id}",
            "count": count,
            "access_token": self.token,
            "v": self.api_version
        }

        response_data = await self._make_vk_request(url, params)
        if response_data and "response" in response_data:
            return response_data["response"].get("items", [])

        return []

    def _analyze_posts(self, posts: List[Dict]) -> tuple:
        if not posts:
            return 0, 0

        total_views = sum(post.get("views", {}).get("count", 0) for post in posts)
        total_likes = sum(post.get("likes", {}).get("count", 0) for post in posts)

        count = len(posts)
        avg_views = total_views // count if count > 0 else 0
        avg_likes = total_likes // count if count > 0 else 0

        return avg_views, avg_likes

    async def _make_vk_request(self, url: str, params: Dict) -> Optional[Dict]:
        proxy = await self.proxy_rotator.get_random_proxy()
        user_agent = self.ua_rotator.get_random_agent()

        headers = {
            'User-Agent': user_agent,
            'Accept': 'application/json'
        }

        timeout = aiohttp.ClientTimeout(total=30)

        for attempt in range(RETRY_ATTEMPTS):
            try:
                async with aiohttp.ClientSession(
                        headers=headers,
                        timeout=timeout
                ) as session:
                    async with session.get(url, params=params, proxy=proxy) as response:
                        if response.status == 200:
                            data = await response.json()
                            if "error" in data:
                                logger.error(f"Ошибка: {data['error']}")
                                return None
                            return data
                        else:
                            logger.warning(f" Предупреждение в http запросе {response.status}")
            except Exception as e:
                logger.error(f"Ошибка запроса (попытка {attempt + 1}): {e}")
                if proxy:
                    await self.proxy_rotator.mark_proxy_failed(proxy)
                await asyncio.sleep(REQUEST_DELAY * (attempt + 1))

        return None
