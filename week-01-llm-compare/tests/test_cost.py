"""Testy funkcji calculate_cost.

Odpowiednik testu jednostkowego w PHPUnit/Pest. pytest sam znajduje
pliki test_*.py i funkcje test_*() - nie trzeba klasy ani rejestracji.
Zamiast $this->assertEquals() używamy zwykłego assert.
"""

from datetime import date

import pytest

from llm_compare.config import ProviderConfig
from llm_compare.providers import calculate_cost


def make_provider(price_input_per_1m: float, price_output_per_1m: float) -> ProviderConfig:
    """Tworzy dostawcę z podanymi cenami.

    Nie używamy PROVIDERS z config.py, bo prawdziwe ceny się zmieniają,
    a test ma sprawdzać wzór, nie aktualny cennik.
    """
    return ProviderConfig(
        name="test",
        base_url="http://localhost",
        model="test-model",
        api_key_env=None,
        price_input_per_1m=price_input_per_1m,
        price_output_per_1m=price_output_per_1m,
        price_checked_on=date(2026, 12, 10),
    )


def test_regular_cost():
    provider = make_provider(price_input_per_1m=0.10, price_output_per_1m=0.50)

    cost = calculate_cost(input_tokens=1000, output_tokens=2000, provider=provider)

    # 1000 / 1M * 0.10 + 2000 / 1M * 0.50 = 0.0001 + 0.001 = 0.0011
    # pytest.approx porównuje liczby z małą tolerancją, bo float nie jest
    # dokładny (0.1 + 0.2 != 0.3 - tak samo w PHP).
    assert cost == pytest.approx(0.0011)


def test_free_model_costs_zero():
    provider = make_provider(price_input_per_1m=0.0, price_output_per_1m=0.0)

    cost = calculate_cost(input_tokens=1000, output_tokens=2000, provider=provider)

    # Najpierw sprawdzamy, że to nie None: model darmowy ma koszt znany
    # i równy zero, a nie "nieznany".
    assert cost is not None
    assert cost == 0.0


def test_missing_usage_gives_none():
    provider = make_provider(price_input_per_1m=0.10, price_output_per_1m=0.50)

    cost = calculate_cost(input_tokens=None, output_tokens=None, provider=provider)

    # "is None" sprawdza, czy to dokładnie None (jak === null w PHP).
    # "== 0" by tu nie wystarczyło - chcemy odróżnić "nie wiadomo" od zera.
    assert cost is None
