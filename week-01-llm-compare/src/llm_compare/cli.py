"""Punkt wejścia komendy llm-compare.

Odpowiednik komendy Artisana: parser argumentów to $signature,
a funkcja main() to metoda handle().
"""

import argparse
import asyncio

from llm_compare.report import print_table, save_results
from llm_compare.runner import run_all


def positive_int(value: str) -> int:
    """Typ dla --repeat: liczba całkowita >= 1.

    argparse wywołuje tę funkcję z tekstem z linii komend.
    ArgumentTypeError zamienia się w czytelny komunikat i kod wyjścia 2,
    jak błąd walidacji w komendzie Artisana.
    """
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"musi być co najmniej 1, podano {number}")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="llm-compare",
        description="Wysyła to samo pytanie do kilku modeli LLM i porównuje wyniki.",
    )
    # Argument bez "--" jest pozycyjny i wymagany: llm-compare "Pytanie?"
    parser.add_argument("question", help="pytanie wysyłane do wszystkich modeli")
    parser.add_argument(
        "--temperature",
        type=float,
        default=0.0,
        help="temperatura próbkowania (domyślnie 0)",
    )
    parser.add_argument(
        "--repeat",
        type=positive_int,
        default=1,
        help="ile rund wykonać po kolei (domyślnie 1)",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    """Uruchamia porównanie.

    argv = None oznacza: weź argumenty z linii komend (sys.argv).
    Podanie listy pozwala wywołać main() w teście bez terminala.
    """
    args = build_parser().parse_args(argv)

    # asyncio.run() uruchamia pętlę zdarzeń i czeka na wynik funkcji async.
    # To jedyne miejsce w programie, gdzie kod synchroniczny przechodzi
    # w asynchroniczny - dalej wszystko idzie przez await.
    run = asyncio.run(
        run_all(
            question=args.question,
            temperature=args.temperature,
            repeat=args.repeat,
        )
    )

    print_table(run)

    json_path, markdown_path = save_results(run)
    print()
    print(f"Zapisano: {json_path}")
    print(f"Zapisano: {markdown_path}")
