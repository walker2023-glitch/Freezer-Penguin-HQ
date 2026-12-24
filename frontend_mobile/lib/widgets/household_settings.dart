import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:http/http.dart' as http;
import 'package:provider/provider.dart';

import '../config.dart';
import '../state/auth_state.dart';
import '../state/inventory_store.dart';

class HouseholdSettingsSection extends StatefulWidget {
  const HouseholdSettingsSection({super.key});

  @override
  State<HouseholdSettingsSection> createState() => _HouseholdSettingsSectionState();
}

class _HouseholdSettingsSectionState extends State<HouseholdSettingsSection> {
  bool _loading = true;
  bool _working = false;
  String? _error;
  List<Map<String, dynamic>> _households = [];
  final _nameController = TextEditingController(text: 'My household');
  final _inviteController = TextEditingController();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _nameController.dispose();
    _inviteController.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final auth = context.read<AuthState>();
    if (auth.isOfflinePreview) {
      setState(() {
        _loading = false;
        _households = [];
      });
      return;
    }
    try {
      final response = await http
          .get(Uri.parse('$backendUrl/me'), headers: auth.authHeaders())
          .timeout(const Duration(seconds: 10));
      if (response.statusCode != 200) {
        throw Exception('Server returned ${response.statusCode}');
      }
      final body = jsonDecode(response.body) as Map<String, dynamic>;
      final households = (body['households'] as List<dynamic>? ?? [])
          .map((row) => Map<String, dynamic>.from(row as Map))
          .toList();
      if (!mounted) return;
      setState(() {
        _households = households;
        _loading = false;
        _error = null;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = error.toString();
      });
    }
  }

  Future<void> _createHousehold() async {
    final name = _nameController.text.trim();
    if (name.isEmpty) return;
    await _run(() async {
      final auth = context.read<AuthState>();
      final response = await http.post(
        Uri.parse('$backendUrl/households'),
        headers: auth.authHeaders(json: true),
        body: jsonEncode({'name': name}),
      );
      if (response.statusCode != 201) {
        throw Exception(_detail(response));
      }
      await context.read<InventoryStore>().refresh(auth);
      await _load();
    });
  }

  Future<void> _joinHousehold() async {
    final code = _inviteController.text.trim();
    if (code.isEmpty) return;
    await _run(() async {
      final auth = context.read<AuthState>();
      final response = await http.post(
        Uri.parse('$backendUrl/household-invites/$code/accept'),
        headers: auth.authHeaders(),
      );
      if (response.statusCode != 200) {
        throw Exception(_detail(response));
      }
      await context.read<InventoryStore>().refresh(auth);
      await _load();
    });
  }

  Future<void> _createInvite() async {
    if (_households.isEmpty) return;
    await _run(() async {
      final auth = context.read<AuthState>();
      final householdId = _households.first['household_id'];
      final invite = await http.post(
        Uri.parse('$backendUrl/households/$householdId/invites'),
        headers: auth.authHeaders(json: true),
        body: jsonEncode({'expires_in_days': 7}),
      );
      if (invite.statusCode != 201) {
        throw Exception(_detail(invite));
      }
      final code = (jsonDecode(invite.body) as Map<String, dynamic>)['invite_code'];
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Household invite code'),
          content: SelectableText(code.toString()),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(dialogContext).pop(),
              child: const Text('Close'),
            ),
          ],
        ),
      );
    });
  }

  Future<void> _run(Future<void> Function() action) async {
    setState(() {
      _working = true;
      _error = null;
    });
    try {
      await action();
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _working = false);
    }
  }

  String _detail(http.Response response) {
    try {
      final body = jsonDecode(response.body) as Map<String, dynamic>;
      return body['detail']?.toString() ?? 'Server returned ${response.statusCode}';
    } catch (_) {
      return 'Server returned ${response.statusCode}';
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'HOUSEHOLD',
          style: GoogleFonts.quicksand(
            fontWeight: FontWeight.bold,
            fontSize: 12,
            color: AppColors.textVariant,
            letterSpacing: 1.2,
          ),
        ),
        const SizedBox(height: 8),
        Text(
          'Optional. Use Freezer Penguin solo, or share a freezer with other people.',
          style: GoogleFonts.quicksand(
            color: AppColors.textVariant,
            fontWeight: FontWeight.w600,
            fontSize: 13,
          ),
        ),
        const SizedBox(height: 12),
        if (_loading)
          const Center(child: CircularProgressIndicator(color: AppColors.primary))
        else if (_households.isNotEmpty) ...[
          Text(
            'Current household: ${_households.first['name']}',
            style: GoogleFonts.quicksand(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 10),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              onPressed: _working ? null : _createInvite,
              icon: const Icon(Icons.group_add, size: 18),
              label: const Text('Create invite code'),
            ),
          ),
        ] else ...[
          TextField(
            controller: _nameController,
            enabled: !_working,
            decoration: const InputDecoration(
              labelText: 'Household name',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 8),
          SizedBox(
            width: double.infinity,
            child: FilledButton(
              onPressed: _working ? null : _createHousehold,
              child: const Text('Create household'),
            ),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _inviteController,
            enabled: !_working,
            decoration: const InputDecoration(
              labelText: 'Invite code',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 8),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton(
              onPressed: _working ? null : _joinHousehold,
              child: const Text('Join with invite code'),
            ),
          ),
        ],
        if (_error != null) ...[
          const SizedBox(height: 8),
          Text(_error!, style: const TextStyle(color: Colors.red)),
        ],
      ],
    );
  }
}
