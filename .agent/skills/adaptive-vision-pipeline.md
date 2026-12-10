# Skill: Adaptive Vision & Multi-Format Catalog Pipeline

## Alcance
Aplicable a `v2/workers/vision/**` y `v2/workers/parsers/**`.

## Reglas No Negociables
1. **Detección de formato real (prohibida la proporción `1.6:1` forzada):**
   - `BUSINESS_CARD_*`: rectifica perspectiva solo si detecta cuadrilátero nítido con contraste suficiente, preservando la relación de aspecto natural (horizontal, vertical o cuadrada).
   - `BROCHURE_FLYER`: preserva formato vertical/multipárrafo sin recortar márgenes informativos.
   - `FREE_PHOTO` (fachada, vitrina o producto físico): **nunca** aplicar homografía de tarjeta; aplicar solo corrección ligera de exposición/nitidez si es necesario.
   - `CATALOG_FILE` (`.xlsx`, `.csv`, `.pdf`): enrutar directo a `v2/workers/parsers/` **sin cargar OpenCV**.
2. **Umbral de calidad y rechazo temprano:**
   - Evaluar nitidez (varianza Laplaciana) y resolución mínima antes de gastar tokens de Gemini. Si es ilegible, abortar con `REJECTED_UNREADABLE` y motivo claro para recaptura.
3. **Regla estricta de recortes SKU (`crops/*`):**
   - Solo generar archivo en R2 público `crops/*` cuando el bloque detectado sea fotografía/ilustración real de un producto (`is_real_product_crop == true`).
   - **Prohibido** recortar bloques de texto puro, logotipos genéricos o banners como si fueran fotos de producto; los servicios o ítems sin foto real llevan `image_url: null` y `is_real_product_crop: false`.
   - Usar imagen suavizada (sin `unsharp_mask` agresivo) y margen contextual mínimo de 10% en recortes angostos para evitar halos blancos.
4. **Higiene de memoria:**
   - Limitar lado mayor de entrada en `2400 px`, activar SuperRes únicamente cuando el ancho útil sea `< 1200 px` y liberar todos los arrays/buffers en bloque `finally` (`del ...`, `gc.collect()`).

## Criterio de Rechazo
- Recortes de texto puro guardados en `crops/*`, deformación de tarjetas verticales a `1.6:1`, archivos Excel/CSV pasando por OpenCV o picos de RAM sobre el límite configurado del worker.
