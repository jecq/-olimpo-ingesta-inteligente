import 'package:flutter/material.dart';

import '../view_models/auto_capture_view_model.dart';
import 'capture_result_sheet.dart';

class AutoCaptureScreen extends StatefulWidget {
  const AutoCaptureScreen({
    super.key,
    required this.viewModel,
    required this.onCaptureQueuedOrCompleted,
  });

  final AutoCaptureViewModel viewModel;
  final VoidCallback onCaptureQueuedOrCompleted;

  @override
  State<AutoCaptureScreen> createState() => _AutoCaptureScreenState();
}

class _AutoCaptureScreenState extends State<AutoCaptureScreen> {
  @override
  void initState() {
    super.initState();
    widget.viewModel.addListener(_handleViewModelUpdate);
    widget.viewModel.refreshGpsLocation();
  }

  @override
  void dispose() {
    widget.viewModel.removeListener(_handleViewModelUpdate);
    super.dispose();
  }

  void _handleViewModelUpdate() {
    if (widget.viewModel.statusMessage != null) {
      widget.onCaptureQueuedOrCompleted();
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.viewModel,
      builder: (context, _) {
        final vm = widget.viewModel;

        return SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // 1. Selector de tipo de activo
                Card(
                  elevation: 0,
                  color: Colors.indigo.shade50,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          '1. Tipo de insumo comercial',
                          style: TextStyle(
                            fontWeight: FontWeight.w800,
                            fontSize: 13,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Wrap(
                          spacing: 8,
                          children: [
                            for (final entry in const [
                              ('BUSINESS_CARD', 'Tarjeta'),
                              ('BROCHURE_FLYER', 'Flyer / Carta'),
                              ('FREE_PHOTO', 'Foto libre'),
                            ])
                              ChoiceChip(
                                label: Text(entry.$2),
                                selected: vm.assetType == entry.$1,
                                onSelected: vm.isBusy
                                    ? null
                                    : (_) => vm.setAssetType(entry.$1),
                              ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 14),

                // 2. Acción principal: Escáner ML Kit (4 bordes + perspectiva)
                Card(
                  elevation: 2,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(20),
                  ),
                  child: Padding(
                    padding: const EdgeInsets.all(20),
                    child: Column(
                      children: [
                        const Icon(
                          Icons.document_scanner,
                          size: 56,
                          color: Color(0xFF4F46E5),
                        ),
                        const SizedBox(height: 12),
                        const Text(
                          '2. Escáner Inteligente (4 bordes)',
                          style: TextStyle(
                            fontSize: 17,
                            fontWeight: FontWeight.w800,
                          ),
                          textAlign: TextAlign.center,
                        ),
                        const SizedBox(height: 6),
                        Text(
                          'Detecta bordes en tiempo real, recorta solo la tarjeta y corrige perspectiva automáticamente antes de procesar.',
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 12,
                            color: Colors.blueGrey.shade600,
                          ),
                        ),
                        const SizedBox(height: 18),
                        SizedBox(
                          width: double.infinity,
                          height: 52,
                          child: FilledButton.icon(
                            onPressed:
                                vm.isBusy ? null : vm.captureWithMlKitScanner,
                            icon: vm.isBusy
                                ? const SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(
                                      strokeWidth: 2,
                                      color: Colors.white,
                                    ),
                                  )
                                : const Icon(Icons.document_scanner_outlined),
                            label: Text(
                              vm.isBusy
                                  ? 'Procesando en Olimpo v2...'
                                  : 'Escanear ahora (ML Kit)',
                              style: const TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(height: 10),
                        SizedBox(
                          width: double.infinity,
                          child: OutlinedButton.icon(
                            onPressed: vm.isBusy ? null : vm.pickFromGallery,
                            icon: const Icon(Icons.photo_library_outlined),
                            label: const Text('Elegir imagen de galería'),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 12),

                // Info de zona y GPS
                Text(
                  'Zona: ${vm.zone} · GPS: ${vm.lat != null ? '${vm.lat!.toStringAsFixed(4)}, ${vm.lng!.toStringAsFixed(4)}' : 'Pendiente / opcional'}',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 11,
                    color: Colors.blueGrey.shade600,
                  ),
                ),
                const SizedBox(height: 12),

                if (vm.statusMessage != null && vm.lastIngestionResult == null)
                  Container(
                    width: double.infinity,
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.amber.shade100,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Text(
                      vm.statusMessage!,
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: Colors.amber.shade900,
                      ),
                    ),
                  ),

                if (vm.errorMessage != null)
                  Container(
                    width: double.infinity,
                    margin: const EdgeInsets.only(top: 8),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.red.shade50,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Text(
                      vm.errorMessage!,
                      style: TextStyle(
                        fontSize: 12,
                        color: Colors.red.shade800,
                      ),
                    ),
                  ),

                // 3. Resultado integrado: Tarjeta Digital Inteligente generada
                if (vm.lastIngestionResult != null)
                  CaptureResultSheet(
                    result: vm.lastIngestionResult!,
                    provisionPreview: vm.lastProvisionPreview,
                    loadingProvision: vm.loadingProvision,
                    onLoadProvisionPreview: vm.loadProvisionPreview,
                    onDismiss: vm.clearLastResult,
                  ),
              ],
            ),
          ),
        );
      },
    );
  }
}
