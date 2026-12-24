import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../config.dart';
import '../offline/mock_data.dart';
import 'auth_state.dart';

class InventoryStore extends ChangeNotifier {
  List<Map<String, dynamic>> _items = [];
  bool _loading = false;
  bool _loaded = false;
  String? _error;

  List<Map<String, dynamic>> get items => List.unmodifiable(_items);
  bool get loading => _loading;
  bool get loaded => _loaded;
  String? get error => _error;

  int get totalCount => _items.fold<int>(
        0,
        (sum, item) => sum + ((item['quantity'] as int?) ?? 1),
      );

  int get expiringCount {
    final today = DateTime.now();
    final todayDate = DateTime(today.year, today.month, today.day);
    return _items.where((item) {
      final expiry = item['expiration_date'] as String?;
      if (expiry == null || expiry.isEmpty) return false;
      try {
        final parsed = DateTime.parse(expiry);
        final expDate = DateTime(parsed.year, parsed.month, parsed.day);
        final days = expDate.difference(todayDate).inDays;
        return days <= 6;
      } catch (_) {
        return false;
      }
    }).length;
  }

  Future<void> refresh(AuthState auth) async {
    _loading = true;
    _error = null;
    notifyListeners();
    try {
      if (auth.isOfflinePreview) {
        _items = mockInventoryItems()
            .map((item) => Map<String, dynamic>.from(item))
            .toList();
      } else {
        final response = await http
            .get(
              Uri.parse('$backendUrl/inventory'),
              headers: auth.authHeaders(),
            )
            .timeout(const Duration(seconds: 10));
        if (response.statusCode != 200) {
          throw Exception('Server returned ${response.statusCode}');
        }
        final decoded = jsonDecode(response.body) as List<dynamic>;
        _items = decoded
            .map((row) => Map<String, dynamic>.from(row as Map))
            .toList();
      }
    } catch (error) {
      _error = error.toString();
    } finally {
      _loading = false;
      _loaded = true;
      notifyListeners();
    }
  }

  Future<void> updateItem(
    AuthState auth, {
    required int itemId,
    int? quantity,
    String? productName,
    String? expirationDate,
  }) async {
    if (auth.isOfflinePreview) {
      _items = _items.map((item) {
        if (item['item_id'] != itemId) return item;
        return {
          ...item,
          if (quantity != null) 'quantity': quantity,
          if (productName != null) 'product_name': productName,
          if (expirationDate != null) 'expiration_date': expirationDate,
        };
      }).where((item) => (item['quantity'] as int? ?? 1) > 0).toList();
      notifyListeners();
      return;
    }
    final response = await http
        .patch(
          Uri.parse('$backendUrl/inventory/$itemId'),
          headers: auth.authHeaders(json: true),
          body: jsonEncode({
            if (quantity != null) 'quantity': quantity,
            if (productName != null) 'product_name': productName,
            if (expirationDate != null) 'expiration_date': expirationDate,
          }),
        )
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 200) {
      throw Exception('Could not update item (${response.statusCode}).');
    }
    await refresh(auth);
  }

  Future<void> deleteItem(AuthState auth, int itemId) async {
    if (auth.isOfflinePreview) {
      _items = _items.where((item) => item['item_id'] != itemId).toList();
      notifyListeners();
      return;
    }
    final response = await http
        .delete(
          Uri.parse('$backendUrl/inventory/$itemId'),
          headers: auth.authHeaders(),
        )
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 204) {
      throw Exception('Could not remove item (${response.statusCode}).');
    }
    await refresh(auth);
  }
}
