import asyncio
import time
from typing import Protocol

from pydantic import BaseModel, Field


class Answer(BaseModel):
    model: str
    text: str
    latency_ms: int = Field(ge=0)
    cost_usd: float | None = None  # None = darmowy albo nieznany koszt
    tokens: int = 0


class Provider(Protocol):
    name: str

    async def ask(self, question: str) -> Answer: ...


class FakeProvider:
    def __init__(self, name: str, delay: float) -> None:
        self.name = name
        self.delay = delay

    async def ask(self, question: str) -> Answer:
        start = time.perf_counter()
        await asyncio.sleep(self.delay)  # udaje czekanie na odpowiedź http
        ms = int((time.perf_counter() - start) * 1000)
        return Answer(model=self.name, text=f"Odpowiedź na:{question}", latency_ms=ms)


async def main() -> None:
    providers: list[Provider] = [
        FakeProvider("szybki", 1.0),
        FakeProvider("wolny", 3.0),
    ]
    start = time.perf_counter()
    answers = await asyncio.gather(*(p.ask("Co to token?") for p in providers))
    total = time.perf_counter() - start
    for a in answers:
        print(f"{a.model:>8} | {a.latency_ms:>5} ms | {a.tokens} | {a.text}")
    print(f"Razem: {total:.2f} s")


if __name__ == "__main__":
    asyncio.run(main())
