from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any, Dict, List

from app.schemas import ClassificationResult, MerchantProfile


def _normalize_text(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value or "")
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.lower().strip()


class TaxonomyService:
    """Carga taxonomy.json, construye el contexto del prompt y valida el target_saas."""

    def __init__(self, taxonomy_path: str | Path) -> None:
        self.path = Path(taxonomy_path)
        self.data: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        if not self.path.exists():
            raise FileNotFoundError(f"Archivo taxonomy.json no encontrado en: {self.path}")
        return json.loads(self.path.read_text(encoding="utf-8"))

    @property
    def fallback_saas(self) -> str:
        return str(self.data.get("default_fallback_saas", "OptiCore"))

    @property
    def verticals(self) -> List[Dict[str, Any]]:
        return list(self.data.get("saas_verticals", []))

    @property
    def valid_saas_names(self) -> List[str]:
        return [v["target_saas"] for v in self.verticals]

    def build_prompt_context(self) -> str:
        lines = [
            f"Taxonomía oficial eOlimpo Enterprise (fallback por defecto: {self.fallback_saas}):"
        ]
        for vertical in self.verticals:
            cats = ", ".join(vertical.get("categories", []))
            lines.append(
                f"- {vertical['target_saas']} ({vertical['sector']}): {vertical['description']} "
                f"Categorías: [{cats}]."
            )
        return "\n".join(lines)

    def resolve_classification(
        self,
        raw: ClassificationResult,
        merchant: MerchantProfile,
    ) -> ClassificationResult:
        """Valida que target_saas pertenezca a taxonomy.json y refuerza el enrutamiento por palabras clave."""
        vertical_by_key = {
            _normalize_text(v["target_saas"]): v for v in self.verticals
        }

        candidate_key = _normalize_text(raw.target_saas)
        if candidate_key in vertical_by_key:
            matched = vertical_by_key[candidate_key]
            return ClassificationResult(
                sector=raw.sector or matched["sector"],
                category=raw.category or (matched["categories"][0] if matched.get("categories") else "General"),
                subcategory=raw.subcategory or raw.category or "General",
                target_saas=matched["target_saas"],
                confidence_score=round(max(0.0, min(1.0, float(raw.confidence_score))), 3),
                reasoning=raw.reasoning,
            )

        # Fallback por coincidencia de keywords sobre perfil + clasificación propuesta
        corpus = _normalize_text(
            " ".join(
                filter(
                    None,
                    [
                        merchant.commercial_name,
                        merchant.legal_name,
                        merchant.tagline,
                        raw.sector,
                        raw.category,
                        raw.subcategory,
                    ],
                )
            )
        )

        best_vertical = None
        best_hits = 0
        for vertical in self.verticals:
            if vertical["target_saas"] == self.fallback_saas:
                continue
            hits = sum(1 for kw in vertical.get("keywords", []) if _normalize_text(kw) in corpus)
            if hits > best_hits:
                best_hits = hits
                best_vertical = vertical

        if best_vertical and best_hits > 0:
            return ClassificationResult(
                sector=raw.sector or best_vertical["sector"],
                category=raw.category or best_vertical["categories"][0],
                subcategory=raw.subcategory or raw.category or "General",
                target_saas=best_vertical["target_saas"],
                confidence_score=round(max(0.65, min(0.95, float(raw.confidence_score))), 3),
                reasoning=raw.reasoning or f"Mapeado automáticamente a {best_vertical['target_saas']} por coincidencia sectorial.",
            )

        fallback_entry = vertical_by_key.get(_normalize_text(self.fallback_saas), {})
        return ClassificationResult(
            sector=raw.sector or fallback_entry.get("sector", "Servicios Generales y Comercio Diverso"),
            category=raw.category or "Otros Negocios",
            subcategory=raw.subcategory or "Comercio General",
            target_saas=self.fallback_saas,
            confidence_score=round(min(float(raw.confidence_score), 0.72), 3),
            reasoning=raw.reasoning or f"Sin vertical especializada exacta; enrutado al fallback {self.fallback_saas}.",
        )
