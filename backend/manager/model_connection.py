"""Connection checks for the externally managed OpenAI-compatible model API."""

import requests


class ModelConnection:
    def __init__(self, model_config):
        self.base_url = model_config["base_url"].rstrip("/")
        self.model_name = model_config["name"]
        self._available = False
        self._last_error = None

    def ensure(self):
        """Refresh model availability without making it an application prerequisite."""
        try:
            response = requests.get(f"{self.base_url}/v1/models", timeout=3)
            response.raise_for_status()
        except requests.RequestException as exc:
            self._available = False
            self._last_error = str(exc)
            return False

        self._available = True
        self._last_error = None
        return True

    def running(self):
        return self.model_name if self._available else None

    @property
    def last_error(self):
        return self._last_error
