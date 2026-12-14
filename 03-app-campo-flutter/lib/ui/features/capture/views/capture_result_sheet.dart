import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../../../domain/models/card_ingestion_result.dart';

class CaptureResultSheet extends StatelessWidget {
  const CaptureResultSheet({
    super.key,
    required this.result,
    required this.loadingProvision,
    required this.onLoadProvisionPreview,
    required this.onDismiss,
    this.provisionPreview,
  });

  final CardIngestionResult result;
  final ProvisionPreviewResult? provisionPreview;
  final bool loadingProvision;
  final VoidCallback onLoadProvisionPreview;
  final VoidCallback onDismiss;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final confidencePct = (result.confidenceScore * 100).round();

    return Card(
      margin: const EdgeInsets.all(12),
      elevation: 4,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            Row(
              children: [
                Chip(
                  label: Text(
                    result.targetSaas,
                    style: const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  backgroundColor: Colors.indigo,
                ),
                const SizedBox(width: 8),
                Text(
                  'Confianza $confidencePct%',
                  style: theme.textTheme.labelMedium?.copyWith(
                    color: Colors.teal.shade700,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const Spacer(),
                IconButton(
                  tooltip: 'Cerrar resumen',
                  onPressed: onDismiss,
                  icon: const Icon(Icons.close),
                ),
              ],
            ),
            const SizedBox(height: 6),
            Text(
              result.commercialName,
              style: theme.textTheme.titleMedium?.copyWith(
                fontWeight: FontWeight.w800,
              ),
            ),
            Text(
              '${result.sector} · ${result.category}',
              style: theme.textTheme.bodySmall?.copyWith(
                color: Colors.blueGrey.shade600,
              ),
            ),
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                _MetricPill(
                  icon: Icons.touch_app,
                  label: '${result.hotspotsCount} hotspots',
                ),
                _MetricPill(
                  icon: Icons.inventory_2_outlined,
                  label: '${result.productsCount} SKUs',
                ),
                _MetricPill(
                  icon: Icons.speed,
                  label: 'Madurez ${result.digitalMaturityScore}/100',
                ),
                _MetricPill(
                  icon: Icons.payments_outlined,
                  label: 'Integral S/ ${result.integralSetupPen.toStringAsFixed(0)}',
                ),
              ],
            ),
            if (result.missingAssets.isNotEmpty) ...[
              const SizedBox(height: 10),
              Text(
                'Brechas detectadas: ${result.missingAssets.join(', ')}',
                style: theme.textTheme.bodySmall?.copyWith(
                  color: Colors.red.shade700,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: FilledButton.icon(
                    onPressed: loadingProvision ? null : onLoadProvisionPreview,
                    icon: loadingProvision
                        ? const SizedBox(
                            width: 16,
                            height: 16,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(Icons.code),
                    label: Text(
                      provisionPreview == null
                          ? 'Contrato ${result.targetSaas}'
                          : 'Actualizar contrato',
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                OutlinedButton.icon(
                  onPressed: () {
                    Clipboard.setData(
                      ClipboardData(text: result.whatsappPitchText),
                    );
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: Text('Pitch de WhatsApp copiado al portapapeles.'),
                      ),
                    );
                  },
                  icon: const Icon(Icons.copy, size: 18),
                  label: const Text('Pitch'),
                ),
              ],
            ),
            if (result.publicCardUrl != null &&
                result.publicCardUrl!.isNotEmpty) ...[
              const SizedBox(height: 10),
              Container(
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: Colors.teal.shade50,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: Colors.teal.shade200),
                ),
                child: Row(
                  children: [
                    Expanded(
                      child: SelectableText(
                        result.publicCardUrl!,
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: Colors.teal.shade900,
                        ),
                      ),
                    ),
                    IconButton(
                      tooltip: 'Copiar enlace de Tarjeta Digital',
                      onPressed: () {
                        Clipboard.setData(
                          ClipboardData(text: result.publicCardUrl!),
                        );
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                            content: Text('Enlace de Tarjeta copiado.'),
                          ),
                        );
                      },
                      icon: const Icon(Icons.link, color: Colors.teal),
                    ),
                  ],
                ),
              ),
            ],
            if (provisionPreview != null) ...[
              const SizedBox(height: 12),
              Text(
                'POST ${provisionPreview!.webhookTargetPattern}',
                style: theme.textTheme.labelSmall?.copyWith(
                  fontFamily: 'monospace',
                  color: Colors.indigo.shade800,
                ),
              ),
              const SizedBox(height: 6),
              Container(
                width: double.infinity,
                constraints: const BoxConstraints(maxHeight: 180),
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: const Color(0xFF0F172A),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: SingleChildScrollView(
                  child: SelectableText(
                    provisionPreview!.prettyJson,
                    style: const TextStyle(
                      fontFamily: 'monospace',
                      fontSize: 11,
                      color: Color(0xFF6EE7B7),
                    ),
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _MetricPill extends StatelessWidget {
  const _MetricPill({required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: Colors.indigo.shade50,
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: Colors.indigo.shade700),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: Colors.indigo.shade900,
            ),
          ),
        ],
      ),
    );
  }
}
