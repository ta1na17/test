import asyncio
import logging
import uuid
from datetime import datetime
from config import LOGGING_CONFIG
from database.db_manager import DatabaseManager
from utils.proxy_rotator import ProxyRotator
from utils.user_agent_rotator import UserAgentRotator
from parsers.tgstat_parser import TGStatParser
from parsers.mpstat_parser import MPStatParser
from parsers.wordstat_parser import WordStatParser
from parsers.vk_parser import VKParser

logging.basicConfig(**LOGGING_CONFIG)
logger = logging.getLogger(__name__)


class MainParser:
    def __init__(self):
        self.db_manager = DatabaseManager()
        self.proxy_rotator = ProxyRotator()
        self.ua_rotator = UserAgentRotator()

        self.tgstat_parser = TGStatParser(self.proxy_rotator, self.ua_rotator)
        self.mpstat_parser = MPStatParser(self.proxy_rotator, self.ua_rotator)
        self.wordstat_parser = WordStatParser(self.proxy_rotator, self.ua_rotator)
        self.vk_parser = VKParser(self.proxy_rotator, self.ua_rotator)

    async def initialize(self):
        logger.info("Инициализация системы")

        await self.db_manager.initialize()

        await self.proxy_rotator.initialize_working_proxies()

        logger.info("Система инициализирована успешно")

    async def parse_all(self, search_query: str) -> str:
        session_id = str(uuid.uuid4())

        logger.info(f" Начинаем парсинг для запроса: '{search_query}'")
        logger.info(f"ID сессии: {session_id}")

        await self.db_manager.create_session(session_id, search_query)

        tasks = [
            self._parse_tgstat(session_id, search_query),
            self._parse_mpstat_month(session_id, search_query),
            self._parse_mpstat_year(session_id, search_query),
            self._parse_wordstat(session_id, search_query),
            self._parse_vk(session_id, search_query)
        ]

        results = await asyncio.gather(*tasks, return_exceptions=True)

        for i, result in enumerate(results):
            task_names = ['TGStat', 'MPStat (месяц)', 'MPStat (год)', 'WordStat', 'VK']
            if isinstance(result, Exception):
                logger.error(f"{task_names[i]}: {result}")
            else:
                logger.info(f"{task_names[i]}: выполнено успешно")

        logger.info(f"Парсинг завершён. Результаты сохранены с ID: {session_id}")
        return session_id

    async def _parse_tgstat(self, session_id: str, query: str):
        try:
            results = await self.tgstat_parser.parse(query)
            if results:
                await self.db_manager.save_tgstat_results(session_id, results)
            return results
        except Exception as e:
            logger.error(f"TGStat парсинг ошибка: {e}")
            raise

    async def _parse_mpstat_month(self, session_id: str, query: str):
        try:
            results = await self.mpstat_parser.parse(query, "month")
            if results:
                await self.db_manager.save_mpstat_results(session_id, "month", results)
            return results
        except Exception as e:
            logger.error(f"MPStat (месяц) парсинг ошибка: {e}")
            raise

    async def _parse_mpstat_year(self, session_id: str, query: str):
        try:
            results = await self.mpstat_parser.parse(query, "year")
            if results:
                await self.db_manager.save_mpstat_results(session_id, "year", results)
            return results
        except Exception as e:
            logger.error(f"MPStat (год) парсинг ошибка: {e}")
            raise

    async def _parse_wordstat(self, session_id: str, query: str):
        try:
            results = await self.wordstat_parser.parse(query)
            for query_key, data in results.items():
                await self.db_manager.save_wordstat_results(
                    session_id,
                    query_key,
                    data.get("popular", []),
                    data.get("additional", {})
                )
            return results
        except Exception as e:
            logger.error(f"WordStat парсинг ошибка: {e}")
            raise

    async def _parse_vk(self, session_id: str, query: str):
        try:
            results = await self.vk_parser.parse(query)
            if results:
                await self.db_manager.save_vk_results(session_id, results)
            return results
        except Exception as e:
            logger.error(f"VK парсинг ошибка: {e}")
            raise

    async def get_results(self, session_id: str):
        return await self.db_manager.get_session_results(session_id)

    async def close(self):
        await self.db_manager.close()


async def main():
    parser = MainParser()

    try:
        await parser.initialize()

        search_query = input("Введите поисковый запрос: ").strip()
        if not search_query:
            print("Пустой запрос!")
            return

        session_id = await parser.parse_all(search_query)

        print(f"\nПолучение результатов...")
        results = await parser.get_results(session_id)

        print(f"\nРезультаты парсинга для '{search_query}':")
        print(f"Session ID: {session_id}")
        print(f"ТGStat: {len(results['tgstat'])} каналов")
        print(f"MPStat: {len(results['mpstat'])} периодов")
        print(f"WordStat: {len(results['wordstat'])} запросов")
        print(f"VK: {len(results['vk'])} групп")

    except KeyboardInterrupt:
        print("\nПарсинг прерван пользователем")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
    finally:
        await parser.close()
        print("\nЗавершение работы")


if __name__ == "__main__":
    asyncio.run(main())
