import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';
import 'package:speech_to_text/speech_to_text.dart';

import 'config.dart';

void main() => runApp(const ShaheenaApp());

class ShaheenaApp extends StatelessWidget {
  const ShaheenaApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'SHAHEENA AI',
        debugShowCheckedModeBanner: false,
        theme: ThemeData.dark(useMaterial3: true).copyWith(
          colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFFA968C6), brightness: Brightness.dark),
        ),
        home: const ChatPage(),
      );
}

class Msg {
  final String role; // 'user' or 'assistant'
  final String text;
  Msg(this.role, this.text);
}

class ChatPage extends StatefulWidget {
  const ChatPage({super.key});
  @override
  State<ChatPage> createState() => _ChatPageState();
}

class _ChatPageState extends State<ChatPage> {
  final _input = TextEditingController();
  final _msgs = <Msg>[Msg('assistant', 'السلام علیکم! میں شاہینہ ہوں۔ آپ کیسے ہیں؟')];
  final _tts = FlutterTts();
  final _stt = SpeechToText();
  String _backend = kDefaultBackendUrl;
  String _esp32 = '';
  bool _sound = true, _busy = false, _listening = false;

  @override
  void initState() {
    super.initState();
    _loadPrefs();
  }

  Future<void> _loadPrefs() async {
    final p = await SharedPreferences.getInstance();
    setState(() {
      _backend = p.getString('backend') ?? kDefaultBackendUrl;
      _esp32 = p.getString('esp32') ?? '';
    });
  }

  Future<void> _send(String text) async {
    text = text.trim();
    if (text.isEmpty || _busy) return;
    final history = _msgs.map((m) => {'role': m.role, 'content': m.text}).toList();
    setState(() {
      _msgs.add(Msg('user', text));
      _busy = true;
      _input.clear();
    });
    String reply;
    try {
      await _maybeRunCommand(text);
      final r = await http
          .post(Uri.parse('$_backend/chat'),
              headers: {'Content-Type': 'application/json'},
              body: jsonEncode({'message': text, 'history': history}))
          .timeout(const Duration(seconds: 60));
      reply = r.statusCode == 200
          ? (jsonDecode(utf8.decode(r.bodyBytes))['reply'] as String)
          : 'سرور سے جواب نہیں آیا (${r.statusCode})';
    } catch (_) {
      reply = 'سرور تک رسائی نہیں ہو سکی۔ Settings میں Backend URL چیک کریں۔';
    }
    setState(() {
      _msgs.add(Msg('assistant', reply));
      _busy = false;
    });
    if (_sound) await _tts.speak(reply);
  }

  // Only a fixed "light on/off" command exists; nothing sensitive is automated.
  Future<void> _maybeRunCommand(String text) async {
    if (_esp32.isEmpty) return;
    try {
      final r = await http.post(Uri.parse('$_backend/command/interpret'),
          headers: {'Content-Type': 'application/json'}, body: jsonEncode({'text': text}));
      final action = jsonDecode(r.body)['action'];
      if (action == 'light_on') await http.get(Uri.parse('http://$_esp32/light/on'));
      if (action == 'light_off') await http.get(Uri.parse('http://$_esp32/light/off'));
    } catch (_) {}
  }

  Future<void> _listen() async {
    if (_listening) {
      await _stt.stop();
      setState(() => _listening = false);
      return;
    }
    if (await _stt.initialize()) {
      setState(() => _listening = true);
      await _stt.listen(
        localeId: 'ur_PK',
        onResult: (r) {
          if (r.finalResult) {
            setState(() => _listening = false);
            _send(r.recognizedWords);
          }
        },
      );
    }
  }

  Future<void> _settings() async {
    final b = TextEditingController(text: _backend);
    final e = TextEditingController(text: _esp32);
    await showDialog(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Settings'),
        content: Column(mainAxisSize: MainAxisSize.min, children: [
          TextField(controller: b, decoration: const InputDecoration(labelText: 'Backend URL (https)')),
          TextField(controller: e, decoration: const InputDecoration(labelText: 'ESP32 IP (optional)')),
        ]),
        actions: [
          TextButton(
            onPressed: () async {
              final p = await SharedPreferences.getInstance();
              await p.setString('backend', b.text.trim().replaceAll(RegExp(r'/+$'), ''));
              await p.setString('esp32', e.text.trim());
              if (c.mounted) Navigator.pop(c);
              _loadPrefs();
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: const Text('SHAHEENA AI'),
          actions: [
            IconButton(icon: Icon(_sound ? Icons.volume_up : Icons.volume_off), onPressed: () => setState(() => _sound = !_sound)),
            IconButton(icon: const Icon(Icons.delete_outline), onPressed: () => setState(() => _msgs.removeRange(1, _msgs.length))),
            IconButton(icon: const Icon(Icons.settings), onPressed: _settings),
          ],
        ),
        body: Column(children: [
          Expanded(
            child: ListView.builder(
              padding: const EdgeInsets.all(12),
              itemCount: _msgs.length,
              itemBuilder: (_, i) {
                final m = _msgs[i];
                final me = m.role == 'user';
                return Align(
                  alignment: me ? Alignment.centerRight : Alignment.centerLeft,
                  child: Container(
                    margin: const EdgeInsets.symmetric(vertical: 4),
                    padding: const EdgeInsets.all(12),
                    constraints: BoxConstraints(maxWidth: MediaQuery.of(context).size.width * 0.8),
                    decoration: BoxDecoration(
                      color: me ? const Color(0xFF8A50A8) : const Color(0xFF54376C),
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Text(m.text, textDirection: TextDirection.rtl),
                  ),
                );
              },
            ),
          ),
          if (_busy) const LinearProgressIndicator(),
          Padding(
            padding: const EdgeInsets.all(8),
            child: Row(children: [
              IconButton(icon: Icon(_listening ? Icons.stop_circle : Icons.mic), onPressed: _listen),
              Expanded(
                child: TextField(
                  controller: _input,
                  textDirection: TextDirection.rtl,
                  onSubmitted: _send,
                  decoration: const InputDecoration(hintText: 'شاہینہ سے کچھ کہیں...', border: OutlineInputBorder()),
                ),
              ),
              IconButton(icon: const Icon(Icons.send), onPressed: () => _send(_input.text)),
            ]),
          ),
        ]),
      );
}
