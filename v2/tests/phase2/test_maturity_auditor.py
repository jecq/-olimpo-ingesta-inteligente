from __future__ import annotations

from decimal import Decimal

from v2.workers.auditor.engine import PRIORITY_ORDER, evaluate_digital_maturity


def test_auditor_nivel_0_all_missing_deterministic_totals():
    res = evaluate_digital_maturity({})
    assert res.template_version == "MASTER-AUDIT-2026-Q4"
    assert res.automation_score == 0
    assert res.maturity_level == "NIVEL_0_ANALOGICO_PURO"
    assert set(res.missing_channels) == {
        "website",
        "ecommerce",
        "facebook",
        "instagram",
        "tiktok",
        "whatsapp_business",
        "catalog",
        "google_maps",
        "digital_payments",
    }
    # HIGH = 79 + 149 + 99 + 69 = 396.00; Total all = 661.00; 15% desc -> 561.85
    assert res.partial_pen == Decimal("396.00")
    assert res.integral_pen == Decimal("561.85")

    priorities = [PRIORITY_ORDER[s["priority"]] for s in res.recommended_services]
    assert priorities == sorted(priorities)


def test_auditor_levels_1_2_and_3_exact_weights():
    # Nivel 1 (score = 35): has_website (12) + has_whatsapp (7) + has_physical_address (4) + has_structured_catalog (12)
    n1 = evaluate_digital_maturity(
        {
            "has_website": True,
            "has_whatsapp": True,
            "has_physical_address": True,
            "has_structured_catalog": True,
        }
    )
    assert n1.automation_score == 35
    assert n1.maturity_level == "NIVEL_1_PRESENCIA_INFORMAL"
    assert "website" not in n1.missing_channels
    assert "whatsapp_business" in n1.missing_channels  # falta has_whatsapp_business (false)

    # Nivel 2 (score = 58): 35 + has_ecommerce (8) + has_facebook_fanpage (7) + has_visible_prices (8)
    n2 = evaluate_digital_maturity(
        {
            "has_website": True,
            "has_whatsapp": True,
            "has_physical_address": True,
            "has_structured_catalog": True,
            "has_ecommerce": True,
            "has_facebook_fanpage": True,
            "has_visible_prices": True,
        }
    )
    assert n2.automation_score == 58
    assert n2.maturity_level == "NIVEL_2_COMERCIO_SEMIDIGITAL"
    assert "ecommerce" not in n2.missing_channels
    assert "catalog" not in n2.missing_channels

    # Nivel 3 (score = 100): todo presente -> 0 brechas y S/ 0.00
    all_true = {
        "has_website": True,
        "has_ecommerce": True,
        "has_facebook_fanpage": True,
        "has_instagram": True,
        "has_tiktok": True,
        "has_whatsapp": True,
        "has_whatsapp_business": True,
        "has_structured_catalog": True,
        "has_visible_prices": True,
        "has_physical_address": True,
        "has_google_maps_pin": True,
        "accepts_yape_or_plin": True,
        "has_verified_gateway_or_antifraud": True,
    }
    n3 = evaluate_digital_maturity(all_true)
    assert n3.automation_score == 100
    assert n3.maturity_level == "NIVEL_3_DIGITAL_AVANZADO"
    assert n3.missing_channels == []
    assert n3.recommended_services == []
    assert n3.partial_pen == Decimal("0.00")
    assert n3.integral_pen == Decimal("0.00")
