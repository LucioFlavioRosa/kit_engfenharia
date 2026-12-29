from app.ui import message


def test_total():
    assert message(7) == "14"
    assert message(9) == "18"
