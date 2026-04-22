from __future__ import annotations

import keyring
from rich.prompt import Prompt


_SERVICE = "job-bot"


def get_secret(key: str) -> str | None:
    return keyring.get_password(_SERVICE, key)


def set_secret(key: str, value: str) -> None:
    keyring.set_password(_SERVICE, key, value)


def require_secret(key: str, prompt_text: str) -> str:
    value = get_secret(key)
    if not value:
        value = Prompt.ask(prompt_text, password=True)
        set_secret(key, value)
    return value
