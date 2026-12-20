import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:[[ package_name ]]/features/settings/application/settings_state.dart';

/// Mengelola pengaturan; ganti penyimpanannya (mis. shared_preferences) sesuai kebutuhan.
class SettingsNotifier extends Notifier<SettingsState> {
  @override
  SettingsState build() => const SettingsState();

  void setNotifications(bool value) => state = state.copyWith(notificationsEnabled: value);
}

final settingsProvider = NotifierProvider<SettingsNotifier, SettingsState>(SettingsNotifier.new);
