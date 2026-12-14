import 'dart:io';
import 'package:flutter/material.dart';
import '../services/api_service.dart';
import '../services/location_service.dart';
import 'result_screen.dart';

class ReportFormScreen extends StatefulWidget {
  final File imageFile;
  final bool fromGallery;
  final DateTime? capturedAt;

  const ReportFormScreen({super.key, required this.imageFile, this.fromGallery = false, this.capturedAt});

  @override
  State<ReportFormScreen> createState() => _ReportFormScreenState();
}

class _ReportFormScreenState extends State<ReportFormScreen> {
  final _formKey = GlobalKey<FormState>();
  String _contaminationType = 'others';
  String _reporterName = '';
  String _notes = '';
  DateTime? _galleryCapture;
  Future<void> _pickCapture() async {
    final now = DateTime.now();
    final day = await showDatePicker(context: context, initialDate: _galleryCapture ?? now,
        firstDate: DateTime(1970), lastDate: now);
    if (day == null || !mounted) return;
    final time = await showTimePicker(context: context, initialTime: TimeOfDay.fromDateTime(_galleryCapture ?? now));
    if (time == null || !mounted) return;
    setState(() => _galleryCapture = DateTime(day.year, day.month, day.day, time.hour, time.minute));
  }

  bool _isSubmitting = false;
  double? _latitude;
  double? _longitude;
  bool _manualLocation = false;
  int _locationRequest = 0;
  bool _locationFailed = false;
  String _locationStatus = 'Getting location...';

  final List<Map<String, String>> _contaminationTypes = [
    {'value': 'industrial_discharge', 'label': 'Industrial Discharge'},
    {'value': 'sewage', 'label': 'Sewage'},
    {'value': 'algal_bloom', 'label': 'Algal Bloom'},
    {'value': 'solid_waste', 'label': 'Solid Waste'},
    {'value': 'agricultural_runoff', 'label': 'Agricultural Runoff'},
    {'value': 'fish_kill', 'label': 'Fish Kill'},
    {'value': 'foam', 'label': 'Foam'},
    {'value': 'oil_spill', 'label': 'Oil Spill'},
    {'value': 'others', 'label': 'Others'},
  ];

  @override
  void initState() {
    super.initState();
    _manualLocation = widget.fromGallery;
    if (!_manualLocation) _getLocation();
  }

  Future<void> _getLocation() async {
    final request = ++_locationRequest;
    setState(() {
      _manualLocation = false;
      _latitude = null;
      _longitude = null;
      _locationFailed = false;
      _locationStatus = 'Getting location...';
    });
    try {
      final position = await LocationService.getCurrentPosition();
      if (!mounted || request != _locationRequest) return;
      setState(() {
        _latitude = position.latitude;
        _longitude = position.longitude;
        _locationStatus = '${position.latitude.toStringAsFixed(4)}, ${position.longitude.toStringAsFixed(4)}';
      });
    } catch (e) {
      if (!mounted || request != _locationRequest) return;
      setState(() {
        _locationFailed = true;
        _locationStatus = 'Location unavailable: $e';
      });
    }
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    _formKey.currentState!.save();
    if (_latitude == null || _longitude == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Waiting for GPS location...')),
      );
      return;
    }

    setState(() { _isSubmitting = true; });

    try {
      final result = await ApiService.analyzeWater(
        imageFile: widget.imageFile,
        latitude: _latitude!,
        longitude: _longitude!,
        capturedAt: widget.capturedAt ?? _galleryCapture,
        contaminationType: _contaminationType,
        reporterName: _reporterName.isEmpty ? null : _reporterName,
        notes: _notes.isEmpty ? null : _notes,
      );

      if (mounted) {
        Navigator.pushReplacement(
          context,
          MaterialPageRoute(
            builder: (context) => ResultScreen(result: result),
          ),
        );
      }
    } catch (e) {
      if (mounted) {
        setState(() { _isSubmitting = false; });
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Upload failed: $e')),
        );
      }
    }
  }

  Widget _coordinateField(bool latitude) {
    final label = latitude ? 'Latitude' : 'Longitude';
    final limit = latitude ? 90 : 180;
    return TextFormField(
      key: ValueKey(label),
      initialValue: (latitude ? _latitude : _longitude)?.toString(),
      decoration: InputDecoration(labelText: label),
      keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
      validator: (value) {
        final number = double.tryParse(value?.trim() ?? '');
        if (number == null || !number.isFinite || number.abs() > limit) {
          return 'Enter a coordinate between -$limit and $limit';
        }
        return null;
      },
      onSaved: (value) {
        final number = double.parse(value!.trim());
        if (latitude) {
          _latitude = number;
        } else {
          _longitude = number;
        }
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Submit Report')),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Form(
          key: _formKey,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (widget.fromGallery)
                TextButton(onPressed: _pickCapture, child: Text(_galleryCapture == null
                    ? 'Add photo capture time (optional)' : 'Photo taken: ${_galleryCapture!.toLocal()}')),
              // Photo preview
              ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: Image.file(
                  widget.imageFile,
                  height: 200,
                  width: double.infinity,
                  fit: BoxFit.cover,
                ),
              ),
              const SizedBox(height: 16),

              // Location
              Text('Where was this photo taken?', style: Theme.of(context).textTheme.titleSmall),
              if (_manualLocation) ...[
                _coordinateField(true),
                _coordinateField(false),
                TextButton(onPressed: _getLocation, child: const Text('I am at the photo site · use GPS')),
              ] else ...[
                Text(_locationStatus),
                if (_locationFailed)
                  TextButton(onPressed: _getLocation, child: const Text('Retry GPS')),
                TextButton(onPressed: () {
                  setState(() {
                    _locationRequest++;
                    _manualLocation = true;
                  });
                }, child: const Text('Enter the photo coordinates')),
              ],
              const SizedBox(height: 20),

              // Contamination type
              const Text('Contamination Type', style: TextStyle(fontWeight: FontWeight.w600)),
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                initialValue: _contaminationType,
                decoration: const InputDecoration(
                  border: OutlineInputBorder(),
                  contentPadding: EdgeInsets.symmetric(horizontal: 12, vertical: 14),
                ),
                items: _contaminationTypes.map((t) {
                  return DropdownMenuItem(value: t['value'], child: Text(t['label']!));
                }).toList(),
                onChanged: (val) { setState(() { _contaminationType = val!; }); },
              ),
              const SizedBox(height: 16),

              // Reporter name
              const Text('Your Name (optional)', style: TextStyle(fontWeight: FontWeight.w600)),
              const SizedBox(height: 8),
              TextFormField(
                decoration: const InputDecoration(
                  border: OutlineInputBorder(),
                  hintText: 'Enter your name',
                ),
                maxLength: 100,
                onSaved: (val) { _reporterName = val ?? ''; },
              ),
              const SizedBox(height: 16),

              // Notes
              const Text('Notes (optional)', style: TextStyle(fontWeight: FontWeight.w600)),
              const SizedBox(height: 8),
              TextFormField(
                decoration: const InputDecoration(
                  border: OutlineInputBorder(),
                  hintText: 'Any observations...',
                ),
                maxLines: 3,
                onSaved: (val) { _notes = val ?? ''; },
              ),
              const SizedBox(height: 24),

              // Submit button
              SizedBox(
                width: double.infinity,
                height: 52,
                child: FilledButton(
                  onPressed: _isSubmitting ? null : _submit,
                  child: _isSubmitting
                      ? const SizedBox(
                          width: 24, height: 24,
                          child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                        )
                      : const Text('Submit Report', style: TextStyle(fontSize: 16)),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
