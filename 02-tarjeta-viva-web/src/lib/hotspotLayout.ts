import type { HotspotType, InteractiveHotspot } from "@/types/ingestion";

interface RectPct {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface PlacedHotspotLayout {
  hotspot: InteractiveHotspot;
  index: number;
  zone: RectPct;
  badge: RectPct;
  compact: boolean;
}

const BADGE_LABEL_BY_TYPE: Record<HotspotType, string> = {
  whatsapp: "WhatsApp",
  phone: "Llamar",
  email: "Email",
  web: "Web",
  social: "Red",
  qr: "QR",
  location: "Mapa",
  product: "Comprar",
};

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value));
}

function rectsOverlap(a: RectPct, b: RectPct, pad = 1.0): boolean {
  return (
    a.x - pad < b.x + b.w &&
    a.x + a.w + pad > b.x &&
    a.y - pad < b.y + b.h &&
    a.y + a.h + pad > b.y
  );
}

function overlapArea(a: RectPct, b: RectPct): number {
  const xOverlap = Math.max(0, Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x));
  const yOverlap = Math.max(0, Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y));
  return xOverlap * yOverlap;
}

function boxDistance(badge: RectPct, zone: RectPct): number {
  const bx = badge.x + badge.w / 2;
  const by = badge.y + badge.h / 2;
  const cx = clamp(bx, zone.x, zone.x + zone.w);
  const cy = clamp(by, zone.y, zone.y + zone.h);
  return Math.hypot(bx - cx, by - cy);
}

/**
 * Calcula posiciones no superpuestas para las etiquetas de hotspots sobre la tarjeta,
 * evitando apilamientos y minimizando la obstrucción de teléfonos, direcciones y productos.
 */
