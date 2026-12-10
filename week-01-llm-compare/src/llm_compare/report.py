"""Prezentacja wyników: tabela w terminalu, plik JSON i plik Markdown.

Odpowiednik API Resource / widoku Blade w Laravelu: te same dane
(ComparisonRun) pokazane w kilku formatach. Tutaj nic się nie liczy
poza prostym podsumowaniem (mediana, suma).
"""

import statistics
from pathlib import Path

from llm_compare.models import ComparisonRun, Result

# Ile znaków odpowiedzi pokazać w tabeli. Pełne odpowiedzi są w JSON.
ANSWER_PREVIEW_LENGTH = 60


# ---------- Formatowanie pojedynczych wartości ----------
# Każda funkcja zamienia None na "-", żeby w tabeli nie było napisu "None".


def format_latency(latency_ms: float | None) -> str:
    if latency_ms is None:
        return "-"
    # :.0f = zaokrąglenie do liczby całkowitej (jak number_format($x, 0)).
    return f"{latency_ms:.0f}"


def format_tokens(input_tokens: int | None, output_tokens: int | None) -> str:
    if input_tokens is None or output_tokens is None:
        return "-"
    return f"{input_tokens} / {output_tokens}"


def format_cost(cost_usd: float | None) -> str:
    if cost_usd is None:
        return "-"
    # 6 miejsc po przecinku, bo pojedyncze wywołanie kosztuje ułamki centa.
    return f"${cost_usd:.6f}"


def answer_preview(result: Result) -> str:
    """Skrócona odpowiedź albo komunikat błędu, w jednej linii."""
    if result.error is not None:
        text = "BŁĄD: " + result.error
    elif result.answer is None:
        text = "(pusta odpowiedź)"
    else:
        text = result.answer

    # Zamieniamy znaki nowej linii na spacje, żeby nie rozbić tabeli.
    # split() bez argumentu dzieli po dowolnych białych znakach,
    # a " ".join() skleja z pojedynczymi spacjami.
    text = " ".join(text.split())

    if len(text) > ANSWER_PREVIEW_LENGTH:
        # text[:60] = pierwsze 60 znaków (jak mb_substr($text, 0, 60)).
        text = text[:ANSWER_PREVIEW_LENGTH] + "..."
    return text


def format_answer_length(text: str | None) -> str:
    if text is None:
        return "-"
    return str(len(text))


# ---------- Podsumowanie na dostawcę ----------


def summarize(run: ComparisonRun) -> list[dict]:
    """Mediana latencji i suma kosztu dla każdego dostawcy.

    Zwraca listę słowników (w PHP: lista tablic asocjacyjnych),
    w kolejności dostawców z pierwszej rundy.
    """
    # Zbieramy wyniki każdego dostawcy ze wszystkich rund.
    # Słownik: nazwa dostawcy -> lista jego wyników.
    results_by_provider: dict[str, list[Result]] = {}
    for round_results in run.rounds:
        for result in round_results:
            if result.provider not in results_by_provider:
                results_by_provider[result.provider] = []
            results_by_provider[result.provider].append(result)

    summary = []
    for provider_name, results in results_by_provider.items():
        # Do podsumowania bierzemy tylko udane wywołania.
        successful = []
        for result in results:
            if result.error is None:
                successful.append(result)

        if len(successful) == 0:
            median_latency = None
        else:
            latencies = []
            for result in successful:
                latencies.append(result.latency_ms)
            # Mediana zamiast średniej: jeden wolny przebieg jej nie zawyży.
            median_latency = statistics.median(latencies)

        # Suma kosztu: jeśli choć jedno udane wywołanie ma nieznany koszt
        # (brak usage), suma też jest nieznana - częściowa suma by kłamała.
        total_cost = 0.0
        for result in successful:
            if result.cost_usd is None:
                total_cost = None
                break
            total_cost = total_cost + result.cost_usd
        if len(successful) == 0:
            total_cost = None

        summary.append(
            {
                "provider": provider_name,
                "model": results[0].model,
                "ok": f"{len(successful)}/{len(results)}",
                "median_latency_ms": median_latency,
                "total_cost_usd": total_cost,
            }
        )
    return summary


# ---------- Tabela tekstowa w terminalu ----------


def render_text_table(headers: list[str], rows: list[list[str]]) -> str:
    """Składa tabelę z wyrównanymi kolumnami (bez zewnętrznych bibliotek)."""
    # Szerokość kolumny = najdłuższy tekst w tej kolumnie (z nagłówkiem).
    widths = []
    for column_index in range(len(headers)):
        width = len(headers[column_index])
        for row in rows:
            width = max(width, len(row[column_index]))
        widths.append(width)

    lines = []

    # ljust(10) dopełnia tekst spacjami do 10 znaków (jak str_pad w PHP).
    header_cells = []
    for column_index in range(len(headers)):
        header_cells.append(headers[column_index].ljust(widths[column_index]))
    lines.append(" | ".join(header_cells))

    separator_cells = []
    for width in widths:
        separator_cells.append("-" * width)  # "-" * 5 = "-----" (str_repeat)
    lines.append("-+-".join(separator_cells))

    for row in rows:
        cells = []
        for column_index in range(len(row)):
            cells.append(row[column_index].ljust(widths[column_index]))
        lines.append(" | ".join(cells))

    return "\n".join(lines)


