"""Wywołania API dostawców i liczenie kosztu.

Odpowiednik klasy serwisowej w app/Services/ w Laravelu: opakowuje
klienta HTTP i zawsze zwraca obiekt Result - nawet przy błędzie.
Wyjątki są łapane tutaj, więc runner.py nie musi mieć try/catch.
"""

import time

from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncOpenAI,
)

from llm_compare.config import ProviderConfig
from llm_compare.models import Result

# Ile sekund czekamy na odpowiedź, zanim uznamy to za błąd.
REQUEST_TIMEOUT_SECONDS = 60.0

# Rozgrzewka Ollamy może trwać długo: model ładuje się z dysku do RAM.
WARMUP_TIMEOUT_SECONDS = 300.0


def calculate_cost(
    input_tokens: int | None,
    output_tokens: int | None,
    provider: ProviderConfig,
) -> float | None:
    """Liczy koszt wywołania w USD.

    Zwraca None, gdy brakuje liczby tokenów - wtedy kosztu nie znamy.
    Nie zwracamy 0, bo 0 znaczyłoby "darmowe", a to nieprawda.
    """
    if input_tokens is None or output_tokens is None:
        return None

    # 1_000_000 to zapis 1000000 - podkreślenia tylko dla czytelności,
    # tak samo jak 1_000_000 w PHP 7.4+.
    input_cost = input_tokens / 1_000_000 * provider.price_input_per_1m
    output_cost = output_tokens / 1_000_000 * provider.price_output_per_1m
    return input_cost + output_cost


def create_client(provider: ProviderConfig) -> AsyncOpenAI | None:
    """Tworzy klienta API dla dostawcy albo zwraca None, gdy brak klucza.

    Klient trzyma otwarte połączenia HTTP (keep-alive), więc tworzymy go
    raz na cały przebieg, a nie przy każdym zapytaniu. Kto go tworzy,
    ten musi go zamknąć (await client.close()) - robi to runner.py.
    """
    api_key = provider.get_api_key()
    if api_key is None:
        return None

    # max_retries=0: bez automatycznych ponowień, które wydłużyłyby pomiar.
    # timeout to wartość domyślna; pojedyncze zapytanie może ją nadpisać.
    return AsyncOpenAI(
        api_key=api_key,
        base_url=provider.base_url,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )


async def ask_provider(
    provider: ProviderConfig,
    client: AsyncOpenAI | None,
    question: str,
    temperature: float,
    timeout_seconds: float = REQUEST_TIMEOUT_SECONDS,
) -> Result:
    """Wysyła pytanie do jednego dostawcy i zwraca Result.

    "async def" = funkcja, którą trzeba wywołać przez await.
    W PHP najbliżej temu do żądań w Http::pool() - kilka takich funkcji
    może czekać na sieć jednocześnie.

    client = None oznacza, że create_client() nie znalazł klucza.
    """
    if client is None:
        return Result(
            provider=provider.name,
            model=provider.model,
            reasoning_effort=provider.reasoning_effort,
            error=f"Brak {provider.api_key_env} w .env",
        )

    if provider.model == "":
        return Result(
            provider=provider.name,
            model=provider.model,
            reasoning_effort=provider.reasoning_effort,
            error=f"Brak nazwy modelu dla {provider.name} (sprawdź .env)",
        )

    # Parametry zapytania jako słownik (w PHP: tablica asocjacyjna).
    request_params = {
        "model": provider.model,
        "messages": [{"role": "user", "content": question}],
        "temperature": temperature,
    }
    # reasoning_effort dodajemy tylko, gdy jest ustawiony. Wysłanie None
    # trafiłoby do API jako null, a tego część dostawców nie akceptuje.
    if provider.reasoning_effort is not None:
        request_params["reasoning_effort"] = provider.reasoning_effort

    try:
        # Mierzymy wyłącznie samo wywołanie API.
        start = time.perf_counter()
        # **request_params rozpakowuje słownik na argumenty nazwane,
        # jak create(...$requestParams) w PHP 8.1 z kluczami-stringami.
        # timeout nie trafia do API - to ustawienie klienta dla tego
        # jednego zapytania (rozgrzewka potrzebuje dłuższego).
        response = await client.chat.completions.create(
            **request_params,
            timeout=timeout_seconds,
        )
        end = time.perf_counter()

        latency_ms = (end - start) * 1000

        # Odpowiedź modelu jest w pierwszym elemencie listy choices.
        answer = response.choices[0].message.content

        # usage może nie przyjść - wtedy tokeny i koszt zostają None.
        if response.usage is None:
            input_tokens = None
            output_tokens = None
        else:
            input_tokens = response.usage.prompt_tokens
            output_tokens = response.usage.completion_tokens

        cost_usd = calculate_cost(input_tokens, output_tokens, provider)

        return Result(
            provider=provider.name,
            model=provider.model,
            reasoning_effort=provider.reasoning_effort,
            answer=answer,
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
        )

    # Kolejność except ma znaczenie, tak jak kolejność catch w PHP:
    # APITimeoutError dziedziczy po APIConnectionError, więc musi być pierwszy.
    except APITimeoutError:
        error = f"Timeout: brak odpowiedzi w {timeout_seconds:.0f} s"
    except APIConnectionError:
        error = f"Brak połączenia z {provider.base_url} (czy serwer działa?)"
    except APIStatusError as e:
        # Serwer odpowiedział błędem HTTP, np. 401 (zły klucz) albo 400.
        # e.message zawiera już kod, np. "Error code: 401 - Invalid API key".
        error = e.message
    except Exception as e:
        # Celowo łapiemy wszystko: błąd jednego dostawcy nie może
        # przerwać pozostałych. Jak catch (\Throwable $e) w PHP.
        error = f"{type(e).__name__}: {e}"

    return Result(
        provider=provider.name,
        model=provider.model,
        reasoning_effort=provider.reasoning_effort,
        error=error,
    )


async def warmup(provider: ProviderConfig, client: AsyncOpenAI | None) -> None:
    """Krótkie zapytanie przed pomiarem, żeby model się załadował.

    Wynik ignorujemy. Jeśli rozgrzewka się nie uda (np. Ollama wyłączona),
    ten sam błąd i tak pojawi się w prawdziwym pomiarze.
    Przy okazji otwiera się połączenie HTTP, z którego skorzystają rundy.
    """
    await ask_provider(
        provider,
        client,
        question="Odpowiedz jednym słowem: OK",
        temperature=0,
        timeout_seconds=WARMUP_TIMEOUT_SECONDS,
    )
