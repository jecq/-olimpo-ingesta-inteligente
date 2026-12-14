import 'package:camera/camera.dart';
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
    widget.viewModel.initializeCamera();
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

  Color _guideBorderColor(CameraCapturePhase phase) {
    switch (phase) {
      case CameraCapturePhase.stabilizing:
      case CameraCapturePhase.capturing:
        return Colors.greenAccent;
      case CameraCapturePhase.adjusting:
        return Colors.amberAccent;
      case CameraCapturePhase.manualReady:
        return Colors.lightBlueAccent;
      default:
        return Colors.white;
    }
  }

  String _phaseLabel(AutoCaptureViewModel vm) {
    switch (vm.phase) {
      case CameraCapturePhase.initializing:
        return 'Iniciando cámara...';
      case CameraCapturePhase.searching:
        return 'Buscando tarjeta en el marco';
      case CameraCapturePhase.adjusting:
        return (vm.lastMetrics?.isSharp ?? true)
            ? 'Mantén el pulso quieto'
            : 'Enfocando tarjeta...';
      case CameraCapturePhase.stabilizing:
        final pct = (vm.stabilityProgress * 100).round();
        return 'Estabilizando $pct%';
      case CameraCapturePhase.capturing:
        return 'Capturando automáticamente...';
      case CameraCapturePhase.uploading:
        return 'Enviando a 01-ingesta-api...';
      case CameraCapturePhase.manualReady:
        return 'Modo captura manual';
      case CameraCapturePhase.unavailable:
        return 'Cámara en vivo no disponible';
    }
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.viewModel,
      builder: (context, _) {
        final vm = widget.viewModel;
        final controller = vm.cameraController;
        final isReady = controller != null && controller.value.isInitialized;

        return Column(
          children: [
            // Barra superior: Toggle Auto-captura / Captura manual + Escáner ML Kit
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
              color: Colors.indigo.shade50,
              child: Column(
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: SwitchListTile.adaptive(
                          contentPadding: EdgeInsets.zero,
                          dense: true,
                          title: Text(
                            vm.autoCaptureEnabled
                                ? 'Auto-captura activa'
                                : 'Captura manual',
                            style: const TextStyle(
                              fontWeight: FontWeight.w700,
                              fontSize: 13,
                            ),
                          ),
                          subtitle: Text(
                            vm.autoCaptureEnabled
                                ? 'Dispara sola al estabilizar'
                                : 'Usa el obturador manual',
                            style: const TextStyle(fontSize: 11),
                          ),
                          value: vm.autoCaptureEnabled,
                          onChanged:
                              vm.isBusy ? null : vm.setAutoCaptureEnabled,
                        ),
                      ),
                      FilledButton.icon(
                        onPressed:
                            vm.isBusy ? null : vm.captureWithMlKitScanner,
                        icon: const Icon(
                          Icons.document_scanner_outlined,
                          size: 18,
                        ),
                        label: const Text('ML Kit 4B'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 4),
                  Row(
                    children: [
                      for (final entry in const [
                        ('BUSINESS_CARD', 'Tarjeta'),
                        ('BROCHURE_FLYER', 'Flyer'),
                        ('FREE_PHOTO', 'Foto libre'),
                      ])
                        Padding(
                          padding: const EdgeInsets.only(right: 6),
                          child: ChoiceChip(
                            label: Text(
                              entry.$2,
                              style: const TextStyle(fontSize: 11),
                            ),
                            selected: vm.assetType == entry.$1,
                            onSelected: vm.isBusy
                                ? null
                                : (_) => vm.setAssetType(entry.$1),
                            visualDensity: VisualDensity.compact,
                          ),
                        ),
                    ],
                  ),
                ],
              ),
            ),

            // Visor de cámara con marco guía 1.6:1
            Expanded(
              child: Stack(
                fit: StackFit.expand,
                children: [
                  if (isReady)
                    CameraPreview(controller)
                  else
                    Container(
                      color: const Color(0xFF0F172A),
                      alignment: Alignment.center,
                      padding: const EdgeInsets.all(24),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(
                            vm.phase == CameraCapturePhase.unavailable
                                ? Icons.no_photography_outlined
                                : Icons.camera_alt_outlined,
                            color: Colors.white70,
                            size: 48,
                          ),
                          const SizedBox(height: 12),
                          Text(
                            vm.errorMessage ?? 'Preparando cámara trasera...',
                            textAlign: TextAlign.center,
                            style: const TextStyle(color: Colors.white70),
                          ),
                        ],
                      ),
                    ),

                  // Marco guía centrado de tarjeta (relación 1.6:1)
                  Center(
                    child: FractionallySizedBox(
                      widthFactor: 0.86,
                      child: AspectRatio(
                        aspectRatio: 1.6,
                        child: AnimatedContainer(
                          duration: const Duration(milliseconds: 180),
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(18),
                            border: Border.all(
                              color: _guideBorderColor(vm.phase),
                              width: 3,
                            ),
                          ),
                          child: vm.autoCaptureEnabled && vm.stabilityProgress > 0
                              ? Align(
                                  alignment: Alignment.bottomCenter,
                                  child: Padding(
                                    padding: const EdgeInsets.all(12),
                                    child: ClipRRect(
                                      borderRadius: BorderRadius.circular(8),
                                      child: LinearProgressIndicator(
                                        value: vm.stabilityProgress,
                                        minHeight: 7,
                                        backgroundColor: Colors.black45,
                                        valueColor:
                                            const AlwaysStoppedAnimation<Color>(
                                          Colors.greenAccent,
                                        ),
                                      ),
                                    ),
                                  ),
                                )
                              : null,
                        ),
                      ),
                    ),
                  ),

                  // Pill de estado en vivo
                  Positioned(
                    top: 14,
                    left: 16,
                    right: 16,
                    child: Center(
                      child: Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 14,
                          vertical: 8,
                        ),
                        decoration: BoxDecoration(
                          color: Colors.black87,
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            if (vm.isBusy)
                              const SizedBox(
                                width: 14,
                                height: 14,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                  color: Colors.white,
                                ),
                              )
                            else
                              Icon(
                                Icons.center_focus_strong,
                                size: 16,
                                color: _guideBorderColor(vm.phase),
                              ),
                            const SizedBox(width: 8),
                            Text(
                              _phaseLabel(vm),
                              style: const TextStyle(
                                color: Colors.white,
                                fontWeight: FontWeight.w700,
                                fontSize: 12,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),

                  // Banner informativo/error o resumen de resultado
                  if (vm.lastIngestionResult != null)
                    Positioned(
                      left: 0,
                      right: 0,
                      bottom: 0,
                      child: CaptureResultSheet(
                        result: vm.lastIngestionResult!,
                        provisionPreview: vm.lastProvisionPreview,
                        loadingProvision: vm.loadingProvision,
                        onLoadProvisionPreview: vm.loadProvisionPreview,
                        onDismiss: vm.clearLastResult,
                      ),
                    ),
                ],
              ),
            ),

            // Mensajes de estado (cola offline / error)
            if (vm.statusMessage != null && vm.lastIngestionResult == null)
              Container(
                width: double.infinity,
                color: Colors.amber.shade100,
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                child: Text(
                  vm.statusMessage!,
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: Colors.amber.shade900,
                  ),
                ),
              ),

            if (vm.errorMessage != null && isReady)
              Container(
                width: double.infinity,
                color: Colors.red.shade50,
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                child: Text(
                  vm.errorMessage!,
                  style: TextStyle(fontSize: 12, color: Colors.red.shade800),
                ),
              ),

            // Controles inferiores: Galería + Obturador manual + Info GPS/Zona
            SafeArea(
              top: false,
              child: Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                color: Colors.white,
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    OutlinedButton.icon(
                      onPressed: vm.isBusy ? null : vm.pickFromGallery,
                      icon: const Icon(Icons.photo_library_outlined, size: 18),
                      label: const Text('Galería'),
                    ),
                    FilledButton.icon(
                      onPressed: vm.isBusy ? null : vm.captureWithMlKitScanner,
                      icon: const Icon(Icons.document_scanner),
                      label: const Text('Escanear (ML Kit)'),
                    ),
                    IconButton.outlined(
                      tooltip: vm.autoCaptureEnabled
                          ? 'Capturar ya con cámara'
                          : 'Capturar manual',
                      onPressed: (!isReady || vm.isBusy)
                          ? null
                          : () => vm.captureFromLiveCamera(isAuto: false),
                      icon: const Icon(Icons.camera_alt_outlined),
                    ),
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.end,
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          vm.sellerId,
                          style: const TextStyle(
                            fontWeight: FontWeight.w700,
                            fontSize: 11,
                          ),
                        ),
                        Text(
                          vm.lat != null ? 'GPS activo' : vm.zone,
                          style: TextStyle(
                            fontSize: 10,
                            color: vm.lat != null
                                ? Colors.green.shade700
                                : Colors.blueGrey,
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ],
        );
      },
    );
  }
}
