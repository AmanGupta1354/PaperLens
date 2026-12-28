"""Sends one tiny request to each language model set up in .env and says what happened.

Run from the project folder: backend/.venv/Scripts/python.exe backend/check_keys.py
"""

import time
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel

from app.config import get_settings
from app.llm.client import LLMClient, LLMUnavailable
from app.llm.providers import Provider, build_providers


class Reply(BaseModel):
    capital: str


def check(provider: Provider) -> str:
    name = f"{provider.label} ({provider.model})"
    started = time.monotonic()
    try:
        LLMClient([provider]).ask(Reply, lambda limit: ("Answer in JSON.", "What is the capital of France?"))
    except LLMUnavailable as error:
        return f"FAILED  {name}: {error}"
    return f"OK      {name}, {time.monotonic() - started:.0f} seconds"


if __name__ == "__main__":
    providers = build_providers(get_settings())
    if not providers:
        print("No keys found in .env. Paste at least one, save the file and run this again.")
    with ThreadPoolExecutor() as pool:
        for line in pool.map(check, providers):
            print(line)
