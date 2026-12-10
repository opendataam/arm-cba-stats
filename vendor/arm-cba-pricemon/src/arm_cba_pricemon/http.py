import logging
import time

import requests

from . import config

log = logging.getLogger(__name__)


class Client:
    def __init__(self, delay: float = config.HTTP_DELAY):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = config.USER_AGENT
        self.delay = delay
        self._last = 0.0

    def request(self, method: str, url: str, **kwargs) -> requests.Response:
        last_error = None
        for attempt in range(1, config.HTTP_RETRIES + 1):
            wait = self.delay - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            try:
                kwargs.setdefault("timeout", config.HTTP_TIMEOUT)
                response = self.session.request(method, url, **kwargs)
                self._last = time.monotonic()
                if response.status_code >= 500:
                    raise requests.HTTPError(f"HTTP {response.status_code}", response=response)
                response.raise_for_status()
                return response
            except requests.RequestException as error:
                last_error = error
                self._last = time.monotonic()
                if attempt < config.HTTP_RETRIES:
                    time.sleep(3 * attempt)
        raise RuntimeError(f"{method} {url} failed after {config.HTTP_RETRIES} attempts") from last_error

    def get(self, url: str, **kwargs) -> requests.Response:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> requests.Response:
        return self.request("POST", url, **kwargs)
