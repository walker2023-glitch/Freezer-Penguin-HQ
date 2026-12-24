import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';
import 'package:http/http.dart' as http;
import 'package:provider/provider.dart';

import '../config.dart';
import '../state/auth_state.dart';
import '../widgets/bento_card.dart';

class HuddleScreen extends StatefulWidget {
  const HuddleScreen({super.key});

  @override
  State<HuddleScreen> createState() => _HuddleScreenState();
}

class _HuddleScreenState extends State<HuddleScreen> {
  final _composer = TextEditingController();
  List<Map<String, dynamic>> _posts = [];
  bool _loading = true;
  bool _posting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _loadPosts());
  }

  @override
  void dispose() {
    _composer.dispose();
    super.dispose();
  }

  Future<void> _loadPosts() async {
    final auth = context.read<AuthState>();
    if (auth.isOfflinePreview) {
      setState(() {
        _posts = [
          {
            'post_id': 1,
            'author_email': 'preview@offline',
            'body': 'Offline preview posts stay local. Sign in to share with the Huddle.',
            'created_at': DateTime.now().toIso8601String(),
            'user_id': 0,
          },
        ];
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
      final response = await http
          .get(
            Uri.parse('$backendUrl/huddle/posts'),
            headers: auth.authHeaders(),
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode != 200) {
        throw Exception('Server returned ${response.statusCode}');
      }
      final decoded = jsonDecode(response.body) as List<dynamic>;
      if (!mounted) return;
      setState(() {
        _posts = decoded.map((row) => Map<String, dynamic>.from(row as Map)).toList();
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = 'Could not load Huddle posts: $error';
      });
    }
  }

  Future<void> _submitPost() async {
    final body = _composer.text.trim();
    if (body.isEmpty) return;
    final auth = context.read<AuthState>();
    if (auth.isOfflinePreview) {
      setState(() {
        _posts = [
          {
            'post_id': DateTime.now().millisecondsSinceEpoch,
            'author_email': auth.email ?? 'preview@offline',
            'body': body,
            'created_at': DateTime.now().toIso8601String(),
            'user_id': 0,
          },
          ..._posts,
        ];
        _composer.clear();
      });
      return;
    }
    setState(() => _posting = true);
    try {
      final response = await http
          .post(
            Uri.parse('$backendUrl/huddle/posts'),
            headers: auth.authHeaders(json: true),
            body: jsonEncode({'body': body}),
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode != 201) {
        throw Exception('Server returned ${response.statusCode}');
      }
      _composer.clear();
      await _loadPosts();
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not post: $error')),
      );
    } finally {
      if (mounted) setState(() => _posting = false);
    }
  }

  Future<void> _deletePost(int postId) async {
    final auth = context.read<AuthState>();
    if (auth.isOfflinePreview) {
      setState(() => _posts.removeWhere((post) => post['post_id'] == postId));
      return;
    }
    final response = await http
        .delete(
          Uri.parse('$backendUrl/huddle/posts/$postId'),
          headers: auth.authHeaders(),
        )
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 204 && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not delete that post.')),
      );
      return;
    }
    await _loadPosts();
  }

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthState>();
    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
      children: [
        Text(
          'The Huddle',
          style: GoogleFonts.quicksand(fontSize: 28, fontWeight: FontWeight.bold),
        ),
        const Text(
          'Share what you cooked, saved, or learned from the freezer.',
          style: TextStyle(color: AppColors.textVariant, fontSize: 16),
        ),
        const SizedBox(height: 16),
        BentoCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              TextField(
                controller: _composer,
                minLines: 2,
                maxLines: 4,
                decoration: const InputDecoration(
                  hintText: 'Write a Huddle post…',
                  border: InputBorder.none,
                ),
              ),
              Align(
                alignment: Alignment.centerRight,
                child: FilledButton.icon(
                  onPressed: _posting ? null : _submitPost,
                  icon: const Icon(Icons.send, size: 18),
                  label: Text(_posting ? 'Posting…' : 'Post'),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        if (_loading)
          const Padding(
            padding: EdgeInsets.only(top: 32),
            child: Center(child: CircularProgressIndicator(color: AppColors.primary)),
          )
        else if (_error != null)
          Text(_error!, textAlign: TextAlign.center)
        else if (_posts.isEmpty)
          const Padding(
            padding: EdgeInsets.only(top: 24),
            child: Text(
              'No posts yet. Be the first to share a freezer win.',
              textAlign: TextAlign.center,
              style: TextStyle(color: AppColors.textVariant, fontWeight: FontWeight.w600),
            ),
          )
        else
          for (final post in _posts) ...[
            BentoCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          (post['author_email'] as String?) ?? 'Penguin',
                          style: GoogleFonts.quicksand(fontWeight: FontWeight.w800),
                        ),
                      ),
                      if (post['user_id'] == auth.userId || auth.isOfflinePreview)
                        IconButton(
                          tooltip: 'Delete post',
                          onPressed: () => _deletePost(post['post_id'] as int),
                          icon: const Icon(Icons.delete_outline, size: 20),
                        ),
                    ],
                  ),
                  Text(post['body'] as String? ?? ''),
                  const SizedBox(height: 8),
                  Text(
                    (post['created_at'] as String?) ?? '',
                    style: const TextStyle(color: AppColors.textVariant, fontSize: 12),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 12),
          ],
      ],
    );
  }
}
