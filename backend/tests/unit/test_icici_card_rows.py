"""ICICI statements group rows under a masked card header; each row keeps its card."""

from decimal import Decimal

from app.parsers.icici import ICICIStatementParser

TEXT = "\n".join(
    [
        "ICICI Bank Credit Card GST Number: 27AAACI1195H3ZK",
        "4035XXXXXXXX9003",
        "29/08/2026 14065983074 BBPS Payment received 0 880.00 CR",
        "5241XXXXXXXX4001",
        "16/08/2026 13998047373 SPOTIFYINDIA MUMBAI IN 7 799.00",
        "16/08/2026 13998234798 HOLIDAY INN FO 4 MUMBAI IN 222 11,104.98",
        "6528XXXXXXXX5009",
        "23/08/2026 14026430928 UPI-660120819961-Make My Trip IN 154 7,719.19",
    ]
)


def test_each_row_takes_the_card_header_it_sits_under() -> None:
    parsed = ICICIStatementParser().parse(TEXT)
    by_desc = {t.description.split()[0]: t for t in parsed.transactions}
    assert by_desc["BBPS"].card_last_four == "9003"
    assert by_desc["SPOTIFYINDIA"].card_last_four == "4001"
    assert by_desc["HOLIDAY"].card_last_four == "4001"
    assert by_desc["UPI-660120819961-Make"].card_last_four == "5009"
    assert by_desc["SPOTIFYINDIA"].amount == Decimal("799.00")
