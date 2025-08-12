import random
from fake_useragent import UserAgent


class UserAgentRotator:
    def __init__(self):
        self.ua = UserAgent()
        self.custom_agents = [
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/121.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15'
        ]

    def get_random_agent(self):
        try:
            if random.random() < 0.7:
                return self.ua.random
            else:
                return random.choice(self.custom_agents)
        except:
            return random.choice(self.custom_agents)

    def get_chrome_agent(self):
        try:
            return self.ua.chrome
        except:
            chrome_agents = [agent for agent in self.custom_agents if 'Chrome' in agent]
            return random.choice(chrome_agents)

    def get_firefox_agent(self):
        try:
            return self.ua.firefox
        except:
            firefox_agents = [agent for agent in self.custom_agents if 'Firefox' in agent]
            return random.choice(firefox_agents) if firefox_agents else self.custom_agents[0]
