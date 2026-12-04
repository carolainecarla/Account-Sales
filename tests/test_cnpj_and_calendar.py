from datetime import date

import pytest

from fiscal_receipts import cnpj
from fiscal_receipts.domain import Obligation, Period
from fiscal_receipts.fiscal_calendar import delivery_deadline, periods_to_check


@pytest.mark.parametrize("value", ["11.222.333/0001-81", "11222333000181", "12.ABC.345/01DE-35", "12abc34501de35"])
def test_valid_cnpjs(value):
    assert cnpj.is_valid(value)


@pytest.mark.parametrize("value", ["11.222.333/0001-80", "00000000000000", "12ABC34501DE36", "123", "12ABC34501DEAB", ""])
def test_invalid_cnpjs(value):
    assert not cnpj.is_valid(value)


def test_helpers():
    assert cnpj.fmt("12ABC34501DE35") == "12.ABC.345/01DE-35"
    assert cnpj.root("11.222.333/0001-81") == "11222333"
    assert cnpj.with_check_digits("112223330001") == "11222333000181"
    with pytest.raises(cnpj.InvalidCNPJ):
        cnpj.validate("11.222.333/0001-80")


def test_period_parse_and_navigation():
    p = Period.parse("2026-01")
    assert str(p.previous()) == "2025-12"
    assert p.end == date(2026, 1, 31)
    assert str(Period.parse("2025")) == "2025" and Period.parse("2025").is_annual
    with pytest.raises(ValueError):
        Period.parse("2026-13")


def test_deadlines():
    assert delivery_deadline(Obligation.EFD_REINF, Period(2026, 10)) == date(2026, 11, 15)
    assert delivery_deadline(Obligation.EFD_ICMS_IPI, Period(2026, 1)) == date(2026, 2, 25)
    # 10º dia útil de dezembro/2026 (seg 01/12 ... ) -> 14/12/2026
    assert delivery_deadline(Obligation.EFD_CONTRIBUICOES, Period(2026, 10)) == date(2026, 12, 14)
    # ECD 2025: último dia útil de junho/2026 = 30/06/2026 (terça)
    assert delivery_deadline(Obligation.ECD, Period(2025)) == date(2026, 6, 30)
    # ECF 2025: último dia útil de julho/2026 = 31/07/2026 (sexta)
    assert delivery_deadline(Obligation.ECF, Period(2025)) == date(2026, 7, 31)
    with pytest.raises(ValueError):
        delivery_deadline(Obligation.ECD, Period(2025, 1))


def test_periods_to_check():
    monthly = periods_to_check(Obligation.EFD_REINF, date(2026, 12, 4), lookback_months=3)
    assert [str(p) for p in monthly] == ["2026-11", "2026-10", "2026-09"]
    annual = periods_to_check(Obligation.ECF, date(2026, 12, 4), lookback_years=2)
    assert [str(p) for p in annual] == ["2025", "2024"]
