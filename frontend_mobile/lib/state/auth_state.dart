// Authentication state — Feature 2.0 Login & Registration Skeleton.
//
// Injected at app root via MultiProvider so both LoginScreen and
// MainNavigationScreen can read/write auth credentials without
// prop-drilling. Lives in its own file to avoid circular imports
// between main.dart and screens/login_screen.dart.

import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class AuthState extends ChangeNotifier {
  AuthState() {
    restoreSession();
  }

  static const _storage = FlutterSecureStorage();
  static const _tokenKey = 'fp_access_token';
  static const _userKey = 'fp_user_id';
  static const _emailKey = 'fp_email';

  // Starts true so LoadingScreen is shown at launch. The splash stays up
  // until the stored session has been read and the entrance animation ends.
  bool _animationDone = false;
  bool _sessionRestored = false;

  bool _isAuthenticated = false;
  bool _isOfflinePreview = false;
  bool _isKitchenPreview = false;
  int? _userId;
  String? _email;
  String? _token;

  String? get token => _token;

  /// Headers for protected API calls. Preview mode never calls this helper.
  Map<String, String> authHeaders({bool json = false}) {
    final value = _token;
    if (value == null || value.isEmpty) {
      throw StateError('No authenticated API session is available.');
    }
    return {
      'Authorization': 'Bearer $value',
      if (json) 'Content-Type': 'application/json',
    };
  }

  bool get isInitializing => !_animationDone || !_sessionRestored;
  bool get isAuthenticated => _isAuthenticated;
  bool get isOfflinePreview => _isOfflinePreview;
  bool get isKitchenPreview => _isKitchenPreview;
  int? get userId => _userId;
  String? get email => _email;

  /// Called by [LoadingScreen] when its entrance animation finishes.
  void setReady() {
    _animationDone = true;
    notifyListeners();
  }

  /// Reload a saved session. Missing plugins in widget tests are treated as signed out.
  Future<void> restoreSession() async {
    try {
      final token = await _storage.read(key: _tokenKey);
      final userId = await _storage.read(key: _userKey);
      final email = await _storage.read(key: _emailKey);
      if (token != null && token.isNotEmpty && userId != null && email != null) {
        _isAuthenticated = true;
        _token = token;
        _userId = int.tryParse(userId);
        _email = email;
      }
    } catch (_) {
      // Secure storage is unavailable in some test hosts.
    } finally {
      _sessionRestored = true;
      notifyListeners();
    }
  }

  /// Sets auth session after a successful /auth/login response.
  Future<void> login({
    required int userId,
    required String email,
    required String token,
  }) async {
    _isAuthenticated = true;
    _isOfflinePreview = false;
    _isKitchenPreview = false;
    _userId = userId;
    _email = email;
    _token = token;
    notifyListeners();
    try {
      await _storage.write(key: _tokenKey, value: token);
      await _storage.write(key: _userKey, value: userId.toString());
      await _storage.write(key: _emailKey, value: email);
    } catch (_) {
      // Persistence failure should not block the in-memory session.
    }
  }

  /// Skip the API and open the current (classic) app with mock data.
  void enterOfflinePreview() {
    _isAuthenticated = true;
    _isOfflinePreview = true;
    _isKitchenPreview = false;
    _userId = 0;
    _email = 'preview@offline';
    _token = null;
    notifyListeners();
  }

  /// Skip the API and open the Kitchen redesign prototype.
  void enterKitchenPreview() {
    _isAuthenticated = true;
    _isOfflinePreview = true;
    _isKitchenPreview = true;
    _userId = 0;
    _email = 'preview@kitchen';
    _token = null;
    notifyListeners();
  }

  /// Clears the in-memory session and the stored token.
  Future<void> logout() async {
    _isAuthenticated = false;
    _isOfflinePreview = false;
    _isKitchenPreview = false;
    _userId = null;
    _email = null;
    _token = null;
    notifyListeners();
    try {
      await _storage.delete(key: _tokenKey);
      await _storage.delete(key: _userKey);
      await _storage.delete(key: _emailKey);
    } catch (_) {
      // Sign-out still clears memory if storage is unavailable.
    }
  }
}