export function computeHotspotBadgeLayout(
  hotspots: InteractiveHotspot[]
): PlacedHotspotLayout[] {
  if (!hotspots.length) return [];

  const items = hotspots.map((hotspot, originalIndex) => {
    const [ymin, xmin, ymax, xmax] = hotspot.bbox;
    const x = clamp(xmin / 10, 0, 96);
    const y = clamp(ymin / 10, 0, 96);
    const w = clamp(Math.max(5.5, (xmax - xmin) / 10), 5.5, 100 - x);
    const h = clamp(Math.max(4.5, (ymax - ymin) / 10), 4.5, 100 - y);
    return {
      hotspot,
      originalIndex,
      zone: { x, y, w, h },
    };
  });

  // Detecta densidad de vecinos cercanos para compactar insignias en zonas apretadas
  const neighborCounts = items.map((item, idx) => {
    let close = 0;
    for (let j = 0; j < items.length; j++) {
      if (idx === j) continue;
      if (rectsOverlap(item.zone, items[j].zone, 7.5)) {
        close++;
      }
    }
    return close;
  });

  // Orden determinístico de arriba hacia abajo y de izquierda a derecha
  const orderedIndices = items
    .map((_, idx) => idx)
    .sort((a, b) => {
      const dy = items[a].zone.y - items[b].zone.y;
      if (Math.abs(dy) > 3.5) return dy;
      return items[a].zone.x - items[b].zone.x;
    });

  const placedBadges: RectPct[] = [];
  const results = new Array<PlacedHotspotLayout>(items.length);

  for (const idx of orderedIndices) {
    const { hotspot, originalIndex, zone } = items[idx];
    const neighbors = neighborCounts[idx];
    const isTinyZone = zone.w < 13 || zone.h < 7.5;
    const compact = isTinyZone || neighbors >= 2 || items.length >= 7;

    const labelText = BADGE_LABEL_BY_TYPE[hotspot.type] || hotspot.type;
    const badgeH = compact ? 5.6 : 6.2;
    const badgeW = compact
      ? 6.4
      : clamp(labelText.length * 1.35 + 6.2, 11.5, 22);

    const gap = 0.9;
    const stepY = badgeH + 1.1;
    const stepX = Math.max(badgeW * 0.65, 5.5);

    // Candidatos prioritarios alrededor del perímetro (fuera del centro de texto/producto)
    const rawCandidates: Array<{ x: number; y: number }> = [
      // Borde superior externo (izquierda / derecha / centro)
      { x: zone.x, y: zone.y - badgeH - gap },
      { x: zone.x + zone.w - badgeW, y: zone.y - badgeH - gap },
      { x: zone.x + (zone.w - badgeW) / 2, y: zone.y - badgeH - gap },
      // Borde inferior externo
      { x: zone.x, y: zone.y + zone.h + gap },
      { x: zone.x + zone.w - badgeW, y: zone.y + zone.h + gap },
      { x: zone.x + (zone.w - badgeW) / 2, y: zone.y + zone.h + gap },
      // Laterales externos (derecha / izquierda)
      { x: zone.x + zone.w + gap, y: zone.y },
      { x: zone.x + zone.w + gap, y: zone.y + zone.h - badgeH },
      { x: zone.x - badgeW - gap, y: zone.y },
      { x: zone.x - badgeW - gap, y: zone.y + zone.h - badgeH },
      // Escalonamiento progresivo en Y y X para grupos apilados
      { x: zone.x + stepX, y: zone.y - badgeH - gap },
      { x: zone.x - stepX, y: zone.y - badgeH - gap },
      { x: zone.x + stepX, y: zone.y + zone.h + gap },
      { x: zone.x - stepX, y: zone.y + zone.h + gap },
      { x: zone.x, y: zone.y - badgeH - gap - stepY },
      { x: zone.x + zone.w - badgeW, y: zone.y - badgeH - gap - stepY },
      { x: zone.x, y: zone.y + zone.h + gap + stepY },
      { x: zone.x + zone.w - badgeW, y: zone.y + zone.h + gap + stepY },
      { x: zone.x + zone.w + gap, y: zone.y - stepY },
      { x: zone.x + zone.w + gap, y: zone.y + stepY },
      { x: zone.x - badgeW - gap, y: zone.y - stepY },
      { x: zone.x - badgeW - gap, y: zone.y + stepY },
      // Esquinas internas discretas como último recurso
      { x: zone.x + zone.w - badgeW - 0.5, y: zone.y + 0.5 },
      { x: zone.x + 0.5, y: zone.y + zone.h - badgeH - 0.5 },
    ];

    let bestCandidate: RectPct = {
      x: clamp(zone.x, 1, 99 - badgeW),
      y: clamp(zone.y - badgeH - gap, 1, 99 - badgeH),
      w: badgeW,
      h: badgeH,
    };
    let bestPenalty = Number.POSITIVE_INFINITY;

    for (const raw of rawCandidates) {
      const candidate: RectPct = {
        x: clamp(raw.x, 1, Math.max(1, 99 - badgeW)),
        y: clamp(raw.y, 1, Math.max(1, 99 - badgeH)),
        w: badgeW,
        h: badgeH,
      };

      let penalty = 0;

      // Penalización muy alta si colisiona con otra insignia ya colocada
      for (const existing of placedBadges) {
        if (rectsOverlap(candidate, existing, 0.9)) {
          penalty += 1200 + overlapArea(candidate, existing) * 35;
        }
      }

      // Penaliza tapar el interior de cualquier zona (teléfonos, direcciones, productos, QR)
      const badgeArea = Math.max(candidate.w * candidate.h, 1);
      for (let k = 0; k < items.length; k++) {
        const covered = overlapArea(candidate, items[k].zone);
        if (covered > 0) {
          const weight = k === idx ? 70 : 110;
          penalty += (covered / badgeArea) * weight;
        }
      }

      // Premia mantenerse cerca de su propia zona
      penalty += boxDistance(candidate, zone) * 1.4;

      if (penalty < bestPenalty) {
        bestPenalty = penalty;
        bestCandidate = candidate;
      }
    }

    placedBadges.push(bestCandidate);
    results[originalIndex] = {
      hotspot,
      index: originalIndex + 1,
      zone,
      badge: bestCandidate,
      compact,
    };
  }

  return results;
}
