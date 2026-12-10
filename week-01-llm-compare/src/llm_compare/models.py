"""Modele danych: wynik jednego wywołania i cały przebieg porównania.

Odpowiednik DTO w Laravelu (np. klasa ze Spatie Laravel Data):
same dane z typami, bez logiki i bez bazy danych.
"""

from datetime import datetime

from pydantic import BaseModel


class Result(BaseModel):
    """Wynik jednego zapytania do jednego dostawcy.

    Typ "str | None" = pole może być tekstem albo None.
    W PHP to ?string. "= None" ustawia wartość domyślną, więc
    przy błędzie wystarczy podać provider, model i error.
    """

    provider: str
    model: str

    # Wartość reasoning_effort wysłana w zapytaniu (z config.py).
    # None = parametr nie był wysyłany. Zapisujemy ją, żeby z samego
    # pliku JSON było widać, w jakich warunkach zmierzono wynik.
    reasoning_effort: str | None = None

    # Odpowiedź modelu. None, gdy wywołanie się nie udało.
    answer: str | None = None

    # Czas samego wywołania API w milisekundach.
    latency_ms: float | None = None

    # Liczby tokenów z pola usage w odpowiedzi API.
    # None = API nie zwróciło usage (to nie to samo co 0 tokenów).
    input_tokens: int | None = None
    output_tokens: int | None = None

    # Koszt w USD. None = nie da się policzyć (brak usage).
    # 0.0 = policzone i wyszło zero (model darmowy).
    cost_usd: float | None = None

    # Opis błędu. None = wywołanie się udało.
    error: str | None = None


class ComparisonRun(BaseModel):
    """Cały przebieg programu, czyli to, co trafi do pliku JSON.

    rounds to lista rund, a każda runda to lista wyników
    (po jednym na dostawcę). W PHP: array<int, array<int, Result>>.
    """

    question: str
    temperature: float
    created_at: datetime
    rounds: list[list[Result]]
