import asyncpg
import logging
import json
from typing import List, Dict, Optional
from datetime import datetime
from config import DATABASE_CONFIG

logger = logging.getLogger(__name__)


class DatabaseManager:
    def __init__(self):
        self.pool = None

    async def initialize(self):
        try:
            self.pool = await asyncpg.create_pool(**DATABASE_CONFIG)
            await self.create_tables()
            logger.info("База данных инициализирована успешно")
        except Exception as e:
            logger.error(f"Ошибка инициализации БД: {e}")
            raise

    async def create_tables(self):
        queries = [
            """
            CREATE TABLE IF NOT EXISTS parsing_sessions (
                id SERIAL PRIMARY KEY,
                session_id VARCHAR(100) UNIQUE NOT NULL,
                search_query VARCHAR(500) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status VARCHAR(50) DEFAULT 'active'
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS tgstat_results (
                id SERIAL PRIMARY KEY,
                session_id VARCHAR(100) REFERENCES parsing_sessions(session_id),
                title VARCHAR(500),
                link VARCHAR(1000),
                subscribers VARCHAR(100),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS mpstat_results (
                id SERIAL PRIMARY KEY,
                session_id VARCHAR(100) REFERENCES parsing_sessions(session_id),
                period VARCHAR(50),
                total_sales INTEGER,
                total_revenue DECIMAL(15,2),
                average_price DECIMAL(10,2),
                top_items JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS wordstat_results (
                id SERIAL PRIMARY KEY,
                session_id VARCHAR(100) REFERENCES parsing_sessions(session_id),
                query VARCHAR(500),
                popular_data JSONB,
                additional_data JSONB,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """,
            """
            CREATE TABLE IF NOT EXISTS vk_results (
                id SERIAL PRIMARY KEY,
                session_id VARCHAR(100) REFERENCES parsing_sessions(session_id),
                group_name VARCHAR(500),
                group_url VARCHAR(1000),
                members_count INTEGER,
                avg_views INTEGER,
                avg_likes INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        ]

        async with self.pool.acquire() as conn:
            for query in queries:
                await conn.execute(query)

    async def create_session(self, session_id: str, search_query: str):
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO parsing_sessions (session_id, search_query)
                VALUES ($1, $2)
                ON CONFLICT (session_id) DO UPDATE SET
                search_query = EXCLUDED.search_query,
                created_at = CURRENT_TIMESTAMP
                """,
                session_id, search_query
            )
        logger.info(f"Создана сессия: {session_id}")

    async def save_tgstat_results(self, session_id: str, results: List[Dict]):
        async with self.pool.acquire() as conn:
            for result in results:
                await conn.execute(
                    """
                    INSERT INTO tgstat_results (session_id, title, link, subscribers)
                    VALUES ($1, $2, $3, $4)
                    """,
                    session_id,
                    result.get('title'),
                    result.get('link'),
                    result.get('subscribers')
                )
        logger.info(f"Сохранено {len(results)} результатов тгстатс")

    async def save_mpstat_results(self, session_id: str, period: str, results: Dict):
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO mpstat_results (session_id, period, total_sales, total_revenue, average_price, top_items)
                VALUES ($1, $2, $3, $4, $5, $6)
                """,
                session_id,
                period,
                results.get('total_sales'),
                results.get('total_revenue'),
                results.get('average_price'),
                json.dumps(results.get('top_10_items', []))
            )
        logger.info(f"Сохранены результаты мпстатс ({period})")

    async def save_wordstat_results(self, session_id: str, query: str, popular_data: List, additional_data: Dict):
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO wordstat_results (session_id, query, popular_data, additional_data)
                VALUES ($1, $2, $3, $4)
                """,
                session_id,
                query,
                json.dumps(popular_data),
                json.dumps(additional_data)
            )
        logger.info(f"Сохранены результаты Вордстат для '{query}'")

    async def save_vk_results(self, session_id: str, results: List[Dict]):
        async with self.pool.acquire() as conn:
            for result in results:
                await conn.execute(
                    """
                    INSERT INTO vk_results (session_id, group_name, group_url, members_count, avg_views, avg_likes)
                    VALUES ($1, $2, $3, $4, $5, $6)
                    """,
                    session_id,
                    result.get('Название'),
                    result.get('Ссылка'),
                    result.get('Подписчики'),
                    result.get('Средние просмотры'),
                    result.get('Средние лайки')
                )
        logger.info(f"Сохранено {len(results)} результатов вк")

    async def get_session_results(self, session_id: str) -> Dict:
        results = {'session_id': session_id}

        async with self.pool.acquire() as conn:
            tgstat_rows = await conn.fetch(
                "SELECT * FROM tgstat_results WHERE session_id = $1",
                session_id
            )
            results['tgstat'] = [dict(row) for row in tgstat_rows]

            mpstat_rows = await conn.fetch(
                "SELECT * FROM mpstat_results WHERE session_id = $1",
                session_id
            )
            results['mpstat'] = [dict(row) for row in mpstat_rows]

            wordstat_rows = await conn.fetch(
                "SELECT * FROM wordstat_results WHERE session_id = $1",
                session_id
            )
            results['wordstat'] = [dict(row) for row in wordstat_rows]

            vk_rows = await conn.fetch(
                "SELECT * FROM vk_results WHERE session_id = $1",
                session_id
            )
            results['vk'] = [dict(row) for row in vk_rows]

        return results

    async def close(self):
        if self.pool:
            await self.pool.close()
