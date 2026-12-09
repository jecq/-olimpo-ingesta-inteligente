from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from app.schemas import (
    ClassificationResult,
    DigitalGapsAudit,
    IntegralPackageQuote,
    MerchantProfile,
    ModularServiceItem,
)


ASSET_ORDER = ["website", "ecommerce", "facebook", "instagram", "tiktok"]


class DigitalAuditService:
    """Evalúa brechas digitales y genera cotización modular/integral en PEN desde tarifario.json."""

    def __init__(self, tarifario_path: str | Path) -> None:
        self.path = Path(tarifario_path)
        self.data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if not self.path.exists():
            raise FileNotFoundError(f"Archivo tarifario.json no encontrado en: {self.path}")
        return json.loads(self.path.read_text(encoding="utf-8"))

    def evaluate(
        self,
        merchant: MerchantProfile,
        classification: ClassificationResult,
    ) -> DigitalGapsAudit:
        assets_cfg: Dict[str, Any] = self.data["digital_assets"]
        pkg_cfg: Dict[str, Any] = self.data["integral_package"]
        symbol: str = self.data.get("currency_symbol", "S/")
        currency: str = self.data.get("currency", "PEN")
        tax_note: str = self.data.get("tax_note", "Precios en PEN, no incluyen IGV.")

        presence_map = {
            "website": bool(merchant.website and merchant.website.strip()),
            "ecommerce": bool(merchant.has_ecommerce_signal),
            "facebook": bool(merchant.social_media.facebook and merchant.social_media.facebook.strip()),
            "instagram": bool(merchant.social_media.instagram and merchant.social_media.instagram.strip()),
            "tiktok": bool(merchant.social_media.tiktok and merchant.social_media.tiktok.strip()),
        }

        present_assets = [key for key in ASSET_ORDER if presence_map[key]]
        missing_assets = [key for key in ASSET_ORDER if not presence_map[key]]

        digital_maturity_score = int(round((len(present_assets) / float(len(ASSET_ORDER))) * 100))

        modular_items: List[ModularServiceItem] = []
        for key in missing_assets:
            cfg = assets_cfg[key]
            modular_items.append(
                ModularServiceItem(
                    asset_key=key,
                    code=cfg["code"],
                    name=cfg["name"],
                    short_label=cfg["short_label"],
                    description=cfg["description"],
                    setup_pen=float(cfg["setup_pen"]),
                    monthly_maintenance_pen=float(cfg["monthly_maintenance_pen"]),
                    priority=int(cfg.get("priority", 2)),
                )
            )

        modular_items.sort(key=lambda item: (item.priority, item.code))

        partial_setup = round(sum(item.setup_pen for item in modular_items), 2)
        partial_monthly = round(sum(item.monthly_maintenance_pen for item in modular_items), 2)

        # Ahorro comparando el paquete integral contra la suma total de los 5 servicios incluidos
        full_bundle_setup = sum(
            float(assets_cfg[k]["setup_pen"]) for k in pkg_cfg["included_assets"] if k in assets_cfg
        )
        full_bundle_monthly = sum(
            float(assets_cfg[k]["monthly_maintenance_pen"])
            for k in pkg_cfg["included_assets"]
            if k in assets_cfg
        )

        pkg_setup = float(pkg_cfg["setup_pen"])
        pkg_monthly = float(pkg_cfg["monthly_maintenance_pen"])

        integral_package = IntegralPackageQuote(
            code=pkg_cfg["code"],
            name=pkg_cfg["name"],
            description=pkg_cfg["description"],
            included_assets=list(pkg_cfg["included_assets"]),
            setup_pen=pkg_setup,
            monthly_maintenance_pen=pkg_monthly,
            setup_savings_pen=round(max(0.0, full_bundle_setup - pkg_setup), 2),
            monthly_savings_pen=round(max(0.0, full_bundle_monthly - pkg_monthly), 2),
        )

        min_for_integral = int(pkg_cfg.get("min_missing_assets_to_recommend", 3))
        if not missing_assets:
            recommended_option = "none"
        elif len(missing_assets) >= min_for_integral or partial_setup >= pkg_setup:
            recommended_option = "integral"
        else:
            recommended_option = "modular"

        pitch = self._build_whatsapp_pitch(
            merchant=merchant,
            classification=classification,
            missing_items=modular_items,
            partial_setup=partial_setup,
            partial_monthly=partial_monthly,
            integral=integral_package,
            recommended=recommended_option,
            symbol=symbol,
        )

        return DigitalGapsAudit(
            currency=currency,
            currency_symbol=symbol,
            tax_note=tax_note,
            digital_maturity_score=digital_maturity_score,
            present_assets=present_assets,
            missing_assets=missing_assets,
            modular_items=modular_items,
            partial_quote_total_setup_pen=partial_setup,
            partial_quote_monthly_pen=partial_monthly,
            integral_package=integral_package,
            recommended_option=recommended_option,
            whatsapp_pitch_text=pitch,
        )

    def _build_whatsapp_pitch(
        self,
        merchant: MerchantProfile,
        classification: ClassificationResult,
        missing_items: List[ModularServiceItem],
        partial_setup: float,
        partial_monthly: float,
        integral: IntegralPackageQuote,
        recommended: str,
        symbol: str,
    ) -> str:
        business = merchant.commercial_name or "su negocio"
        if not missing_items:
            return (
                f"Hola equipo de *{business}* 👋\n"
                f"Desde *eOlimpo Enterprise* digitalizamos su tarjeta de negocio y los pre-clasificamos en *{classification.target_saas}*.\n"
                f"¡Excelente! Ya cuentan con sus principales canales digitales. Podemos potenciarlos con su *Tarjeta Viva + Mini-Tienda integrada*."
            )

        missing_lines = "\n".join(
            f"• {item.short_label}: {symbol} {item.setup_pen:,.2f} (mant. {symbol} {item.monthly_maintenance_pen:,.2f}/mes)"
            for item in missing_items
        )

        if recommended == "integral":
            rec_block = (
                f"⭐ *Opción Recomendada — {integral.name}:*\n"
                f"Implementación única: *{symbol} {integral.setup_pen:,.2f}* (ahorra {symbol} {integral.setup_savings_pen:,.2f})\n"
                f"Mantenimiento mensual: *{symbol} {integral.monthly_maintenance_pen:,.2f}/mes*"
            )
        else:
            rec_block = (
                f"⭐ *Opción Recomendada — Plan Modular a Medida:*\n"
                f"Implementación única: *{symbol} {partial_setup:,.2f}*\n"
                f"Mantenimiento mensual: *{symbol} {partial_monthly:,.2f}/mes*"
            )

        return (
            f"Hola *{business}* 👋\n"
            f"Soy asesor de *eOlimpo Enterprise*. Acabamos de convertir su tarjeta física en una *Tarjeta Viva interactiva* "
            f"y la preparamos para el ecosistema *{classification.target_saas}*.\n\n"
            f"🔎 *Oportunidades digitales detectadas:*\n"
            f"{missing_lines}\n\n"
            f"{rec_block}\n\n"
            f"¿Le gustaría activar hoy su Tarjeta Viva con pedidos directos por WhatsApp y Yape/Plin?"
        )