def print_table(run: ComparisonRun) -> None:
    """Wypisuje wyniki i podsumowanie w terminalu."""
    headers = [
        "Runda",
        "Dostawca",
        "Model",
        "Czas ms",
        "Tokeny we/wy",
        "Koszt",
        "Odpowiedź",
        "Znaki odpowiedzi",
    ]
    rows = []
    # enumerate(lista, 1) daje pary (numer, element), numerując od 1.
    # W PHP: foreach ($rounds as $i => $round) z $i + 1.
    for round_number, round_results in enumerate(run.rounds, 1):
        for result in round_results:
            rows.append(
                [
                    str(round_number),
                    result.provider,
                    result.model,
                    format_latency(result.latency_ms),
                    format_tokens(result.input_tokens, result.output_tokens),
                    format_cost(result.cost_usd),
                    answer_preview(result),
                    format_answer_length(result.answer),
                ]
            )

    print()
    print(f"Pytanie: {run.question}")
    print(f"Temperatura: {run.temperature}, rund: {len(run.rounds)}")
    print()
    print(render_text_table(headers, rows))

    summary_headers = ["Dostawca", "Model", "OK", "Mediana ms", "Suma kosztu"]
    summary_rows = []
    for item in summarize(run):
        summary_rows.append(
            [
                item["provider"],
                item["model"],
                item["ok"],
                format_latency(item["median_latency_ms"]),
                format_cost(item["total_cost_usd"]),
            ]
        )

    print()
    print("Podsumowanie:")
    print(render_text_table(summary_headers, summary_rows))


# ---------- Markdown do README ----------


def escape_markdown_cell(text: str) -> str:
    """Znak | w treści rozbiłby kolumny tabeli Markdown."""
    return text.replace("|", "\\|")


def to_markdown(run: ComparisonRun) -> str:
    """Zwraca wyniki jako tekst Markdown do wklejenia w README."""
    lines = []
    lines.append(f"## Porównanie: {run.question}")
    lines.append("")
    # strftime formatuje datę, jak date('Y-m-d H:i', ...) w PHP.
    lines.append(
        f"Data: {run.created_at.strftime('%Y-%m-%d %H:%M')}, "
        f"temperatura: {run.temperature}, rund: {len(run.rounds)}"
    )
    lines.append("")

    lines.append("### Podsumowanie")
    lines.append("")
    lines.append("| Dostawca | Model | OK | Mediana ms | Suma kosztu |")
    lines.append("|---|---|---|---:|---:|")
    for item in summarize(run):
        lines.append(
            f"| {item['provider']} | {item['model']} | {item['ok']} "
            f"| {format_latency(item['median_latency_ms'])} "
            f"| {format_cost(item['total_cost_usd'])} |"
        )
    lines.append("")

    lines.append("### Wszystkie wywołania")
    lines.append("")
    lines.append("| Runda | Dostawca | Czas ms | Tokeny we/wy | Koszt | Odpowiedź |")
    lines.append("|---:|---|---:|---|---:|---|")
    for round_number, round_results in enumerate(run.rounds, 1):
        for result in round_results:
            lines.append(
                f"| {round_number} | {result.provider} "
                f"| {format_latency(result.latency_ms)} "
                f"| {format_tokens(result.input_tokens, result.output_tokens)} "
                f"| {format_cost(result.cost_usd)} "
                f"| {escape_markdown_cell(answer_preview(result))} |"
            )
    lines.append("")

    # Pełne odpowiedzi z pierwszej rundy - w tabeli są tylko skróty.
    lines.append("### Odpowiedzi (runda 1)")
    lines.append("")
    for result in run.rounds[0]:
        lines.append(f"**{result.provider}** ({result.model}):")
        lines.append("")
        if result.error is not None:
            lines.append(f"> BŁĄD: {result.error}")
        elif result.answer is None:
            lines.append("> (pusta odpowiedź)")
        else:
            # Każdą linię odpowiedzi poprzedzamy "> ", żeby był to cytat.
            for answer_line in result.answer.splitlines():
                lines.append(f"> {answer_line}")
        lines.append("")

    return "\n".join(lines)


# ---------- Zapis plików ----------


def save_results(
    run: ComparisonRun, results_dir: Path = Path("results")
) -> tuple[Path, Path]:
    """Zapisuje JSON i Markdown. Zwraca ścieżki obu plików.

    Path to obiekt ścieżki (zamiast sklejania stringów). Operator /
    łączy części ścieżki: Path("results") / "a.json" -> results\\a.json
    na Windowsie. W Laravelu podobnie działa storage_path('a.json').
    """
    # exist_ok=True: brak błędu, jeśli folder już istnieje.
    results_dir.mkdir(parents=True, exist_ok=True)

    # Sekundy w nazwie, żeby dwa uruchomienia w tej samej minucie
    # nie nadpisały sobie wyników.
    base_name = run.created_at.strftime("%Y-%m-%d_%H%M%S")
    json_path = results_dir / f"{base_name}.json"
    markdown_path = results_dir / f"{base_name}.md"

    # encoding="utf-8" podajemy wprost: na Windowsie domyślne kodowanie
    # bywa cp1250 i polskie znaki zapisałyby się źle.
    json_path.write_text(run.model_dump_json(indent=2), encoding="utf-8")
    markdown_path.write_text(to_markdown(run), encoding="utf-8")

    return json_path, markdown_path
