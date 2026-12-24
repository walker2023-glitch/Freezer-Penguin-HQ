import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:http/http.dart' as http;
import 'package:provider/provider.dart';

import '../config.dart';
import '../state/auth_state.dart';
import 'bento_card.dart';

class PlanningCalendarCard extends StatefulWidget {
  const PlanningCalendarCard({super.key});

  @override
  State<PlanningCalendarCard> createState() => _PlanningCalendarCardState();
}

class _PlanningCalendarCardState extends State<PlanningCalendarCard> {
  late DateTime _visibleMonth;
  late DateTime _selectedDay;
  List<Map<String, dynamic>> _entries = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    final now = DateTime.now();
    _visibleMonth = DateTime(now.year, now.month);
    _selectedDay = DateTime(now.year, now.month, now.day);
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  String _iso(DateTime day) =>
      '${day.year.toString().padLeft(4, '0')}-'
      '${day.month.toString().padLeft(2, '0')}-'
      '${day.day.toString().padLeft(2, '0')}';

  Future<void> _load() async {
    final auth = context.read<AuthState>();
    if (auth.isOfflinePreview) {
      setState(() {
        _entries = [];
        _loading = false;
        _error = null;
      });
      return;
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final start = DateTime(_visibleMonth.year, _visibleMonth.month, 1);
      final end = DateTime(_visibleMonth.year, _visibleMonth.month + 1, 0);
      final response = await http
          .get(
            Uri.parse(
              '$backendUrl/calendar/?start=${_iso(start)}&end=${_iso(end)}',
            ),
            headers: auth.authHeaders(),
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode != 200) {
        throw Exception('Server returned ${response.statusCode}');
      }
      final decoded = jsonDecode(response.body) as List<dynamic>;
      if (!mounted) return;
      setState(() {
        _entries = decoded.map((row) => Map<String, dynamic>.from(row as Map)).toList();
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = 'Could not load calendar: $error';
      });
    }
  }

  List<Map<String, dynamic>> get _selectedEntries {
    final key = _iso(_selectedDay);
    return _entries.where((entry) => entry['planned_date'] == key).toList();
  }

  Set<String> get _daysWithEntries =>
      _entries.map((entry) => entry['planned_date'] as String).toSet();

