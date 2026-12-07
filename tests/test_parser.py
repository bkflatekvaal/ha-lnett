from datetime import date
from pathlib import Path
import importlib.util
import sys

import pytest

MODULE = Path(__file__).parents[1] / "custom_components" / "lnett" / "parser.py"
spec = importlib.util.spec_from_file_location("lnett_parser", MODULE)
parser = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = parser
spec.loader.exec_module(parser)


def test_parse_2026_fixture():
    html = (Path(__file__).parent / "fixtures" / "lnett_2026.html").read_text(encoding="utf-8")
    data = parser.parse_tariffs(html, as_of=date(2026, 12, 6))
    assert data.valid_from.isoformat() == "2026-01-01"
    assert data.energy_day == 32
    assert data.energy_night_weekend == 17
    assert data.consumption_tax == 8.91
    assert data.enova_fee == 1.25
    assert data.capacity["0-2"] == 150
    assert data.capacity["5-10"] == 400
    assert data.capacity["20-25"] == 1150


def test_parse_dynamic_capacity_tiers():
    html = (Path(__file__).parent / "fixtures" / "lnett_2026.html").read_text(encoding="utf-8")
    html = html.replace(
        "Kapasitetsledd 2 - 5 kW</td><td>250 kr/mnd",
        "Kapasitetsledd 2,5 - 6 kW</td><td>275 kr/mnd",
    ).replace(
        "</table>",
        "<tr><td>Kapasitetsledd 25 – 50 kW</td><td>1600 kr/mnd</td><td>1280 kr/mnd</td></tr></table>",
    )

    data = parser.parse_tariffs(html, as_of=date(2026, 12, 6))

    assert "2-5" not in data.capacity
    assert data.capacity["2.5-6"] == 275
    assert data.capacity["25-50"] == 1600


def _price_lists():
    html = (Path(__file__).parent / "fixtures" / "lnett_2026.html").read_text(encoding="utf-8")
    current = html.split("<p>", 1)[1].split("</body>", 1)[0]
    current = "<p>" + current
    future = (
        current.replace("01.01.2026", "01.01.2027")
        .replace("400 kr/mnd", "440 kr/mnd")
        .replace(">32 øre/kWh", ">34,50 øre/kWh")
        .replace(">17 øre/kWh", ">19,50 øre/kWh")
        .replace(">8,91 øre/kWh", ">9,15 øre/kWh (ikke vedtatt)")
        .replace("</table>", "<tr><td>Kapasitetsledd 25 - 50 kW</td>"
                 "<td>2365 kr/mnd</td><td>1892 kr/mnd</td></tr></table>")
    )
    return current, future


@pytest.mark.parametrize("newest_first", [True, False])
def test_dated_price_lists_switch_at_new_year(newest_first):
    current, future = _price_lists()
    html = future + current if newest_first else current + future
    december = parser.parse_tariffs(html, as_of=date(2026, 12, 31))
    january = parser.parse_tariffs(html, as_of=date(2027, 1, 1))

    assert december.valid_from == date(2026, 1, 1)
    assert (december.energy_day, december.energy_night_weekend) == (32, 17)
    assert december.consumption_tax == 8.91
    assert december.capacity["5-10"] == 400
    assert "25-50" not in december.capacity
    assert january.valid_from == date(2027, 1, 1)
    assert (january.energy_day, january.energy_night_weekend) == (34.5, 19.5)
    assert january.consumption_tax == 9.15
    assert january.capacity["5-10"] == 440
    assert january.capacity["25-50"] == 2365


def test_future_only_price_list_is_not_used_early():
    _, future = _price_lists()
    with pytest.raises(ValueError, match="No published tariff is effective"):
        parser.parse_tariffs(future, as_of=date(2026, 12, 31))


def test_incomplete_active_price_list_does_not_borrow_future_rows():
    current, future = _price_lists()
    current = current.replace("Energiledd, dag", "Missing")
    with pytest.raises(ValueError, match="Could not find tariff value"):
        parser.parse_tariffs(current + future, as_of=date(2026, 12, 31))
