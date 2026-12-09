import 'dart:io';

import 'package:flutter/material.dart';

import '../../../../domain/models/offline_capture_item.dart';
import '../view_models/offline_queue_view_model.dart';

class OfflineQueueScreen extends StatelessWidget {
  const OfflineQueueScreen({super.key, required this.viewModel});

  final OfflineQueueViewModel viewModel;

  Color _statusColor(OfflineCaptureStatus status) {
    switch (status) {
      case OfflineCaptureStatus.synced:
        return Colors.green.shade700;
      case OfflineCaptureStatus.syncing:
        return Colors.indigo;
      case OfflineCaptureStatus.failed:
        return Colors.red.shade700;
      case OfflineCaptureStatus.pending:
        return Colors.amber.shade800;
    }
  }

  String _statusLabel(OfflineCaptureStatus status) {
    switch (status) {
      case OfflineCaptureStatus.synced:
        return 'Sincronizada';
      case OfflineCaptureStatus.syncing:
        return 'Enviando...';
      case OfflineCaptureStatus.failed:
        return 'Reintentar';
      case OfflineCaptureStatus.pending:
        return 'En cola offline';
    }
  }

  Future<void> _showProvisionDialog(
    BuildContext context,
    OfflineCaptureItem item,
  ) async {
    final ingestionId = item.ingestionId;
    if (ingestionId == null) return;

    showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (_) => const Center(child: CircularProgressIndicator()),
    );

    try {
      final preview = await viewModel.fetchProvisionPreview(ingestionId);
      if (!context.mounted) return;
      Navigator.of(context).pop();
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('Contrato ${preview.targetSaas}'),
          content: SizedBox(
            width: double.maxFinite,
            child: SingleChildScrollView(
              child: SelectableText(
                preview.prettyJson,
                style: const TextStyle(fontFamily: 'monospace', fontSize: 11),
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('Cerrar'),
            ),
          ],
        ),
      );
    } catch (e) {
      if (!context.mounted) return;
      Navigator.of(context).pop();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('No se pudo cargar provision/preview: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: viewModel,
      builder: (context, _) {
        return Column(
          children: [
            // Banner de estado de red + sincronización manual
            Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
              color: viewModel.isOnline
                  ? Colors.green.shade50
                  : Colors.amber.shade50,
              child: Row(
                children: [
                  Icon(
                    viewModel.isOnline ? Icons.wifi : Icons.wifi_off,
                    color: viewModel.isOnline
                        ? Colors.green.shade700
                        : Colors.amber.shade900,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          viewModel.isOnline
                              ? 'En línea · Sincronización automática activa'
                              : 'Sin conexión · Guardando capturas en SQLite local',
                          style: const TextStyle(
                            fontWeight: FontWeight.w700,
                            fontSize: 12,
                          ),
                        ),
                        if (viewModel.syncFeedback != null)
                          Text(
                            viewModel.syncFeedback!,
                            style: const TextStyle(fontSize: 11),
                          ),
                      ],
                    ),
                  ),
                  FilledButton.icon(
                    onPressed: (viewModel.isSyncing || !viewModel.isOnline)
                        ? null
                        : viewModel.syncNow,
                    icon: viewModel.isSyncing
                        ? const SizedBox(
                            width: 14,
                            height: 14,
                            child: CircularProgressIndicator(
                              strokeWidth: 2,
                              color: Colors.white,
                            ),
                          )
                        : const Icon(Icons.sync, size: 18),
                    label: const Text('Sincronizar'),
                  ),
                ],
              ),
            ),

            Expanded(
              child: viewModel.items.isEmpty
                  ? const Center(
                      child: Padding(
                        padding: EdgeInsets.all(24),
                        child: Text(
                          'No hay capturas registradas en la cola local.\n'
                          'Cuando escanees tarjetas sin cobertura aparecerán aquí y se subirán al recuperar señal.',
                          textAlign: TextAlign.center,
                        ),
                      ),
                    )
                  : ListView.separated(
                      padding: const EdgeInsets.all(12),
                      itemCount: viewModel.items.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 8),
                      itemBuilder: (context, index) {
                        final item = viewModel.items[index];
                        final file = File(item.imagePath);
                        return Card(
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(14),
                          ),
                          child: ListTile(
                            leading: ClipRRect(
                              borderRadius: BorderRadius.circular(8),
                              child: file.existsSync()
                                  ? Image.file(
                                      file,
                                      width: 54,
                                      height: 54,
                                      fit: BoxFit.cover,
                                    )
                                  : const SizedBox(
                                      width: 54,
                                      height: 54,
                                      child: Icon(Icons.broken_image_outlined),
                                    ),
                            ),
                            title: Text(
                              item.commercialName ?? 'Captura ${item.id.substring(4, 12)}',
                              style:
                                  const TextStyle(fontWeight: FontWeight.w700),
                            ),
                            subtitle: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  '${item.zone} · ${item.targetSaas ?? _statusLabel(item.status)}',
                                  style: const TextStyle(fontSize: 12),
                                ),
                                if (item.lastError != null)
                                  Text(
                                    item.lastError!,
                                    maxLines: 2,
                                    overflow: TextOverflow.ellipsis,
                                    style: TextStyle(
                                      fontSize: 11,
                                      color: Colors.red.shade700,
                                    ),
                                  ),
                              ],
                            ),
                            trailing: Wrap(
                              spacing: 4,
                              crossAxisAlignment: WrapCrossAlignment.center,
                              children: [
                                Container(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 8,
                                    vertical: 4,
                                  ),
                                  decoration: BoxDecoration(
                                    color: _statusColor(item.status)
                                        .withValues(alpha: 0.12),
                                    borderRadius: BorderRadius.circular(999),
                                  ),
                                  child: Text(
                                    _statusLabel(item.status),
                                    style: TextStyle(
                                      fontSize: 11,
                                      fontWeight: FontWeight.w700,
                                      color: _statusColor(item.status),
                                    ),
                                  ),
                                ),
                                if (item.ingestionId != null)
                                  IconButton(
                                    tooltip: 'Previsualizar contrato Opti[NN]',
                                    onPressed: () =>
                                        _showProvisionDialog(context, item),
                                    icon: const Icon(Icons.code, size: 20),
                                  ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
            ),

            if (viewModel.items
                .any((i) => i.status == OfflineCaptureStatus.synced))
              SafeArea(
                top: false,
                child: Padding(
                  padding: const EdgeInsets.all(10),
                  child: TextButton.icon(
                    onPressed: viewModel.clearSynced,
                    icon: const Icon(Icons.cleaning_services_outlined),
                    label: const Text('Limpiar capturas ya sincronizadas'),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}
