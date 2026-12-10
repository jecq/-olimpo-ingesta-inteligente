from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

DEFAULT_TEMPLATE_PATH = (
    Path(__file__).resolve().parents[3] / "schemas" / "v2" / "master_audit_template.json"
)
PRIORITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


@dataclass
class AuditEvaluationResult:
    template_version: str
    currency: str
    automation_score: int
    maturity_level: str
    checklist: dict[str, bool]
    missing_channels: list[str]
    recommended_services: list[dict[str, Any]]
    partial_pen: Decimal
    integral_pen: Decimal
    integral_discount_pct: int


@lru_cache(maxsize=4)
def load_master_audit_template(template_path: str | None = None) -> dict[str, Any]:
    target = Path(template_path) if template_path else DEFAULT_TEMPLATE_PATH
    return json.loads(target.read_text(encoding="utf-8"))


def _quantize_pen(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def evaluate_digital_maturity(
    evidence: dict[str, bool],
    *,
    template_path: str | None = None,
) -> AuditEvaluationResult:
    """Calcula madurez digital y propuesta comercial en PEN 100% determinista desde plantilla."""
    template = load_master_audit_template(template_path)
    axes: list[dict[str, Any]] = template["axes"]
    bands: list[dict[str, Any]] = template["maturity_bands"]
    service_catalog: dict[str, dict[str, Any]] = template["service_catalog"]
    discount_pct = int(template.get("integral_bundle_discount_pct", 0))

    checklist: dict[str, bool] = {}
    score = 0
    missing_channels: list[str] = []
    seen_channels: set[str] = set()
    needed_service_codes: list[str] = []
    seen_services: set[str] = set()

    for axis in axes:
        for chk in axis["checks"]:
            key = str(chk["key"])
            passed = bool(evidence.get(key, False))
            checklist[key] = passed
            if passed:
                score += int(chk["points"])
            else:
                channel = str(chk["missing_channel"])
                if channel not in seen_channels:
                    seen_channels.add(channel)
                    missing_channels.append(channel)
                svc_code = str(chk["service_code"])
                if svc_code not in seen_services and svc_code in service_catalog:
                    seen_services.add(svc_code)
                    needed_service_codes.append(svc_code)

    score = max(0, min(100, score))

    maturity_level = str(bands[0]["level"])
    for band in bands:
        if int(band["min"]) <= score <= int(band["max"]):
            maturity_level = str(band["level"])
            break

    raw_services: list[dict[str, Any]] = []
    for svc_code in needed_service_codes:
        meta = service_catalog[svc_code]
        raw_services.append(
            {
                "service_code": svc_code,
                "name": str(meta["name"]),
                "priority": str(meta["priority"]).upper(),
                "reference_price_pen": float(meta["reference_price_pen"]),
                "reason": str(meta["reason"]),
            }
        )

    recommended_services = sorted(
        raw_services,
        key=lambda item: PRIORITY_ORDER.get(item["priority"], 99),
    )

    partial_sum = sum(
        (
            Decimal(str(s["reference_price_pen"]))
            for s in recommended_services
            if s["priority"] == "HIGH"
        ),
        Decimal("0.00"),
    )
    full_sum = sum(
        (Decimal(str(s["reference_price_pen"])) for s in recommended_services),
        Decimal("0.00"),
    )
    discount_factor = Decimal(100 - discount_pct) / Decimal(100)

    return AuditEvaluationResult(
        template_version=str(template["template_version"]),
        currency=str(template.get("currency", "PEN")),
        automation_score=score,
        maturity_level=maturity_level,
        checklist=checklist,
        missing_channels=missing_channels,
        recommended_services=recommended_services,
        partial_pen=_quantize_pen(partial_sum),
        integral_pen=_quantize_pen(full_sum * discount_factor),
        integral_discount_pct=discount_pct,
    )
