import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:[[ package_name ]]/features/settings/application/settings_provider.dart';

void main() {
  test('notifikasi aktif secara bawaan dan bisa dimatikan', () {
    final container = ProviderContainer();
    addTearDown(container.dispose);
    expect(container.read(settingsProvider).notificationsEnabled, isTrue);
    container.read(settingsProvider.notifier).setNotifications(false);
    expect(container.read(settingsProvider).notificationsEnabled, isFalse);
  });
}
