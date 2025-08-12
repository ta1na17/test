import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_CONFIG = {
    'host': os.getenv('DB_HOST', ''),
    'port': int(os.getenv('DB_PORT', )),
    'database': os.getenv('DB_NAME', 'parsers_db'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD', 'password')
}

VK_API_TOKEN = os.getenv('VK_API_TOKEN')
WORDSTAT_SESSION_ID = os.getenv('WORDSTAT_SESSION_ID')

PROXY_LIST = list(filter(None, map(str.strip, os.getenv("PROXY_LIST", "").split(","))))

CONCURRENT_REQUESTS = 10
REQUEST_DELAY = 1
RETRY_ATTEMPTS = 3

LOGGING_CONFIG = {
    'level': 'INFO',
    'format': '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
}
