/// State pengaturan (immutable).
class SettingsState {
  const SettingsState({this.notificationsEnabled = true});

  final bool notificationsEnabled;

  SettingsState copyWith({bool? notificationsEnabled}) =>
      SettingsState(notificationsEnabled: notificationsEnabled ?? this.notificationsEnabled);
}
