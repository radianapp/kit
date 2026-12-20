import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:[[ package_name ]]/features/settings/application/settings_provider.dart';

/// Layar pengaturan.
class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final settings = ref.watch(settingsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Pengaturan')),
      body: SwitchListTile(
        title: const Text('Notifikasi'),
        value: settings.notificationsEnabled,
        onChanged: ref.read(settingsProvider.notifier).setNotifications,
      ),
    );
  }
}