  Future<void> _openEditor({Map<String, dynamic>? existing, String kind = 'meal'}) async {
    final titleController = TextEditingController(text: existing?['title'] as String? ?? '');
    final notesController = TextEditingController(text: existing?['notes'] as String? ?? '');
    final groceryController =
        TextEditingController(text: existing?['grocery_items'] as String? ?? '');
    var entryKind = (existing?['entry_kind'] as String?) ?? kind;
    var mealSlot = (existing?['meal_slot'] as String?) ?? 'dinner';

    final saved = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      builder: (sheetContext) {
        return Padding(
          padding: EdgeInsets.only(
            left: 20,
            right: 20,
            top: 20,
            bottom: MediaQuery.of(sheetContext).viewInsets.bottom + 20,
          ),
          child: StatefulBuilder(
            builder: (context, setSheetState) {
              return Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    existing == null ? 'Add plan' : 'Edit plan',
                    style: GoogleFonts.quicksand(fontSize: 20, fontWeight: FontWeight.w800),
                  ),
                  const SizedBox(height: 12),
                  SegmentedButton<String>(
                    segments: const [
                      ButtonSegment(value: 'meal', label: Text('Meal')),
                      ButtonSegment(value: 'grocery', label: Text('Grocery')),
                    ],
                    selected: {entryKind},
                    onSelectionChanged: (value) =>
                        setSheetState(() => entryKind = value.first),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: titleController,
                    decoration: const InputDecoration(
                      labelText: 'Title',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  if (entryKind == 'meal') ...[
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      initialValue: mealSlot,
                      decoration: const InputDecoration(
                        labelText: 'Meal',
                        border: OutlineInputBorder(),
                      ),
                      items: const [
                        DropdownMenuItem(value: 'breakfast', child: Text('Breakfast')),
                        DropdownMenuItem(value: 'lunch', child: Text('Lunch')),
                        DropdownMenuItem(value: 'dinner', child: Text('Dinner')),
                        DropdownMenuItem(value: 'snack', child: Text('Snack')),
                      ],
                      onChanged: (value) {
                        if (value != null) setSheetState(() => mealSlot = value);
                      },
                    ),
                  ],
                  if (entryKind == 'grocery') ...[
                    const SizedBox(height: 12),
                    TextField(
                      controller: groceryController,
                      minLines: 2,
                      maxLines: 4,
                      decoration: const InputDecoration(
                        labelText: 'Grocery items',
                        border: OutlineInputBorder(),
                      ),
                    ),
                  ],
                  const SizedBox(height: 12),
                  TextField(
                    controller: notesController,
                    decoration: const InputDecoration(
                      labelText: 'Notes',
                      border: OutlineInputBorder(),
                    ),
                  ),
                  const SizedBox(height: 16),
                  FilledButton(
                    onPressed: () => Navigator.of(sheetContext).pop(true),
                    child: const Text('Save'),
                  ),
                ],
              );
            },
          ),
        );
      },
    );

    if (saved != true) {
      titleController.dispose();
      notesController.dispose();
      groceryController.dispose();
      return;
    }

    final title = titleController.text.trim();
    final notes = notesController.text.trim();
    final groceryItems = groceryController.text.trim();
    titleController.dispose();
    notesController.dispose();
    groceryController.dispose();
    if (title.isEmpty) return;

    final auth = context.read<AuthState>();
    if (auth.isOfflinePreview) {
      setState(() {
        if (existing == null) {
          _entries.add({
            'entry_id': DateTime.now().millisecondsSinceEpoch,
            'entry_kind': entryKind,
            'title': title,
            'notes': notes.isEmpty ? null : notes,
            'planned_date': _iso(_selectedDay),
            'meal_slot': entryKind == 'meal' ? mealSlot : null,
            'grocery_items': groceryItems.isEmpty ? null : groceryItems,
          });
        }
      });
      return;
    }

    final payload = {
      'entry_kind': entryKind,
      'title': title,
      'notes': notes.isEmpty ? null : notes,
      'planned_date': existing?['planned_date'] ?? _iso(_selectedDay),
      'meal_slot': entryKind == 'meal' ? mealSlot : null,
      'grocery_items': entryKind == 'grocery' && groceryItems.isNotEmpty ? groceryItems : null,
      'source': 'manual',
    };

    try {
      final response = existing == null
          ? await http.post(
              Uri.parse('$backendUrl/calendar/'),
              headers: auth.authHeaders(json: true),
              body: jsonEncode(payload),
            )
          : await http.patch(
              Uri.parse('$backendUrl/calendar/${existing['entry_id']}'),
              headers: auth.authHeaders(json: true),
              body: jsonEncode(payload),
            );
      if (response.statusCode != 200 && response.statusCode != 201) {
        throw Exception('Server returned ${response.statusCode}');
      }
      await _load();
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not save plan: $error')),
      );
    }
  }

  Future<void> _deleteEntry(Map<String, dynamic> entry) async {
    final auth = context.read<AuthState>();
    if (auth.isOfflinePreview) {
      setState(() => _entries.removeWhere((row) => row['entry_id'] == entry['entry_id']));
      return;
    }
    final response = await http.delete(
      Uri.parse('$backendUrl/calendar/${entry['entry_id']}'),
      headers: auth.authHeaders(),
    );
    if (response.statusCode != 204 && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not delete that plan.')),
      );
      return;
    }
    await _load();
  }

  Future<void> _exportIcs() async {
    final auth = context.read<AuthState>();
    if (auth.isOfflinePreview) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Calendar export needs a signed-in backend session.')),
      );
      return;
    }
    try {
      final response = await http
          .get(
            Uri.parse('$backendUrl/calendar/export.ics'),
            headers: auth.authHeaders(),
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode != 200) {
        throw Exception('Server returned ${response.statusCode}');
      }
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Calendar export'),
          content: SizedBox(
            width: 420,
            child: SingleChildScrollView(child: SelectableText(response.body)),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(dialogContext).pop(),
              child: const Text('Close'),
            ),
          ],
        ),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not export calendar: $error')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final firstWeekday = DateTime(_visibleMonth.year, _visibleMonth.month, 1).weekday;
    final daysInMonth = DateTime(_visibleMonth.year, _visibleMonth.month + 1, 0).day;
    final leadingEmpty = firstWeekday - 1;
    final monthLabel =
        '${_monthName(_visibleMonth.month)} ${_visibleMonth.year}';

    return BentoCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.calendar_month, color: AppColors.primary),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  'Meal & grocery plan',
                  style: GoogleFonts.quicksand(fontSize: 20, fontWeight: FontWeight.bold),
                ),
              ),
              IconButton(
                tooltip: 'Export calendar',
                onPressed: _exportIcs,
                icon: const Icon(Icons.ios_share, color: AppColors.outline),
              ),
            ],
          ),
          const Text(
            'Plan meals and shopping by date. AI planning and Google/Apple Calendar sync can plug in later.',
            style: TextStyle(color: AppColors.textVariant, fontSize: 13),
          ),
          const SizedBox(height: 12),
          Row(
            children: [
              IconButton(
                onPressed: () {
                  setState(() {
                    _visibleMonth = DateTime(_visibleMonth.year, _visibleMonth.month - 1);
                  });
                  _load();
                },
                icon: const Icon(Icons.chevron_left),
              ),
              Expanded(
                child: Text(
                  monthLabel,
                  textAlign: TextAlign.center,
                  style: GoogleFonts.quicksand(fontWeight: FontWeight.w800, fontSize: 16),
                ),
              ),
              IconButton(
                onPressed: () {
                  setState(() {
                    _visibleMonth = DateTime(_visibleMonth.year, _visibleMonth.month + 1);
                  });
                  _load();
                },
                icon: const Icon(Icons.chevron_right),
              ),
            ],
          ),
          Row(
            children: [
              for (final label in const ['M', 'T', 'W', 'T', 'F', 'S', 'S'])
                Expanded(
                  child: Text(
                    label,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      color: AppColors.textVariant,
                      fontWeight: FontWeight.w700,
                      fontSize: 12,
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 6),
          if (_loading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 24),
              child: Center(child: CircularProgressIndicator(color: AppColors.primary)),
            )
          else
            GridView.builder(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              itemCount: leadingEmpty + daysInMonth,
              gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                crossAxisCount: 7,
                mainAxisSpacing: 4,
                crossAxisSpacing: 4,
              ),
              itemBuilder: (context, index) {
                if (index < leadingEmpty) return const SizedBox.shrink();
                final dayNum = index - leadingEmpty + 1;
                final day = DateTime(_visibleMonth.year, _visibleMonth.month, dayNum);
                final selected = _iso(day) == _iso(_selectedDay);
                final hasEntries = _daysWithEntries.contains(_iso(day));
                return GestureDetector(
                  onTap: () => setState(() => _selectedDay = day),
                  child: Container(
                    decoration: BoxDecoration(
                      color: selected ? AppColors.primary : AppColors.surfaceLowest,
                      border: Border.all(color: AppColors.outline, width: selected ? 2 : 1),
                      borderRadius: BorderRadius.circular(8),
                    ),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Text(
                          '$dayNum',
                          style: TextStyle(
                            color: selected ? Colors.white : AppColors.outline,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        if (hasEntries)
                          Container(
                            width: 6,
                            height: 6,
                            decoration: BoxDecoration(
                              color: selected ? Colors.white : AppColors.orange,
                              shape: BoxShape.circle,
                            ),
                          ),
                      ],
                    ),
                  ),
                );
              },
            ),
          if (_error != null) ...[
            const SizedBox(height: 8),
            Text(_error!, style: const TextStyle(color: Colors.red)),
          ],
          const SizedBox(height: 12),
          Text(
            'Plans for ${_iso(_selectedDay)}',
            style: GoogleFonts.quicksand(fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: 8),
          if (_selectedEntries.isEmpty)
            const Text(
              'Nothing planned for this day yet.',
              style: TextStyle(color: AppColors.textVariant),
            )
          else
            for (final entry in _selectedEntries)
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(
                  entry['entry_kind'] == 'grocery'
                      ? Icons.shopping_cart_outlined
                      : Icons.restaurant_outlined,
                  color: AppColors.primary,
                ),
                title: Text(entry['title'] as String? ?? 'Plan'),
                subtitle: Text(
                  [
                    if (entry['meal_slot'] != null) entry['meal_slot'],
                    if (entry['grocery_items'] != null) entry['grocery_items'],
                    if (entry['notes'] != null) entry['notes'],
                  ].whereType<String>().join(' · '),
                ),
                trailing: Wrap(
                  children: [
                    IconButton(
                      icon: const Icon(Icons.edit_outlined, size: 20),
                      onPressed: () => _openEditor(existing: entry),
                    ),
                    IconButton(
                      icon: const Icon(Icons.delete_outline, size: 20),
                      onPressed: () => _deleteEntry(entry),
                    ),
                  ],
                ),
              ),
          const SizedBox(height: 8),
          Row(
            children: [
              Expanded(
                child: OutlinedButton(
                  onPressed: () => _openEditor(kind: 'meal'),
                  child: const Text('Add meal'),
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: OutlinedButton(
                  onPressed: () => _openEditor(kind: 'grocery'),
                  child: const Text('Add grocery'),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  String _monthName(int month) {
    const names = [
      'January',
      'February',
      'March',
      'April',
      'May',
      'June',
      'July',
      'August',
      'September',
      'October',
      'November',
      'December',
    ];
    return names[month - 1];
  }
}
