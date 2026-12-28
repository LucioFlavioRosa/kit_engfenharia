"""A alteração do arquivo simula uma regressão no serviço de teste descartável."""

from pathlib import Path


def test_price():
    assert int(Path(__file__).with_name("value.txt").read_text()) == 14


if __name__ == "__main__":
    test_price()
