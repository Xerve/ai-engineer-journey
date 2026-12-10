"""Przebieg porównania: rozgrzewka, potem rundy zapytań.

Odpowiednik klasy Action/Job w Laravelu, która układa kroki
w odpowiedniej kolejności. Sama nie woła API, deleguje do providers.py.
"""

import asyncio
from datetime import datetime

from openai import AsyncOpenAI

from llm_compare.config import PROVIDERS, ProviderConfig
from llm_compare.models import ComparisonRun, Result
from llm_compare.providers import ask_provider, create_client, warmup


async def run_round(
    question: str,
    temperature: float,
    providers: list[ProviderConfig],
    clients: dict[str, AsyncOpenAI | None],
) -> list[Result]:
    """Jedna runda: to samo pytanie do wszystkich dostawców naraz.

    Odpowiednik Http::pool() w Laravelu - żądania lecą równolegle,
    a my czekamy, aż wrócą wszystkie.
    """
    # Wywołanie funkcji async BEZ await nie wysyła jeszcze zapytania.
    # Daje tylko "zadanie do wykonania" (coroutine) - zbieramy je na liście.
    tasks = []
    for provider in providers:
        client = clients[provider.name]
        tasks.append(ask_provider(provider, client, question, temperature))

    # gather uruchamia wszystkie zadania jednocześnie i czeka na komplet.
    # Gwiazdka rozpakowuje listę na osobne argumenty: gather(t1, t2, t3).
    # W PHP to samo robi spread: gather(...$tasks).
    # Wyniki wracają w tej samej kolejności co tasks, niezależnie od tego,
    # który dostawca odpowiedział pierwszy.
    results = await asyncio.gather(*tasks)

    # gather zwraca listę, ale typ list[Result] zapisujemy wprost.
    return list(results)


async def run_all(
    question: str,
    temperature: float,
    repeat: int,
    providers: list[ProviderConfig] = PROVIDERS,
) -> ComparisonRun:
    """Cały przebieg: rozgrzewka, potem `repeat` rund jedna po drugiej.

    Parametr providers ma wartość domyślną z config.py. W testach można
    podać własną listę - tak jak wstrzykiwanie zależności w konstruktorze.
    """
    created_at = datetime.now()

    # Jeden klient na dostawcę na cały przebieg: nazwa -> klient.
    # W PHP: tablica asocjacyjna ['openai' => $client, ...].
    # None = brak klucza; ask_provider zamieni to na błąd w wyniku.
    clients: dict[str, AsyncOpenAI | None] = {}
    for provider in providers:
        clients[provider.name] = create_client(provider)

    # try/finally: blok finally wykona się zawsze - po normalnym końcu,
    # po wyjątku i po Ctrl+C. Tak samo jak finally w PHP.
    try:
        # Rozgrzewka przed pomiarem: pierwsze ładowanie modelu się nie liczy.
        for provider in providers:
            if provider.needs_warmup:
                print(f"Rozgrzewka: {provider.name} ({provider.model})...")
                await warmup(provider, clients[provider.name])

        # Rundy wykonujemy PO KOLEI (zwykła pętla z await w środku).
        # Gdyby puścić je też przez gather, kilka zapytań do Ollamy
        # walczyłoby o CPU i RAM, a pomiary czasu byłyby zawyżone.
        rounds = []
        for round_number in range(1, repeat + 1):
            # range(1, repeat + 1) daje 1, 2, ..., repeat (górna granica
            # nie wchodzi do zakresu), więc numeracja zaczyna się od 1.
            print(f"Runda {round_number}/{repeat}...")
            results = await run_round(question, temperature, providers, clients)
            rounds.append(results)

    finally:
        # Zamykamy połączenia HTTP wszystkich klientów.
        for client in clients.values():
            if client is not None:
                await client.close()

    return ComparisonRun(
        question=question,
        temperature=temperature,
        created_at=created_at,
        rounds=rounds,
    )
