"""ID numbers typed in chat are taken out; phones, postcodes, dates and years stay
(docs/decisions/whatsapp-boundary.md). Every number here is made up."""

from __future__ import annotations

import pytest

from screening.agent.redaction import ID_REMOVED, has_id_number, redact, redact_all


@pytest.mark.parametrize(
    ("text", "secret"),
    [
        ("Sí, soy española, mi DNI es 00000000T", "00000000"),
        ("si soy española dni 00000000t", "00000000"),
        ("12.345.678-Z", "345"),
        ("12 345 678 Z", "345"),
        ("es 12345678 Z vale?", "12345678"),
        ("mi dni es el 12345678", "12345678"),
        ("DNI: 12345678", "12345678"),
        ("DNI número 12 34 56 78 Z", "34"),
        ("12345678 es mi DNI", "12345678"),
        ("tengo NIE X1234567L", "1234567"),
        ("x-1234567-l", "1234567"),
        ("Y 1.234.567 X", "234"),
        ("my NIE is Z7654321", "7654321"),
        ("mi CURP es GOMC900515HDFRRL09", "900515"),
        ("gomc900515hdfrrl09", "900515"),
        ("mi clave de elector GMRRCR90051509H100", "900515"),
        ("GMRRCR90051509H100", "900515"),
        ("INE 1234567890123", "1234567890123"),
        ("mi ine es 123456789", "123456789"),
        ("RFC GOMC900515AB1", "900515"),
        ("pasaporte PAB123456", "123456"),
        ("PAB123456", "123456"),
        ("G12345678", "12345678"),
        ("my passport number is 123456789", "123456789"),
        ("mi licencia es la número A12345678", "12345678"),
        ("carnet de conducir número 123456789", "123456789"),
        ("licencia de manejo: 987654321", "987654321"),
        ("my driving licence number is MORGA657054", "657054"),
        ("número de la seguridad social 281234567840", "281234567840"),
        ("my ID is 12345678", "12345678"),
        # The number typed other common ways
        ("licencia de conducir 12345678", "12345678"),
        ("licencia 12345678", "12345678"),
        ("driver license A1234567", "1234567"),
        ("NSS 28/12345678/40", "12345678"),
        ("NSS 28 1234567890", "1234567890"),
        ("mi número de seguro social es 12345678901", "12345678901"),
        ("seguro social 12345678901", "12345678901"),
        ("dni12345678Z", "12345678"),
        ("dni12345678", "12345678"),
        ("nieX1234567L", "1234567"),
        ("12345678 - Z", "12345678"),
        ("12345678  Z", "12345678"),
        ("12345678\u00a0Z", "12345678"),
        ("12345678.Z", "12345678"),
        ("_12345678Z_", "12345678"),
        ("DNI (12345678)", "12345678"),
        ("DNI. 12345678", "12345678"),
        ("DNI, 12345678", "12345678"),
        ("*DNI* 12345678", "12345678"),
        ("D.N.I. 12345678", "12345678"),
        ("DNI/NIE 12345678", "12345678"),
        ("mi DNI español es este: 12345678", "12345678"),
        ("pasaporte PAA 123456", "123456"),
        ("PAA-123456", "123456"),
        ("rfc GARC-850101-AB1", "850101"),
        ("RFC: GARC 850101 AB1", "850101"),
        # Nine digits can be an INE or a passport, so with nothing between it goes
        ("mi ine es 612345678", "612345678"),
        ("pasaporte núm. 612345678", "612345678"),
    ],
)
def test_an_id_number_is_removed(text: str, secret: str):
    clean = redact(text)
    assert secret not in clean
    assert ID_REMOVED in clean
    assert has_id_number(text)
    assert redact(clean) == clean


@pytest.mark.parametrize(
    "text",
    [
        "600000014",
        "+34 600 000 014",
        "600 000 014 y vivo en Madrid",
        "mi móvil es el 600000014 a partir de las 5",
        "+52 55 1234 5678",
        "5512345678",
        "521 55 1234 5678 es mi whatsapp",
        "tel600000",
        "no tengo el DNI a mano, mi teléfono es 600000014",
        "DNI sí, y mi número de móvil es 600000014",
        "28013",
        "CP 28013 Madrid",
        "vivo en el 06700, Roma Norte",
        "tengo DNI español, 28013",
        "tengo el carnet B, 28013",
        "carnet A1, 28013",
        "licencia es A2, 06700",
        "el 15/03/2027",
        "15-03-2027",
        "15.03.2027 a las 9",
        "15032027",
        "15012027 y luego libre",
        "mar152027",
        "desde 2019",
        "tengo el carnet B desde 2015",
        "carnet de conducir desde el 15-03-2019",
        "DNI caduca en 2028",
        "el DNI 15-03-2028 caduca",
        "2 años en Glovo y 6 meses en Uber Eats",
        "moto de 125cc",
        "nací en 1998, tengo 28 años",
        "lunes y miércoles de 12 a 16",
        "María García López",
        "tengo permiso para trabajar",
        # A phone or a date after a document word
        "tengo DNI, 612345678 es mi móvil",
        "con NIE, 612 34 56 78",
        "tengo NIE. 612 345 678",
        "tengo DNI - 612345678",
        "INE, 5512345678",
        "tengo INE, 55 1234 5678",
        "tengo licencia, 5512345678",
        "carnet B y mi móvil es 612345678",
        "tengo carnet 612345678",
        "pasaporte: 2027-01-15",
        "mi dni es de 2027-01-15",
        "DNI 15/03/2028",
        "alta en la seguridad social 15/03/2019 2 años",
        "carnet 15012020",
        "sep-150127",
    ],
)
def test_phones_postcodes_dates_and_years_stay(text: str):
    assert redact(text) == text


def test_only_the_number_goes_and_the_answer_stays():
    assert redact("Sí, mi DNI es 00000000T, CP 28013, tel 600000014") == (
        f"Sí, mi DNI es {ID_REMOVED}, CP 28013, tel 600000014"
    )


def test_a_postcode_right_after_the_number_stays():
    assert redact("DNI 12345678 28013").endswith(" 28013")


def test_every_string_inside_json_data_is_covered():
    data = {"items": [{"words": "DNI 00000000T", "n": 3}], "note": None}
    assert redact_all(data) == {"items": [{"words": f"DNI {ID_REMOVED}", "n": 3}], "note": None}
