"""Konfiguracja dostawców LLM w jednym miejscu.

Odpowiednik config/services.php w Laravelu: tu są adresy, modele i ceny,
a sekrety (klucze API) czytamy tylko z pliku .env.
"""

import os
from datetime import date

from dotenv import load_dotenv
from pydantic import BaseModel

# Wczytuje plik .env do os.environ.
# W Laravelu robi to framework sam przy starcie (pakiet vlucas/phpdotenv).
# Zmienne już ustawione w systemie NIE są nadpisywane przez .env.
load_dotenv()


class ProviderConfig(BaseModel):
    """Ustawienia jednego dostawcy.

    BaseModel z Pydantic = klasa z typowanymi polami, które są sprawdzane
    przy tworzeniu obiektu. Coś jak DTO z walidacją z FormRequest:
    podanie tekstu "abc" w polu float rzuci błąd od razu.
    """

    name: str
    base_url: str
    model: str

    # Nazwa zmiennej w .env, z której bierzemy klucz (np. "OPENAI_API_KEY").
    # None = dostawca nie wymaga prawdziwego klucza (Ollama).
    api_key_env: str | None

    # Klucz-zaślepka dla dostawców bez klucza. Biblioteka openai
    # nie przyjmuje pustego api_key, a Ollama i tak go ignoruje.
    placeholder_api_key: str | None = None

    # Ceny w USD za 1 milion tokenów.
    price_input_per_1m: float
    price_output_per_1m: float
    price_checked_on: date

    # True = przed pomiarem trzeba wysłać rozgrzewkowe zapytanie
    # (Ollama ładuje model do RAM przy pierwszym użyciu).
    needs_warmup: bool = False

    # Poziom rozumowania wysyłany jako parametr reasoning_effort.
    # None = nie wysyłamy go wcale (dostawca używa swojej wartości domyślnej).
    # Wszystkim ustawiamy minimum, żeby porównanie było uczciwe -
    # rozumowanie wydłuża czas i zwiększa liczbę tokenów wyjścia.
    reasoning_effort: str | None = None

    def get_api_key(self) -> str | None:
        """Zwraca klucz API albo None, jeśli go brakuje.

        None oznacza: nie wołaj API, tylko wpisz błąd do wyniku.
        """
        if self.api_key_env is None:
            return self.placeholder_api_key

        # os.getenv() = env() w Laravelu. Zwraca None, gdy zmiennej nie ma.
        key = os.getenv(self.api_key_env)

        # Pusta linia w .env (OPENAI_API_KEY=) daje "" - traktujemy jak brak.
        if key is None or key.strip() == "":
            return None
        return key


# Ceny sprawdzone 2026-12-10:
# - gpt-6-luna: 0.10 / 0.50 USD (Standard). Oficjalny cennik OpenAI pokazał
#   mi tylko stawki 0.05 / 0.25 w tabeli bez nazwy tieru - to zgadza się
#   z cenami Batch podawanymi przez agregatory, więc wpisuję Standard.
#   Warto rzucić okiem na developers.openai.com/api/docs/pricing.
# - gemini-3.5-flash: 1.50 / 9.00 USD (Paid tier, Standard), ai.google.dev/pricing.
#   Cena wyjścia obejmuje tokeny "myślenia" (thinking).
# - Ollama: model lokalny, koszt 0.
PRICES_CHECKED_ON = date(2026, 12, 10)

# Lista dostawców. W PHP byłaby to tablica tablic w config/services.php,
# tu jest lista obiektów, więc literówka w nazwie pola wywali błąd od razu.
PROVIDERS: list[ProviderConfig] = [
    ProviderConfig(
        name="openai",
        base_url="https://api.openai.com/v1",
        model="gpt-6-luna",
        api_key_env="OPENAI_API_KEY",
        price_input_per_1m=0.10,
        price_output_per_1m=0.50,
        price_checked_on=PRICES_CHECKED_ON,
        # Domyślnie gpt-6-luna rozumuje (effort "medium") i wtedy API
        # odrzuca temperature. "none" wyłącza rozumowanie, więc --temperature działa.
        reasoning_effort="none",
    ),
    ProviderConfig(
        name="gemini",
        # Endpoint Google zgodny z API OpenAI - dlatego wystarcza jedna biblioteka.
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        model="gemini-3.5-flash",
        api_key_env="GEMINI_API_KEY",
        price_input_per_1m=1.50,
        price_output_per_1m=9.00,
        price_checked_on=PRICES_CHECKED_ON,
        # "none" NIE jest obsługiwane: wg dokumentacji rozumowania w modelach
        # Gemini 3.x nie da się wyłączyć. Natywne API zna poziom "minimal",
        # ale endpoint zgodny z OpenAI (z którego korzystamy) odrzucał go
        # błędem 400 ("Valid values are: high, low, medium, none") - zgłoszenia
        # na forum Google, styczeń 2026. Dlatego "low": najniższa wartość
        # potwierdzona dla tego endpointu. Jeśli "minimal" zacznie działać
        # (błąd zniknie z pola error), można go tu wpisać.
        reasoning_effort="low",
    ),
    ProviderConfig(
        name="ollama",
        base_url="http://localhost:11434/v1",
        # Drugi argument getenv to wartość domyślna (jak env('X', '')).
        # Pusty model = providers.py zgłosi błąd "Brak OLLAMA_MODEL w .env".
        model=os.getenv("OLLAMA_MODEL", ""),
        api_key_env=None,
        placeholder_api_key="ollama",
        price_input_per_1m=0.0,
        price_output_per_1m=0.0,
        price_checked_on=PRICES_CHECKED_ON,
        # needs_warmup=True,
        # Ollama przyjmuje reasoning_effort w /v1 i zamienia "none" na
        # wyłączenie myślenia (think=false) dla modeli, które to obsługują.
        # Wyjątki: GPT-OSS nie wyłącza myślenia, więc Ollama zamienia "none"
        # na "low". Dokumentacja nie mówi, co się dzieje przy modelu bez
        # myślenia - jeśli w polu error pojawi się błąd o "thinking",
        # ustaw tu None. Wartości dla modelu: ollama show <model> albo /api/show.
        reasoning_effort="none",
    ),
    ProviderConfig(
        name="ollama kolejny model",
        base_url="http://localhost:11434/v1",
        # Drugi argument getenv to wartość domyślna (jak env('X', '')).
        # Pusty model = providers.py zgłosi błąd "Brak OLLAMA_MODEL w .env".
        model=os.getenv("OLLAMA_MODEL", ""),
        api_key_env=None,
        placeholder_api_key="ollama",
        price_input_per_1m=0.0,
        price_output_per_1m=0.0,
        price_checked_on=PRICES_CHECKED_ON,
        # needs_warmup=True,
        # Ollama przyjmuje reasoning_effort w /v1 i zamienia "none" na
        # wyłączenie myślenia (think=false) dla modeli, które to obsługują.
        # Wyjątki: GPT-OSS nie wyłącza myślenia, więc Ollama zamienia "none"
        # na "low". Dokumentacja nie mówi, co się dzieje przy modelu bez
        # myślenia - jeśli w polu error pojawi się błąd o "thinking",
        # ustaw tu None. Wartości dla modelu: ollama show <model> albo /api/show.
        reasoning_effort="none",
    ),
]
