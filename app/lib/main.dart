import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:local_auth/local_auth.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:http/http.dart' as http;
import 'package:url_launcher/url_launcher.dart';

import 'firebase_options.dart';

const Color kNsBg = Color(0xFF07132C);
const Color kNsBg2 = Color(0xFF07132C);
const Color kNsCard = Color(0xFF10203A);
const Color kNsCardAlt = Color(0xFF162643);
const String kSentinelAppVersion = '2.0.0+93';

const Color kNsAccent = Color(0xFF59E5A5);
const Color kNsAccentSoft = Color(0xFF7FE8B8);
const Color kNsNightAccent = Color(0xFF54D8FF);
const Color kNsNightAccentSoft = Color(0xFF8BE8FF);
const Color kNsNightBg = Color(0xFF020A18);
const Color kNsNightCard = Color(0xFF0B1830);
const Color kNsNightCardAlt = Color(0xFF102342);
const Color kNsEmergencyAccent = Color(0xFFFF6473);
const Color kNsEmergencyBg = Color(0xFF140B16);
const Color kNsEmergencyCard = Color(0xFF251421);
const Color kNsEmergencyCardAlt = Color(0xFF341923);
const Color kNsWarningAccent = Color(0xFFFFB347);
const Color kNsWarningAccentSoft = Color(0xFFFFD796);
const Color kNsWarningBg = Color(0xFF140E07);
const Color kNsWarningCard = Color(0xFF241507);
const Color kNsWarningCardAlt = Color(0xFF3A220A);
const Color kNsCriticalAccent = Color(0xFFB388FF);
const Color kNsCriticalAccentSoft = Color(0xFFD8BEFF);
const Color kNsCriticalCard = Color(0xFF191129);
const Color kNsCriticalCardAlt = Color(0xFF2B1A48);
const Color kNsTextSoft = Color(0xFFB9C7E6);


enum _SentinelVisualMode { normal, night, warning, critical, emergency }

class _SentinelPalette {
  const _SentinelPalette({
    required this.accent,
    required this.accentSoft,
    required this.background,
    required this.card,
    required this.cardAlt,
  });

  final Color accent;
  final Color accentSoft;
  final Color background;
  final Color card;
  final Color cardAlt;
}

const _SentinelPalette _normalPalette = _SentinelPalette(
  accent: kNsAccent,
  accentSoft: kNsAccentSoft,
  background: kNsBg,
  card: kNsCard,
  cardAlt: kNsCardAlt,
);

const _SentinelPalette _nightPalette = _SentinelPalette(
  accent: kNsNightAccent,
  accentSoft: kNsNightAccentSoft,
  background: kNsNightBg,
  card: kNsNightCard,
  cardAlt: kNsNightCardAlt,
);

const _SentinelPalette _warningPalette = _SentinelPalette(
  accent: kNsWarningAccent,
  accentSoft: kNsWarningAccentSoft,
  background: kNsWarningBg,
  card: kNsWarningCard,
  cardAlt: kNsWarningCardAlt,
);

const _SentinelPalette _criticalPalette = _SentinelPalette(
  accent: kNsCriticalAccent,
  accentSoft: kNsCriticalAccentSoft,
  background: Color(0xFF0F0A1B),
  card: kNsCriticalCard,
  cardAlt: kNsCriticalCardAlt,
);

const _SentinelPalette _emergencyPalette = _SentinelPalette(
  accent: kNsEmergencyAccent,
  accentSoft: Color(0xFFFFA7B0),
  background: kNsEmergencyBg,
  card: kNsEmergencyCard,
  cardAlt: kNsEmergencyCardAlt,
);

_SentinelPalette _sentinelPalette(_SentinelVisualMode mode) {
  return switch (mode) {
    _SentinelVisualMode.normal => _normalPalette,
    _SentinelVisualMode.night => _nightPalette,
    _SentinelVisualMode.warning => _warningPalette,
    _SentinelVisualMode.critical => _criticalPalette,
    _SentinelVisualMode.emergency => _emergencyPalette,
  };
}

ThemeData _sentinelThemeData(_SentinelVisualMode mode) {
  final palette = _sentinelPalette(mode);
  return ThemeData(
    brightness: Brightness.dark,
    colorScheme: ColorScheme.fromSeed(
      seedColor: palette.accent,
      brightness: Brightness.dark,
    ).copyWith(
      primary: palette.accent,
      secondary: palette.accentSoft,
      surface: palette.card,
      onSurfaceVariant: kNsTextSoft,
    ),
    scaffoldBackgroundColor: palette.background,
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.transparent,
      foregroundColor: Colors.white,
      elevation: 0,
      surfaceTintColor: Colors.transparent,
      centerTitle: false,
    ),
    cardTheme: CardThemeData(
      elevation: 0,
      margin: EdgeInsets.zero,
      color: palette.card,
      surfaceTintColor: Colors.transparent,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.all(Radius.circular(18)),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Colors.transparent,
      indicatorColor: Colors.transparent,
      labelTextStyle: WidgetStateProperty.resolveWith((states) => TextStyle(
        fontSize: 12,
        color: states.contains(WidgetState.selected)
            ? palette.accent
            : Colors.white60,
        fontWeight: states.contains(WidgetState.selected)
            ? FontWeight.w600
            : FontWeight.w500,
      )),
      iconTheme: WidgetStateProperty.resolveWith((states) => IconThemeData(
        color: states.contains(WidgetState.selected)
            ? palette.accent
            : Colors.white60,
        size: states.contains(WidgetState.selected) ? 29 : 27,
      )),
    ),
    switchTheme: SwitchThemeData(
      thumbColor: WidgetStateProperty.resolveWith((states) =>
          states.contains(WidgetState.selected)
              ? Colors.white
              : const Color(0xFFD9D9E8)),
      trackColor: WidgetStateProperty.resolveWith((states) =>
          states.contains(WidgetState.selected)
              ? palette.accent.withValues(alpha: 0.78)
              : Colors.white24),
      trackOutlineColor: const WidgetStatePropertyAll(Colors.transparent),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: palette.cardAlt,
      contentTextStyle: const TextStyle(color: Colors.white),
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
    ),
    useMaterial3: true,
  );
}

final ValueNotifier<_SentinelVisualMode> _sentinelVisualMode =
    ValueNotifier<_SentinelVisualMode>(_SentinelVisualMode.normal);

Color _sentinelStateAccent(BuildContext context, String state) {
  return switch (state) {
    'critical' => kNsCriticalAccent,
    'warning' => kNsWarningAccent,
    'up' => Theme.of(context).colorScheme.primary,
    _ => Theme.of(context).colorScheme.onSurfaceVariant,
  };
}

class _MascotProfile {
  const _MascotProfile({
    required this.id,
    required this.label,
    required this.normalAsset,
    required this.emergencyAsset,
    required this.nightAsset,
    required this.warningAsset,
    required this.criticalAsset,
  });

  final String id;
  final String label;
  final String normalAsset;
  final String emergencyAsset;
  final String nightAsset;
  final String warningAsset;
  final String criticalAsset;
}

const List<_MascotProfile> kMascotProfiles = <_MascotProfile>[
  _MascotProfile(
    id: 'pepe',
    label: 'Pepe',
    normalAsset: 'assets/fraido/pepe_normal.png',
    emergencyAsset: 'assets/fraido/pepe_emergency.png',
    nightAsset: 'assets/fraido/pepe_night.png',
    warningAsset: 'assets/fraido/pepe_warning.png',
    criticalAsset: 'assets/fraido/pepe_critical.png',
  ),
  _MascotProfile(
    id: 'fry',
    label: 'Fry',
    normalAsset: 'assets/fraido/fry_normal.png',
    emergencyAsset: 'assets/fraido/fry_emergency.png',
    nightAsset: 'assets/fraido/fry_night.png',
    warningAsset: 'assets/fraido/fry_warning.png',
    criticalAsset: 'assets/fraido/fry_critical.png',
  ),
];

_MascotProfile _mascotProfileById(String? id) {
  for (final profile in kMascotProfiles) {
    if (profile.id == id) return profile;
  }
  return kMascotProfiles.first;
}

String _normalizeAttentionLevel(dynamic value) {
  final raw = value?.toString().trim().toLowerCase() ?? '';
  switch (raw) {
    case 'critical':
    case 'critico':
      return 'critical';
    case 'warning':
    case 'attenzione':
      return 'warning';
    default:
      return 'none';
  }
}

String _attentionLevelFromSummary(Map<String, dynamic>? value) {
  if (value == null) return 'none';

  final normalized = _normalizeAttentionLevel(value['attention_level']);
  if (normalized != 'none') return normalized;

  final bySeverity = value['by_severity'];
  if (bySeverity is Map) {
    final critical = bySeverity['CRITICO'];
    if (critical is num && critical > 0) return 'critical';
    final warning = bySeverity['ATTENZIONE'];
    if (warning is num && warning > 0) return 'warning';
  }

  return 'none';
}

Color _attentionAccent(String level) {
  switch (_normalizeAttentionLevel(level)) {
    case 'critical':
      return kNsCriticalAccent;
    case 'warning':
      return kNsWarningAccent;
    default:
      return kNsAccent;
  }
}

Color _attentionAccentSoft(String level) {
  switch (_normalizeAttentionLevel(level)) {
    case 'critical':
      return kNsCriticalAccentSoft;
    case 'warning':
      return kNsWarningAccentSoft;
    default:
      return kNsAccentSoft;
  }
}

String _attentionLabel(String level) {
  switch (_normalizeAttentionLevel(level)) {
    case 'critical':
      return 'Evento critico';
    case 'warning':
      return 'Attenzione richiesta';
    default:
      return 'Sistema regolare';
  }
}

String _friendlyEventCategory(dynamic value) {
  switch (value?.toString()) {
    case 'backup':
      return 'Backup';
    case 'user':
      return 'Utente';
    case 'unknown_device':
      return 'Dispositivo sconosciuto';
    case 'service':
      return 'Servizio';
    case 'network':
      return 'Rete';
    case 'critical':
      return 'Critico';
    default:
      return 'Sistema';
  }
}

bool _isHiddenTechnicalEvent(Map<String, dynamic> event) {
  // L'API espone la decisione autorevole di visibilità dentro ui.visible.
  // L'app non ricostruisce la policy: la applica soltanto.
  final ui = event['ui'];
  if (ui is Map && ui['visible'] == false) return true;

  // Compatibilità con eventuali record/API precedenti che espongono visible
  // al primo livello.
  if (event['visible'] == false) return true;

  final type = event['event_type']?.toString() ?? '';
  final policy = event['notification_policy']?.toString() ?? '';
  return type == 'user_action.register_push_device' ||
      type == 'notifier.started' ||
      type == 'event_monitor.started' ||
      type == 'incident.batch_notification' ||
      policy == 'correlated_child';
}

String _mascotAssetForState(
  _MascotProfile mascot, {
  required bool emergencyMode,
  required bool quietModeEnabled,
  required String attentionLevel,
}) {
  if (emergencyMode) return mascot.emergencyAsset;
  switch (_normalizeAttentionLevel(attentionLevel)) {
    case 'critical':
      return mascot.criticalAsset;
    case 'warning':
      return mascot.warningAsset;
    default:
      return quietModeEnabled ? mascot.nightAsset : mascot.normalAsset;
  }
}


String _deviceCategoryLabel(String value) {
  return switch (value) {
    'camera' => 'Telecamera',
    'network' => 'Rete',
    'server' => 'Server / NAS',
    'computer' => 'Computer',
    'mobile' => 'Telefono / Tablet',
    'multimedia' => 'TV / Multimedia',
    'iot' => 'Domotica / IoT',
    _ => 'Altro',
  };
}

IconData _deviceCategoryIcon(String value) {
  return switch (value) {
    'camera' => Icons.videocam_outlined,
    'network' => Icons.router_outlined,
    'server' => Icons.dns_outlined,
    'computer' => Icons.computer_outlined,
    'mobile' => Icons.smartphone_outlined,
    'multimedia' => Icons.tv_outlined,
    'iot' => Icons.sensors_outlined,
    _ => Icons.devices_other_outlined,
  };
}


@pragma('vm:entry-point')
Future<void> _firebaseMessagingBackgroundHandler(
  RemoteMessage message,
) async {
  await Firebase.initializeApp(
    options: DefaultFirebaseOptions.currentPlatform,
  );
}

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();

  await Firebase.initializeApp(
    options: DefaultFirebaseOptions.currentPlatform,
  );

  FirebaseMessaging.onBackgroundMessage(
    _firebaseMessagingBackgroundHandler,
  );

  runApp(_SentinelAuthBootstrap(child: const NetworkSentinelApp()));
}


class _SentinelAuthBootstrap extends StatelessWidget {
  const _SentinelAuthBootstrap({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return _SentinelAppLock(child: child);
  }
}

class _SentinelAppLock extends StatefulWidget {
  const _SentinelAppLock({required this.child});

  final Widget child;

  @override
  State<_SentinelAppLock> createState() => _SentinelAppLockState();
}

class _SentinelAppLockState extends State<_SentinelAppLock>
    with WidgetsBindingObserver {
  static const _enabledKey = 'app_lock_enabled';
  static const _timeoutKey = 'app_lock_timeout_minutes';

  final LocalAuthentication _localAuth = LocalAuthentication();

  bool _loading = true;
  bool _locked = true;
  bool _lockEnabled = true;
  bool _authInProgress = false;
  int _timeoutMinutes = 1;
  DateTime? _backgroundAt;
  String? _errorMessage;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _loadSettingsAndUnlock();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Future<void> _loadSettingsAndUnlock() async {
    final preferences = await SharedPreferences.getInstance();
    _lockEnabled = preferences.getBool(_enabledKey) ?? true;
    _timeoutMinutes = preferences.getInt(_timeoutKey) ?? 1;

    if (!_lockEnabled) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _locked = false;
      });
      return;
    }

    if (!mounted) return;
    setState(() => _loading = false);
    await _authenticate();
  }

  Future<void> _authenticate() async {
    if (_authInProgress || !_lockEnabled) return;

    setState(() {
      _authInProgress = true;
      _errorMessage = null;
    });

    try {
      final supported = await _localAuth.isDeviceSupported();

      if (!supported) {
        if (!mounted) return;
        setState(() {
          _errorMessage =
              'Configura un blocco schermo sicuro sul telefono.';
        });
        return;
      }

      final authenticated = await _localAuth.authenticate(
        localizedReason: 'Sblocca Network Sentinel',
        biometricOnly: false,
        persistAcrossBackgrounding: true,
      );

      if (!mounted) return;
      setState(() {
        _locked = !authenticated;
        if (!authenticated) {
          _errorMessage = 'Autenticazione non completata.';
        }
      });
    } on PlatformException catch (error) {
      if (!mounted) return;
      setState(() {
        _errorMessage =
            'Autenticazione non disponibile: '
            '${error.message ?? error.code}';
      });
    } finally {
      if (mounted) {
        setState(() => _authInProgress = false);
      }
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!_lockEnabled) return;

    if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.inactive ||
        state == AppLifecycleState.detached) {
      _backgroundAt ??= DateTime.now();
      return;
    }

    if (state == AppLifecycleState.resumed) {
      final backgroundAt = _backgroundAt;
      _backgroundAt = null;
      if (backgroundAt == null) return;

      final elapsed = DateTime.now().difference(backgroundAt);
      if (elapsed >= Duration(minutes: _timeoutMinutes)) {
        setState(() => _locked = true);
        _authenticate();
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const MaterialApp(
        debugShowCheckedModeBanner: false,
        home: Scaffold(
          body: Center(child: CircularProgressIndicator()),
        ),
      );
    }

    if (!_locked || !_lockEnabled) {
      return widget.child;
    }

    return MaterialApp(
      debugShowCheckedModeBanner: false,
      themeMode: ThemeMode.dark,
      darkTheme: ThemeData.dark(useMaterial3: true),
      home: Scaffold(
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(28),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                const Icon(Icons.shield_outlined, size: 72),
                const SizedBox(height: 20),
                const Text(
                  'Network Sentinel bloccato',
                  textAlign: TextAlign.center,
                  style: TextStyle(
                    fontSize: 26,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 10),
                const Text(
                  'Usa impronta digitale, PIN, password o sequenza '
                  'del telefono per accedere.',
                  textAlign: TextAlign.center,
                ),
                if (_errorMessage != null) ...[
                  const SizedBox(height: 18),
                  Text(_errorMessage!, textAlign: TextAlign.center),
                ],
                const SizedBox(height: 24),
                FilledButton.icon(
                  onPressed: _authInProgress ? null : _authenticate,
                  icon: _authInProgress
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                          ),
                        )
                      : const Icon(Icons.fingerprint),
                  label: const Padding(
                    padding: EdgeInsets.symmetric(vertical: 12),
                    child: Text('SBLOCCA'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class SentinelSensitiveAction {
  static final LocalAuthentication _auth = LocalAuthentication();

  static Future<bool> confirm(
    BuildContext context, {
    required String reason,
  }) async {
    try {
      return await _auth.authenticate(
        localizedReason: reason,
        biometricOnly: false,
        persistAcrossBackgrounding: true,
      );
    } on PlatformException catch (error) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(
              'Autenticazione non disponibile: '
              '${error.message ?? error.code}',
            ),
          ),
        );
      }
      return false;
    }
  }
}

class SentinelApiConfig {
  static String apiUrl = 'http://192.168.10.150:8088';
  static String apiKey = '';
}

class NetworkSentinelApp extends StatelessWidget {
  const NetworkSentinelApp({super.key});

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<_SentinelVisualMode>(
      valueListenable: _sentinelVisualMode,
      builder: (context, visualMode, _) {
        return MaterialApp(
          title: 'Network Sentinel',
          debugShowCheckedModeBanner: false,
          theme: _sentinelThemeData(visualMode),
          home: const SentinelHomePage(),
        );
      },
    );
  }
}

class SentinelHomePage extends StatefulWidget {
  const SentinelHomePage({super.key});

  @override
  State<SentinelHomePage> createState() => _SentinelHomePageState();
}

class _SentinelHomePageState extends State<SentinelHomePage> with WidgetsBindingObserver {
  static const String defaultApiUrl = 'http://192.168.10.150:8088';

  String apiUrl = defaultApiUrl;
  String apiKey = '';

  Map<String, dynamic>? summary;
  Map<String, dynamic> overviewNetwork = {};
  Map<String, dynamic> systemStatus = {};
  List<dynamic> devices = [];

  bool loading = true;
  String? errorMessage;
  int currentIndex = 0;
  DateTime? lastUpdated;
  _DeviceFilter pendingDeviceFilter = _DeviceFilter.all;
  String pushRegistrationStatus = 'Non inizializzato';
  bool quietModeEnabled = false;
  bool quietModeUpdating = false;
  String selectedMascotId = 'pepe';
  int unreadEventCount = 0;
  Map<String, dynamic> eventAttentionSummary = {};
  Timer? _autoRefreshTimer;
  bool _refreshInProgress = false;
  bool _appIsActive = true;
  int _consecutiveRefreshFailures = 0;
  DateTime? _nextAutomaticRefreshAllowed;
  String? refreshWarning;
  String _wireGuardState = 'unknown';
  bool _wireGuardStateLoading = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _WireGuardAutoAccess.setAutoConnectEnabled(true);
    _loadSettingsAndData();
    _refreshWireGuardState();
    _startAutoRefresh();
  }

  void _startAutoRefresh() {
    _autoRefreshTimer?.cancel();
    if (!_appIsActive) return;

    _autoRefreshTimer = Timer.periodic(
      const Duration(seconds: 10),
      (_) {
        final nextAllowed = _nextAutomaticRefreshAllowed;
        final backoffElapsed = nextAllowed == null ||
            !DateTime.now().isBefore(nextAllowed);
        if (mounted &&
            _appIsActive &&
            apiKey.isNotEmpty &&
            !_refreshInProgress &&
            backoffElapsed) {
          _refreshData(showLoading: false);
        }
      },
    );
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _appIsActive = true;
      _startAutoRefresh();
      _refreshWireGuardState();
      if (apiKey.isNotEmpty && !_refreshInProgress) {
        _refreshData(showLoading: false);
      }
      return;
    }

    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused ||
        state == AppLifecycleState.detached ||
        state == AppLifecycleState.hidden) {
      _appIsActive = false;
      _autoRefreshTimer?.cancel();
      _autoRefreshTimer = null;
    }
  }

  @override
  void dispose() {
    _autoRefreshTimer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Future<void> _refreshWireGuardState() async {
    if (_wireGuardStateLoading) return;

    if (mounted) {
      setState(() {
        _wireGuardStateLoading = true;
      });
    }

    try {
      final state = await _WireGuardBridge.status();
      if (!mounted) return;
      setState(() {
        _wireGuardState = state;
        _wireGuardStateLoading = false;
      });
    } on PlatformException {
      if (!mounted) return;
      setState(() {
        _wireGuardState = 'unknown';
        _wireGuardStateLoading = false;
      });
    }
  }

  Future<void> _openWireGuardPage() async {
    await Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        builder: (_) => const _WireGuardPage(),
      ),
    );
    if (!mounted) return;
    await _refreshWireGuardState();
  }

  Future<void> _handleExplicitAppExit() async {
    // Prima blocchiamo qualsiasi nuovo fallback automatico: un refresh già
    // in corso può fallire proprio mentre stiamo uscendo e non deve
    // riaccendere WireGuard dopo il disconnect.
    _appIsActive = false;
    _autoRefreshTimer?.cancel();
    _autoRefreshTimer = null;
    _WireGuardAutoAccess.setAutoConnectEnabled(false);

    // Non spegne tunnel manuali. Chiude soltanto un tunnel di cui
    // Sentinel ha registrato la proprietà automatica.
    await _WireGuardAutoAccess.disconnectIfAutoManaged();

    if (!mounted) return;
    SystemNavigator.pop();
  }

  Future<void> _loadSettingsAndData() async {
    final prefs = await SharedPreferences.getInstance();

    apiUrl = prefs.getString('api_url') ?? defaultApiUrl;
    apiKey = prefs.getString('api_key') ?? '';
    selectedMascotId = prefs.getString('selected_mascot') ?? 'pepe';
    SentinelApiConfig.apiUrl = apiUrl;
    SentinelApiConfig.apiKey = apiKey;

    if (apiKey.isEmpty) {
      if (mounted) {
        setState(() {
          loading = false;
        });
      }
      return;
    }

    await _refreshData();
    await _initializePushRegistration();
  }

  Future<void> _initializePushRegistration() async {
    try {
      final messaging = FirebaseMessaging.instance;

      await messaging.requestPermission(
        alert: true,
        badge: true,
        sound: true,
      );

      final token = await messaging.getToken();
      if (token == null || token.isEmpty) {
        if (mounted) {
          setState(() {
            pushRegistrationStatus = 'Token Firebase non disponibile';
          });
        }
        return;
      }

      await _registerFcmToken(token);

      messaging.onTokenRefresh.listen((newToken) async {
        await _registerFcmToken(newToken);
      });
    } catch (error) {
      if (mounted) {
        setState(() {
          pushRegistrationStatus =
              'Registrazione push non riuscita: $error';
        });
      }
    }
  }

  Future<void> _registerFcmToken(String token) async {
    final response = await http
        .post(
          Uri.parse('$apiUrl/api/v1/push/register'),
          headers: <String, String>{
            ..._headers,
            'Content-Type': 'application/json',
          },
          body: jsonEncode(<String, dynamic>{
            'token': token,
            'platform': 'android',
            'device_name': 'Network Sentinel Android',
          }),
        )
        .timeout(const Duration(seconds: 10));

    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw Exception(
        'API ${response.statusCode}: ${response.body}',
      );
    }

    if (mounted) {
      setState(() {
        pushRegistrationStatus = 'Telefono registrato su Firebase';
      });
    }
  }

  Map<String, String> get _headers => <String, String>{
        'X-API-Key': apiKey,
        'Accept': 'application/json',
      };

  Future<bool> _probeApiRoute() async {
    try {
      await http
          .get(Uri.parse('$apiUrl/health'))
          .timeout(const Duration(seconds: 2));
      // Qualunque risposta HTTP prova che la route verso l'API è raggiungibile.
      // Non interpretiamo qui stato/semantica applicativa.
      return true;
    } on TimeoutException {
      return false;
    } on http.ClientException {
      return false;
    }
  }

  Future<void> _ensureFastApiAccess() async {
    if (!_appIsActive || apiUrl != defaultApiUrl) {
      return;
    }

    // Se WireGuard è già UP non serve sondare la LAN.
    try {
      final state = await _WireGuardBridge.status();
      if (state == 'up') {
        if (mounted && _wireGuardState != 'up') {
          setState(() {
            _wireGuardState = 'up';
          });
        }
        return;
      }
    } on PlatformException {
      // Lo stato VPN non verificabile non è un guasto API:
      // proseguiamo con il probe di route.
    }

    final routeReachable = await _probeApiRoute();
    if (routeReachable || !_appIsActive) {
      return;
    }

    final tunnelReady = await _WireGuardAutoAccess.tryRecoverApiAccess();
    if (tunnelReady && mounted) {
      setState(() {
        _wireGuardState = 'up';
      });
    }
  }

  Future<List<http.Response>> _fetchCoreResponses() {
    return Future.wait([
      http
          .get(Uri.parse('$apiUrl/api/v1/summary'), headers: _headers)
          .timeout(const Duration(seconds: 10)),
      http
          .get(Uri.parse('$apiUrl/api/v1/devices'), headers: _headers)
          .timeout(const Duration(seconds: 10)),
      http
          .get(
            Uri.parse('$apiUrl/api/v1/metrics/fritz-network?range=6h'),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 15)),
      http
          .get(
            Uri.parse(
              '$apiUrl/api/v1/event-log/attention-summary?reader_id=owner',
            ),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 10)),
      http
          .get(
            Uri.parse('$apiUrl/api/v1/system-status'),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 10)),
    ]);
  }

  bool _isApiTransportFailure(Object error) {
    return error is TimeoutException || error is http.ClientException;
  }

  Future<void> _refreshData({bool showLoading = true}) async {
    if (apiKey.isEmpty) {
      setState(() {
        loading = false;
        errorMessage = 'Configura la chiave API nelle impostazioni.';
      });
      return;
    }

    if (_refreshInProgress) return;
    _refreshInProgress = true;

    if (showLoading) {
      setState(() {
        loading = true;
        errorMessage = null;
        refreshWarning = null;
      });
    }

    try {
      // Probe rapido soltanto per la route LAN predefinita.
      // Se siamo fuori LAN e c'è un profilo WireGuard, evita di aspettare
      // il timeout completo delle richieste Home prima del fallback.
      await _ensureFastApiAccess();

      late List<http.Response> responses;

      try {
        responses = await _fetchCoreResponses();
      } catch (firstError) {
        final canUseWireGuard =
            _appIsActive &&
            apiUrl == defaultApiUrl &&
            _isApiTransportFailure(firstError);

        if (!canUseWireGuard) {
          rethrow;
        }

        final tunnelReady =
            await _WireGuardAutoAccess.tryRecoverApiAccess();

        if (!tunnelReady) {
          rethrow;
        }

        if (mounted) {
          setState(() {
            _wireGuardState = 'up';
          });
        }

        // Un solo retry: niente loop, niente reconnect continui.
        responses = await _fetchCoreResponses();
      }

      if (responses[0].statusCode != 200) {
        throw Exception(
          'Riepilogo: HTTP ${responses[0].statusCode} - ${responses[0].body}',
        );
      }

      if (responses[1].statusCode != 200) {
        throw Exception(
          'Dispositivi: HTTP ${responses[1].statusCode} - ${responses[1].body}',
        );
      }

      final decodedSummary =
          jsonDecode(responses[0].body) as Map<String, dynamic>;
      final decodedDevices = jsonDecode(responses[1].body) as List<dynamic>;
      final decodedNetwork = responses[2].statusCode == 200
          ? jsonDecode(responses[2].body) as Map<String, dynamic>
          : <String, dynamic>{};
      final decodedAttention = responses[3].statusCode == 200
          ? jsonDecode(responses[3].body) as Map<String, dynamic>
          : <String, dynamic>{};
      final decodedSystemStatus = responses[4].statusCode == 200
          ? jsonDecode(responses[4].body) as Map<String, dynamic>
          : <String, dynamic>{};

      if (!mounted) return;

      setState(() {
        summary = decodedSummary;
        final quietMode = decodedSummary['quiet_mode'];
        quietModeEnabled = quietMode is Map<String, dynamic>
            ? quietMode['enabled'] == true
            : false;
        devices = decodedDevices;
        overviewNetwork =
            decodedNetwork['current'] as Map<String, dynamic>? ?? {};
        unreadEventCount = decodedAttention['total'] is num
            ? (decodedAttention['total'] as num).toInt()
            : 0;
        eventAttentionSummary = decodedAttention;
        systemStatus = decodedSystemStatus;
        lastUpdated = DateTime.now();
        loading = false;
        errorMessage = null;
        refreshWarning = null;
        _consecutiveRefreshFailures = 0;
        _nextAutomaticRefreshAllowed = null;
      });
    } catch (error) {
      if (!mounted) return;

      _consecutiveRefreshFailures += 1;
      final backoffSeconds =
          (_consecutiveRefreshFailures * 10).clamp(10, 30).toInt();
      _nextAutomaticRefreshAllowed =
          DateTime.now().add(Duration(seconds: backoffSeconds));

      setState(() {
        loading = false;
        if (summary != null) {
          errorMessage = null;
          refreshWarning =
              'Aggiornamento temporaneamente non disponibile. Ultimi dati validi mantenuti.';
        } else {
          errorMessage = error.toString();
          refreshWarning = null;
        }
      });
    } finally {
      _refreshInProgress = false;
    }
  }

  Future<void> _openSettings() async {
    final result = await Navigator.of(context).push<Map<String, String>>(
      MaterialPageRoute<Map<String, String>>(
        builder: (_) => _SettingsPage(
          apiUrl: apiUrl,
          apiKey: apiKey,
          selectedMascotId: selectedMascotId,
          pushRegistrationStatus: pushRegistrationStatus,
          quietModeEnabled: quietModeEnabled,
          quietModeUpdating: quietModeUpdating,
          onQuietModeChanged: _setQuietMode,
        ),
      ),
    );

    if (!mounted) return;
    await _refreshWireGuardState();
    if (result == null || !mounted) return;

    final newApiUrl = (result['api_url'] ?? apiUrl)
        .trim()
        .replaceAll(RegExp(r'/$'), '');
    final newApiKey = (result['api_key'] ?? apiKey).trim();
    final newMascotId = result['selected_mascot'] ?? selectedMascotId;

    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('api_url', newApiUrl);
    await prefs.setString('api_key', newApiKey);
    await prefs.setString('selected_mascot', newMascotId);

    setState(() {
      apiUrl = newApiUrl;
      apiKey = newApiKey;
      selectedMascotId = newMascotId;
      SentinelApiConfig.apiUrl = newApiUrl;
      SentinelApiConfig.apiKey = newApiKey;
    });

    await _refreshData();
    await _initializePushRegistration();
  }

  Future<void> _setQuietMode(bool enabled) async {
    if (quietModeUpdating) return;

    setState(() {
      quietModeUpdating = true;
    });

    try {
      final response = await http
          .post(
            Uri.parse('$apiUrl/api/v1/quiet-mode'),
            headers: <String, String>{
              ..._headers,
              'Content-Type': 'application/json',
            },
            body: jsonEncode(<String, dynamic>{
              'enabled': enabled,
            }),
          )
          .timeout(const Duration(seconds: 10));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      if (!mounted) return;

      setState(() {
        quietModeEnabled = decoded['enabled'] == true;
        quietModeUpdating = false;
        final currentSummary = summary;
        if (currentSummary != null) {
          currentSummary['quiet_mode'] = decoded;
        }
      });

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            quietModeEnabled
                ? 'Modalità notturna attivata: notifiche silenziate.'
                : 'Modalità notturna disattivata: notifiche riattivate.',
          ),
        ),
      );
    } catch (error) {
      if (!mounted) return;
      setState(() {
        quietModeUpdating = false;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Aggiornamento modalità notturna non riuscito: $error'),
        ),
      );
    }
  }

  Future<void> _changeSystemMode(bool emergency) async {
    final currentMode = summary?['system_mode']?.toString() ?? 'normal';

    if (emergency) {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Attivare la modalità emergenza?'),
          content: const Text(
            'L’accesso Internet verrà consentito a tutti i dispositivi '
            'con IPv4. I blocchi attuali verranno salvati per il ripristino.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(context).pop(false),
              child: const Text('ANNULLA'),
            ),
            FilledButton(
              onPressed: () => Navigator.of(context).pop(true),
              child: const Text('ATTIVA'),
            ),
          ],
        ),
      );

      if (confirmed != true) return;

      await _postSystemMode(
        '/api/v1/system-mode/emergency',
        const <String, dynamic>{},
      );
      return;
    }

    final choice = await showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Ripristinare la modalità normale?'),
        content: const Text(
          'Puoi ripristinare i blocchi precedenti oppure lasciare '
          'tutto l’accesso Internet consentito.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('ANNULLA'),
          ),
          TextButton(
            onPressed: () => Navigator.of(context).pop('open'),
            child: const Text('LASCIA TUTTO APERTO'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop('restore'),
            child: const Text('RIPRISTINA BLOCCHI'),
          ),
        ],
      ),
    );

    if (choice == null) return;

    await _postSystemMode(
      '/api/v1/system-mode/normal',
      <String, dynamic>{
        'restore_previous': choice == 'restore',
      },
    );
  }

  Future<void> _postSystemMode(
    String path,
    Map<String, dynamic> body,
  ) async {
    try {
      final response = await http.post(
        Uri.parse('$apiUrl$path'),
        headers: <String, String>{
          ..._headers,
          'Content-Type': 'application/json',
        },
        body: jsonEncode(body),
      ).timeout(const Duration(seconds: 90));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Modalità sistema aggiornata.')),
      );
      await _refreshData();
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Operazione non riuscita: $error')),
      );
    }
  }

  Future<void> _openExternalUrl(String? value) async {
    if (value == null || value.isEmpty) return;

    final uri = Uri.tryParse(value);
    if (uri == null) return;

    final opened = await launchUrl(
      uri,
      mode: LaunchMode.externalApplication,
    );

    if (!opened && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Impossibile aprire il collegamento.')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final body = _buildBody();
    final emergencyMode =
        summary?['system_mode']?.toString() == 'emergency';
    final nightMode = quietModeEnabled && !emergencyMode;
    final attentionLevel = _attentionLevelFromSummary(eventAttentionSummary);

    // Un'unica sorgente visiva governa l'intera app e tutte le route.
    // La UI non decide mai se esiste un allarme: riceve lo stato già
    // determinato dall'Event Monitor/API e lo traduce soltanto in tema.
    final visualMode = emergencyMode
        ? _SentinelVisualMode.emergency
        : attentionLevel == 'critical'
            ? _SentinelVisualMode.critical
            : attentionLevel == 'warning'
                ? _SentinelVisualMode.warning
                : nightMode
                    ? _SentinelVisualMode.night
                    : _SentinelVisualMode.normal;
    final palette = _sentinelPalette(visualMode);
    final activeAccent = palette.accent;
    final activeAccentSoft = palette.accentSoft;
    final pageBackground = palette.background;
    final navigationBorder = activeAccent.withValues(alpha: 0.18);
    final activeTheme = _sentinelThemeData(visualMode);

    // Propaga il tema anche alle pagine aperte sopra la Home tramite Navigator.
    // Il controllo è centralizzato qui: le nuove schermate che usano Theme.of
    // ereditano automaticamente Normal/Night/Warning/Critical/Emergency.
    if (_sentinelVisualMode.value != visualMode) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_sentinelVisualMode.value != visualMode) {
          _sentinelVisualMode.value = visualMode;
        }
      });
    }

    return PopScope<void>(
      canPop: false,
      onPopInvokedWithResult: (didPop, result) {
        if (didPop) return;

        if (currentIndex != 0) {
          setState(() {
            currentIndex = 0;
            pendingDeviceFilter = _DeviceFilter.all;
          });
          return;
        }

        unawaited(_handleExplicitAppExit());
      },
      child: Theme(
        data: activeTheme,
        child: Scaffold(
        extendBody: false,
        appBar: AppBar(
          centerTitle: false,
          toolbarHeight: 106,
          titleSpacing: 0,
          title: SizedBox(
            width: double.infinity,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 16),
                  child: SizedBox(
                    width: double.infinity,
                    child: Text(
                      'Network Sentinel',
                      textAlign: TextAlign.center,
                      maxLines: 1,
                      overflow: TextOverflow.visible,
                      style: TextStyle(
                        fontWeight: FontWeight.w700,
                        letterSpacing: 0.2,
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 4),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 10),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                    children: [
                      IconButton(
                        tooltip: quietModeEnabled
                            ? 'Disattiva modalità notturna'
                            : 'Attiva modalità notturna',
                        onPressed: apiKey.isEmpty || quietModeUpdating
                            ? null
                            : () => _setQuietMode(!quietModeEnabled),
                        icon: quietModeUpdating
                            ? const SizedBox(
                                width: 20,
                                height: 20,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : Icon(
                                quietModeEnabled
                                    ? Icons.nightlight_round
                                    : Icons.nightlight_outlined,
                                color: quietModeEnabled
                                    ? activeAccentSoft
                                    : Colors.white70,
                              ),
                      ),
                      IconButton(
                        tooltip: emergencyMode
                            ? 'Ripristina modalità normale'
                            : 'Attiva modalità emergenza',
                        onPressed: apiKey.isEmpty
                            ? null
                            : () => _changeSystemMode(!emergencyMode),
                        icon: Icon(
                          emergencyMode
                              ? Icons.emergency
                              : Icons.emergency_outlined,
                          color: emergencyMode
                              ? activeAccentSoft
                              : Colors.white70,
                        ),
                      ),
                      IconButton(
                        tooltip: _wireGuardState == 'up'
                            ? 'WireGuard collegato'
                            : _wireGuardState == 'down'
                                ? 'WireGuard disconnesso'
                                : 'Stato WireGuard non verificabile',
                        onPressed: _wireGuardStateLoading
                            ? null
                            : _openWireGuardPage,
                        icon: _wireGuardStateLoading
                            ? const SizedBox(
                                width: 20,
                                height: 20,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              )
                            : Icon(
                                _wireGuardState == 'up'
                                    ? Icons.vpn_lock
                                    : _wireGuardState == 'down'
                                        ? Icons.vpn_lock_outlined
                                        : Icons.help_outline,
                                color: _wireGuardState == 'up'
                                    ? activeAccentSoft
                                    : _wireGuardState == 'down'
                                        ? Colors.white54
                                        : kNsWarningAccent,
                              ),
                      ),
                      IconButton(
                        tooltip: 'Aggiorna',
                        onPressed: loading ? null : _refreshData,
                        icon: const Icon(
                          Icons.refresh,
                          color: Colors.white70,
                        ),
                      ),
                      IconButton(
                        tooltip: 'Impostazioni',
                        onPressed: _openSettings,
                        icon: const Icon(
                          Icons.settings,
                          color: Colors.white70,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
        body: ColoredBox(color: pageBackground, child: body),
        bottomNavigationBar: Container(
          decoration: BoxDecoration(
            color: pageBackground.withValues(alpha: 0.97),
            border: Border(top: BorderSide(color: navigationBorder)),
          ),
          child: NavigationBar(
            height: 64,
            labelBehavior:
                NavigationDestinationLabelBehavior.alwaysShow,
            backgroundColor: Colors.transparent,
            indicatorColor: Colors.transparent,
            selectedIndex: currentIndex,
            onDestinationSelected: (index) {
              setState(() {
                currentIndex = index;
              });
            },
            destinations: [
              const NavigationDestination(
                icon: Icon(Icons.dashboard_outlined),
                selectedIcon: Icon(Icons.dashboard),
                label: 'Panoramica',
              ),
              const NavigationDestination(
                icon: Icon(Icons.devices_other_outlined),
                selectedIcon: Icon(Icons.devices_other),
                label: 'Dispositivi',
              ),
              const NavigationDestination(
                icon: Icon(Icons.memory_outlined),
                selectedIcon: Icon(Icons.memory),
                label: 'NAS',
              ),
              const NavigationDestination(
                icon: Icon(Icons.lan_outlined),
                selectedIcon: Icon(Icons.lan),
                label: 'Rete',
              ),
              const NavigationDestination(
                icon: Icon(Icons.security_outlined),
                selectedIcon: Icon(Icons.security),
                label: 'Sicurezza',
              ),
              NavigationDestination(
                icon: _EventNavIcon(
                  icon: Icons.receipt_long_outlined,
                  count: unreadEventCount,
                ),
                selectedIcon: _EventNavIcon(
                  icon: Icons.receipt_long,
                  count: unreadEventCount,
                ),
                label: 'Eventi',
              ),
            ],
          ),
        ),
      ),
      ),
    );
  }

  Widget _buildBody() {
    if (apiKey.isEmpty) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [_buildConfigurationRequired()],
      );
    }

    if (loading) {
      return const Center(child: CircularProgressIndicator());
    }

    if (errorMessage != null) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [_buildErrorCard()],
      );
    }

    return RefreshIndicator(
      onRefresh: _refreshData,
      child: switch (currentIndex) {
        0 => _OverviewPage(
            summary: summary,
            network: overviewNetwork,
            devices: devices,
            lastUpdated: lastUpdated,
            onOpenDevices: (filter) {
              setState(() {
                pendingDeviceFilter = filter;
                currentIndex = 1;
              });
            },
            onChangeSystemMode: _changeSystemMode,
            quietModeEnabled: quietModeEnabled,
            quietModeUpdating: quietModeUpdating,
            onQuietModeChanged: _setQuietMode,
            selectedMascotId: selectedMascotId,
            attentionSummary: eventAttentionSummary,
            systemStatus: systemStatus,
            refreshWarning: refreshWarning,
            onOpenSection: (index) {
              setState(() => currentIndex = index);
            },
            onOpenServices: () async {
              await Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => _GeneralServicesPage(
                    apiUrl: apiUrl,
                    apiKey: apiKey,
                  ),
                ),
              );
            },
            onOpenEssential: (key) {
              Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => _EssentialDiagnosticPage(
                    apiUrl: apiUrl,
                    apiKey: apiKey,
                    sectionKey: key,
                  ),
                ),
              );
            },
          ),
        1 => _DevicesPage(
            devices: devices,
            initialFilter: pendingDeviceFilter,
          ),
        2 => _MonitoringPage(
            links: summary?['links'] as Map<String, dynamic>?,
            devices: devices,
            onOpenExternalUrl: _openExternalUrl,
            apiUrl: apiUrl,
            apiKey: apiKey,
          ),
        3 => _NetworkMonitoringPage(
            apiUrl: apiUrl,
            apiKey: apiKey,
          ),
        4 => _SecurityTrafficPage(
            apiUrl: apiUrl,
            apiKey: apiKey,
          ),
        _ => _EventsReportsPage(
            apiUrl: apiUrl,
            apiKey: apiKey,
            onUnreadChanged: (count) {
              if (!mounted || unreadEventCount == count) return;
              setState(() => unreadEventCount = count);
            },
            onAttentionSummaryChanged: (value) {
              if (!mounted) return;
              setState(() => eventAttentionSummary = value);
            },
          ),
      },
    );
  }

  Widget _buildConfigurationRequired() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          children: [
            const Icon(Icons.settings_ethernet, size: 56),
            const SizedBox(height: 16),
            Text(
              'Configurazione necessaria',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 8),
            const Text(
              'Inserisci l’indirizzo di sentinel-api e la chiave API.',
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _openSettings,
              child: const Text('CONFIGURA'),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildErrorCard() {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          children: [
            const Icon(Icons.error_outline, size: 52),
            const SizedBox(height: 12),
            Text(
              'Connessione non riuscita',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 8),
            Text(
              errorMessage ?? 'Errore sconosciuto',
              textAlign: TextAlign.center,
            ),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _refreshData,
              child: const Text('RIPROVA'),
            ),
          ],
        ),
      ),
    );
  }
}

class _OverviewPage extends StatelessWidget {
  const _OverviewPage({
    required this.summary,
    required this.network,
    required this.devices,
    required this.lastUpdated,
    required this.onOpenDevices,
    required this.onChangeSystemMode,
    required this.quietModeEnabled,
    required this.quietModeUpdating,
    required this.onQuietModeChanged,
    required this.selectedMascotId,
    required this.attentionSummary,
    required this.systemStatus,
    required this.refreshWarning,
    required this.onOpenSection,
    required this.onOpenServices,
    required this.onOpenEssential,
  });

  final Map<String, dynamic>? summary;
  final Map<String, dynamic> network;
  final List<dynamic> devices;
  final DateTime? lastUpdated;
  final void Function(_DeviceFilter filter) onOpenDevices;
  final Future<void> Function(bool emergency) onChangeSystemMode;
  final bool quietModeEnabled;
  final bool quietModeUpdating;
  final Future<void> Function(bool enabled) onQuietModeChanged;
  final String selectedMascotId;
  final Map<String, dynamic> attentionSummary;
  final Map<String, dynamic> systemStatus;
  final String? refreshWarning;
  final void Function(int index) onOpenSection;
  final Future<void> Function() onOpenServices;
  final void Function(String key) onOpenEssential;

  List<Map<String, dynamic>> get sortedDevices {
    final items = devices.cast<Map<String, dynamic>>().toList();

    items.sort((a, b) {
      final aOnline = a['online'] == true;
      final bOnline = b['online'] == true;

      if (aOnline != bOnline) {
        return aOnline ? -1 : 1;
      }

      final aName = (a['name'] ?? '').toString().toLowerCase();
      final bName = (b['name'] ?? '').toString().toLowerCase();
      return aName.compareTo(bName);
    });

    return items;
  }

  String get formattedUpdate {
    final value = lastUpdated;
    if (value == null) return 'Aggiornamento non disponibile';

    final hour = value.hour.toString().padLeft(2, '0');
    final minute = value.minute.toString().padLeft(2, '0');
    final second = value.second.toString().padLeft(2, '0');
    return 'Aggiornato alle $hour:$minute:$second';
  }

  String _compactUptime(dynamic value) {
    final seconds = value is num ? value.toInt() : 0;
    if (seconds <= 0) return '-';
    final days = seconds ~/ 86400;
    final hours = (seconds % 86400) ~/ 3600;
    final minutes = (seconds % 3600) ~/ 60;
    if (days > 0) return '${days}g ${hours}h';
    if (hours > 0) return '${hours}h ${minutes}m';
    return '${minutes}m';
  }

  @override
  Widget build(BuildContext context) {
    final mode = summary?['system_mode']?.toString() ?? 'unknown';
    final normal = mode == 'normal';
    final mascot = _mascotProfileById(selectedMascotId);
    final attentionLevel = _attentionLevelFromSummary(attentionSummary);
    final attentionActive = normal && attentionLevel != 'none';
    final offlineCount = (summary?['devices_offline'] as num?)?.toInt() ?? 0;
    final unknownCount = (summary?['devices_unknown'] as num?)?.toInt() ?? 0;
    final unreadAttentionCount =
        (attentionSummary['total'] as num?)?.toInt() ?? 0;
    final activeCriticalRaw = attentionSummary['active_critical'];
    Map<String, dynamic>? primaryActiveCritical;
    final explicitPrimaryCritical = attentionSummary['primary_active_critical'];
    if (explicitPrimaryCritical is Map) {
      primaryActiveCritical = Map<String, dynamic>.from(explicitPrimaryCritical);
    } else if (activeCriticalRaw is List && activeCriticalRaw.isNotEmpty) {
      final first = activeCriticalRaw.first;
      if (first is Map) {
        primaryActiveCritical = Map<String, dynamic>.from(first);
      }
    }
    final hasActiveCritical =
        attentionSummary['has_active_critical'] == true ||
            primaryActiveCritical != null;
    final activeWarningRaw = attentionSummary['active_warning'];
    Map<String, dynamic>? primaryActiveWarning;
    final explicitPrimaryWarning = attentionSummary['primary_active_warning'];
    if (explicitPrimaryWarning is Map) {
      primaryActiveWarning = Map<String, dynamic>.from(explicitPrimaryWarning);
    } else if (activeWarningRaw is List && activeWarningRaw.isNotEmpty) {
      final first = activeWarningRaw.first;
      if (first is Map) {
        primaryActiveWarning = Map<String, dynamic>.from(first);
      }
    }
    final hasActiveWarning =
        attentionSummary['has_active_warning'] == true ||
            primaryActiveWarning != null;
    final primaryWarningUi = primaryActiveWarning?['ui'];
    final primaryWarningTitle = primaryWarningUi is Map &&
            primaryWarningUi['title']?.toString().trim().isNotEmpty == true
        ? primaryWarningUi['title'].toString().trim()
        : (primaryActiveWarning?['entity_name']?.toString().trim().isNotEmpty == true
            ? '${primaryActiveWarning!['entity_name']} richiede attenzione'
            : 'Attenzione richiesta');
    final primaryWarningMessage = primaryWarningUi is Map &&
            primaryWarningUi['message']?.toString().trim().isNotEmpty == true
        ? primaryWarningUi['message'].toString().trim()
        : 'La condizione resta segnalata fino al ripristino reale.';
    final primaryCriticalUi = primaryActiveCritical?['ui'];
    final primaryCriticalTitle = primaryCriticalUi is Map &&
            primaryCriticalUi['title']?.toString().trim().isNotEmpty == true
        ? primaryCriticalUi['title'].toString().trim()
        : (primaryActiveCritical?['entity_name']?.toString().trim().isNotEmpty == true
            ? '${primaryActiveCritical!['entity_name']} non disponibile'
            : 'Problema critico attivo');
    final primaryCriticalAcknowledged =
        primaryActiveCritical?['acknowledged'] == true;
    final primaryCriticalMessageBase = primaryCriticalUi is Map &&
            primaryCriticalUi['message']?.toString().trim().isNotEmpty == true
        ? primaryCriticalUi['message'].toString().trim()
        : 'Il controllo resta attivo fino al ripristino reale.';
    final primaryCriticalMessage = primaryCriticalAcknowledged
        ? 'Criticità riconosciuta. $primaryCriticalMessageBase'
        : primaryCriticalMessageBase;
    final headerAccent = !normal
        ? kNsEmergencyAccent
        : attentionActive
            ? _attentionAccent(attentionLevel)
            : quietModeEnabled
                ? kNsNightAccent
                : Theme.of(context).colorScheme.primary;
    final headerColors = !normal
        ? const [kNsEmergencyCard, kNsEmergencyCardAlt]
        : attentionLevel == 'critical'
            ? const [kNsCriticalCard, kNsCriticalCardAlt]
            : attentionLevel == 'warning'
                ? const [kNsWarningCard, kNsWarningCardAlt]
                : quietModeEnabled
                    ? const [kNsNightCard, kNsNightCardAlt]
                    : const [kNsCard, kNsCardAlt];
    final statusAsset = _mascotAssetForState(
      mascot,
      emergencyMode: !normal,
      quietModeEnabled: quietModeEnabled,
      attentionLevel: attentionLevel,
    );

    final items = <_SummaryItem>[
      _SummaryItem(
        label: 'Totali',
        value: summary?['devices_total']?.toString() ?? '-',
        icon: Icons.devices_other,
        filter: _DeviceFilter.all,
      ),
      _SummaryItem(
        label: 'Online',
        value: summary?['devices_online']?.toString() ?? '-',
        icon: Icons.wifi,
        filter: _DeviceFilter.online,
        note: offlineCount > 0 ? '$offlineCount offline' : 'Tutto regolare',
        accentColor: offlineCount > 0 ? kNsWarningAccent : null,
        alert: offlineCount > 0,
      ),
      _SummaryItem(
        label: 'Offline',
        value: offlineCount.toString(),
        icon: Icons.portable_wifi_off_outlined,
        filter: _DeviceFilter.offline,
        note: offlineCount > 0 ? 'Da controllare' : 'Nessuno',
        accentColor: offlineCount > 0 ? kNsWarningAccent : null,
        alert: offlineCount > 0,
      ),
      _SummaryItem(
        label: 'Sconosciuti',
        value: unknownCount.toString(),
        icon: Icons.help_outline,
        filter: _DeviceFilter.all,
        note: unknownCount > 0 ? 'Richiede verifica' : 'Nessuno',
        accentColor: unknownCount > 0 ? kNsWarningAccent : null,
        alert: unknownCount > 0,
      ),
    ];

    final quickDevices = sortedDevices.take(6).toList();

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        _SectionCard(
          padding: const EdgeInsets.all(18),
          colors: headerColors,
          borderColor: headerAccent.withValues(alpha: 0.30),
          glowColor: attentionActive ? headerAccent : null,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  SizedBox(
                    width: 104,
                    height: 96,
                    child: Image.asset(
                      statusAsset,
                      fit: BoxFit.contain,
                    ),
                  ),
                  const SizedBox(width: 16),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Stato del sistema',
                          style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          !normal
                              ? 'Accesso Internet consentito'
                              : hasActiveCritical
                                  ? primaryCriticalTitle
                                  : hasActiveWarning
                                      ? primaryWarningTitle
                                      : attentionLevel == 'warning'
                                          ? 'Attenzione richiesta'
                                          : quietModeEnabled
                                              ? 'Notifiche silenziate'
                                              : 'Tutto operativo',
                          style: Theme.of(context).textTheme.titleLarge?.copyWith(
                            color: headerAccent,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          !normal
                              ? 'Monitoraggio attivo.'
                              : hasActiveCritical
                                  ? primaryCriticalMessage
                                  : hasActiveWarning
                                      ? primaryWarningMessage
                                      : attentionLevel == 'warning' && unreadAttentionCount > 0
                                          ? unreadAttentionCount == 1
                                              ? '1 evento richiede attenzione.'
                                              : '$unreadAttentionCount eventi richiedono attenzione.'
                                          : quietModeEnabled
                                          ? 'Monitoraggio attivo.'
                                          : unreadAttentionCount > 0
                                              ? unreadAttentionCount == 1
                                                  ? '1 notifica da leggere.'
                                                  : '$unreadAttentionCount notifiche da leggere.'
                                              : 'Ultimo controllo completato.',
                          style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                            color: Colors.white.withValues(alpha: 0.88),
                          ),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          formattedUpdate,
                          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                            color: kNsTextSoft,
                          ),
                        ),
                        if (refreshWarning != null) ...[
                          const SizedBox(height: 6),
                          Text(
                            refreshWarning!,
                            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                              color: kNsWarningAccent,
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                ],
              ),

            ],
          ),
        ),
        if (quietModeEnabled || !normal) ...[
          const SizedBox(height: 10),
          _SectionCard(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
            highlight: true,
            child: Wrap(
              spacing: 16,
              runSpacing: 8,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                if (quietModeEnabled)
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(
                        Icons.nightlight_round,
                        size: 18,
                        color: kNsNightAccentSoft,
                      ),
                      const SizedBox(width: 7),
                      Text(
                        'Modalità notturna attiva',
                        style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                          color: kNsNightAccentSoft,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                if (!normal)
                  Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(
                        Icons.emergency,
                        size: 18,
                        color: kNsEmergencyAccent,
                      ),
                      const SizedBox(width: 7),
                      Text(
                        'Modalità emergenza attiva',
                        style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                          color: kNsEmergencyAccent,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
              ],
            ),
          ),
        ],
        const SizedBox(height: 14),
        LayoutBuilder(
          builder: (context, constraints) {
            final width = constraints.maxWidth;
            final crossAxisCount = width >= 700 ? 4 : 2;
            final aspectRatio = width >= 700 ? 1.45 : 1.15;

            return GridView.count(
              crossAxisCount: crossAxisCount,
              crossAxisSpacing: 12,
              mainAxisSpacing: 12,
              childAspectRatio: aspectRatio,
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              children: items
                  .map(
                    (item) => _SummaryCard(
                      item: item,
                      onTap: () => onOpenDevices(item.filter),
                    ),
                  )
                  .toList(),
            );
          },
        ),
        const SizedBox(height: 18),
        Text(
          'Servizi essenziali',
          style: Theme.of(context).textTheme.titleLarge,
        ),
        const SizedBox(height: 10),
        LayoutBuilder(
          builder: (context, constraints) {
            final width = constraints.maxWidth;
            final crossAxisCount = width >= 700 ? 4 : 2;
            final aspectRatio = width >= 700 ? 1.45 : 1.18;
            final entries = <({String key, IconData icon, VoidCallback onTap})>[
              (key: 'internet', icon: Icons.public, onTap: () => onOpenEssential('internet')),
              (key: 'dns', icon: Icons.dns_outlined, onTap: () => onOpenEssential('dns')),
              (key: 'monitoring', icon: Icons.monitor_heart_outlined, onTap: () => onOpenEssential('monitoring')),
              (key: 'services', icon: Icons.hub_outlined, onTap: () => onOpenEssential('services')),
            ];
            return GridView.count(
              crossAxisCount: crossAxisCount,
              crossAxisSpacing: 12,
              mainAxisSpacing: 12,
              childAspectRatio: aspectRatio,
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              children: entries.map((entry) {
                final raw = systemStatus[entry.key];
                final item = raw is Map<String, dynamic>
                    ? raw
                    : raw is Map
                        ? Map<String, dynamic>.from(raw)
                        : <String, dynamic>{};
                return _EssentialServiceCard(
                  title: item['title']?.toString() ?? _essentialTitle(entry.key),
                  state: item['state']?.toString() ?? 'unknown',
                  statusLabel: item['label']?.toString() ?? 'Non verificabile',
                  summary: item['summary']?.toString() ?? 'Stato non disponibile',
                  icon: entry.icon,
                  onTap: entry.onTap,
                );
              }).toList(),
            );
          },
        ),
        const SizedBox(height: 22),
        Row(
          children: [
            Expanded(
              child: Text(
                'Stato rapido',
                style: Theme.of(context).textTheme.titleLarge,
              ),
            ),
            TextButton(
              onPressed: () => onOpenDevices(_DeviceFilter.all),
              child: const Text('VEDI TUTTI'),
            ),
          ],
        ),
        const SizedBox(height: 10),
        if (quickDevices.isEmpty)
          const _SectionCard(
            child: ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.devices_other_outlined),
              title: Text('Nessun dispositivo disponibile'),
              subtitle: Text('Aggiorna i dati o verifica la connessione API.'),
            ),
          )
        else
          ...quickDevices.map(
            (device) => Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: _DeviceCompactCard(device: device),
            ),
          ),
      ],
    );
  }
 }

String _essentialTitle(String key) {
  return switch (key) {
    'internet' => 'Internet',
    'dns' => 'DNS',
    'monitoring' => 'Monitoraggio',
    'services' => 'Servizi',
    _ => key,
  };
}

class _EssentialServiceCard extends StatelessWidget {
  const _EssentialServiceCard({
    required this.title,
    required this.state,
    required this.statusLabel,
    required this.summary,
    required this.icon,
    required this.onTap,
  });

  final String title;
  final String state;
  final String statusLabel;
  final String summary;
  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final accent = _sentinelStateAccent(context, state);
    final hasLocalAttention = state == 'warning' || state == 'critical';
    final radius = BorderRadius.circular(16);

    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: radius,
        boxShadow: hasLocalAttention
            ? [
                BoxShadow(
                  color: accent.withValues(alpha: 0.24),
                  blurRadius: 18,
                  spreadRadius: 1.5,
                ),
              ]
            : const [],
      ),
      child: Card(
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: radius,
          side: BorderSide(
            color: accent.withValues(alpha: hasLocalAttention ? 0.72 : 0.30),
            width: hasLocalAttention ? 1.4 : 1.0,
          ),
        ),
        child: InkWell(
          borderRadius: radius,
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(icon, color: accent),
                    const Spacer(),
                    Text(
                      statusLabel,
                      style: TextStyle(
                        color: accent,
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Text(
                  title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                ),
                const SizedBox(height: 4),
                Expanded(
                  child: Text(
                    summary,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: Theme.of(context)
                              .colorScheme
                              .onSurfaceVariant,
                        ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _EssentialDiagnosticPage extends StatefulWidget {
  const _EssentialDiagnosticPage({
    required this.apiUrl,
    required this.apiKey,
    required this.sectionKey,
  });

  final String apiUrl;
  final String apiKey;
  final String sectionKey;

  @override
  State<_EssentialDiagnosticPage> createState() =>
      _EssentialDiagnosticPageState();
}

class _EssentialDiagnosticPageState extends State<_EssentialDiagnosticPage> {
  Map<String, dynamic> group = <String, dynamic>{};
  String? updatedAt;
  String? error;
  bool loading = true;

  Map<String, String> get _headers => <String, String>{
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final response = await http
          .get(
            Uri.parse('${widget.apiUrl}/api/v1/system-status'),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}');
      }
      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      final raw = decoded[widget.sectionKey];
      if (raw is! Map) {
        throw Exception('Sezione non disponibile');
      }
      if (!mounted) return;
      setState(() {
        group = Map<String, dynamic>.from(raw);
        updatedAt = decoded['updated_at']?.toString();
        loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        error = 'Dati diagnostici non disponibili: $e';
        loading = false;
      });
    }
  }

  IconData _sectionIcon() {
    return switch (widget.sectionKey) {
      'internet' => Icons.public,
      'dns' => Icons.dns_outlined,
      'monitoring' => Icons.monitor_heart_outlined,
      'services' => Icons.hub_outlined,
      _ => Icons.analytics_outlined,
    };
  }

  String _sourceText() {
    return switch (widget.sectionKey) {
      'internet' => 'Stato aggregato da Internet e DSL già controllati da Network Sentinel.',
      'dns' => 'Stato aggregato dai controlli DNS applicativi attivi in Uptime Kuma.',
      'monitoring' => 'Stato interno dei componenti che compongono il motore Sentinel. La perdita completa dell’host richiede una verifica esterna.',
      'services' => 'Stato dei controlli applicativi HTTP, HTTPS, TCP e RTSP gestiti tramite Kuma.',
      _ => 'Stato aggregato dalle sorgenti già presenti in Network Sentinel.',
    };
  }

  String _reasonLabel(dynamic raw) {
    final reason = raw?.toString().trim() ?? '';
    if (reason.isEmpty || reason == 'null') return '';
    return switch (reason) {
      'missing_status' => 'Stato non disponibile',
      'monitoring_status_not_fresh' => 'Aggiornamento del monitoraggio non recente',
      _ => reason,
    };
  }

  String _formattedTimestamp() {
    final raw = updatedAt;
    if (raw == null || raw.isEmpty) return 'Aggiornamento non disponibile';
    try {
      final value = DateTime.parse(raw).toLocal();
      final dd = value.day.toString().padLeft(2, '0');
      final mm = value.month.toString().padLeft(2, '0');
      final hh = value.hour.toString().padLeft(2, '0');
      final min = value.minute.toString().padLeft(2, '0');
      final sec = value.second.toString().padLeft(2, '0');
      return 'Aggiornato $dd/$mm alle $hh:$min:$sec';
    } catch (_) {
      return 'Aggiornato: $raw';
    }
  }

  List<Map<String, dynamic>> _components() {
    final raw = group['components'];
    if (raw is! List) return const [];
    return raw
        .whereType<Map>()
        .map((item) => Map<String, dynamic>.from(item))
        .toList();
  }

  @override
  Widget build(BuildContext context) {
    final title = group['title']?.toString() ?? _essentialTitle(widget.sectionKey);
    final state = group['state']?.toString() ?? 'unknown';
    final label = group['label']?.toString() ?? 'Non verificabile';
    final summary = group['summary']?.toString() ?? 'Stato non disponibile';
    final accent = _sentinelStateAccent(context, state);
    final components = _components();
    final countsRaw = group['counts'];
    final counts = countsRaw is Map
        ? Map<String, dynamic>.from(countsRaw)
        : <String, dynamic>{};

    return Scaffold(
      appBar: AppBar(
        title: Text(title),
        actions: [
          IconButton(
            tooltip: 'Aggiorna',
            onPressed: loading ? null : _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : error != null
              ? ListView(
                  padding: const EdgeInsets.all(16),
                  children: [
                    _SectionCard(
                      child: Column(
                        children: [
                          const Icon(Icons.error_outline, size: 46),
                          const SizedBox(height: 12),
                          Text(error!, textAlign: TextAlign.center),
                          const SizedBox(height: 14),
                          FilledButton.icon(
                            onPressed: _load,
                            icon: const Icon(Icons.refresh),
                            label: const Text('RIPROVA'),
                          ),
                        ],
                      ),
                    ),
                  ],
                )
              : RefreshIndicator(
                  onRefresh: _load,
                  child: ListView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(16, 12, 16, 28),
                    children: [
                      _SectionCard(
                        borderColor: accent.withValues(alpha: 0.35),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Container(
                                  width: 52,
                                  height: 52,
                                  decoration: BoxDecoration(
                                    color: accent.withValues(alpha: 0.12),
                                    borderRadius: BorderRadius.circular(16),
                                  ),
                                  child: Icon(_sectionIcon(), color: accent, size: 30),
                                ),
                                const SizedBox(width: 14),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(
                                        label,
                                        style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                                              color: accent,
                                              fontWeight: FontWeight.w700,
                                            ),
                                      ),
                                      const SizedBox(height: 4),
                                      Text(summary),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 14),
                            Text(
                              _formattedTimestamp(),
                              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                                    color: kNsTextSoft,
                                  ),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 16),
                      Text('Diagnostica', style: Theme.of(context).textTheme.titleLarge),
                      const SizedBox(height: 10),
                      if (components.isEmpty)
                        const _SectionCard(
                          child: ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: Icon(Icons.help_outline),
                            title: Text('Nessun controllo disponibile'),
                            subtitle: Text('Lo stato non può essere determinato da questa sorgente.'),
                          ),
                        )
                      else
                        ...components.map((item) {
                          final componentState = item['state']?.toString() ?? 'unknown';
                          final componentAccent = componentState == 'down'
                              ? accent
                              : _sentinelStateAccent(context, componentState);
                          final reason = _reasonLabel(item['reason']);
                          final componentLabel = switch (componentState) {
                            'up' => 'Operativo',
                            'down' => 'Non disponibile',
                            _ => 'Non verificabile',
                          };
                          return Padding(
                            padding: const EdgeInsets.only(bottom: 10),
                            child: _SectionCard(
                              padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                              borderColor: componentAccent.withValues(alpha: 0.20),
                              child: ListTile(
                                contentPadding: EdgeInsets.zero,
                                leading: Icon(
                                  componentState == 'up'
                                      ? Icons.check_circle_outline
                                      : componentState == 'down'
                                          ? Icons.error_outline
                                          : Icons.help_outline,
                                  color: componentAccent,
                                ),
                                title: Text(item['name']?.toString() ?? item['key']?.toString() ?? 'Componente'),
                                subtitle: reason.isEmpty ? null : Text(reason),
                                trailing: Text(
                                  componentLabel,
                                  textAlign: TextAlign.end,
                                  style: TextStyle(
                                    color: componentAccent,
                                    fontWeight: FontWeight.w700,
                                    fontSize: 12,
                                  ),
                                ),
                              ),
                            ),
                          );
                        }),
                      const SizedBox(height: 8),
                      _SectionCard(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Riepilogo controlli', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                            const SizedBox(height: 12),
                            Row(
                              children: [
                                Expanded(child: _DiagnosticCount(label: 'Operativi', value: counts['up'], accent: Theme.of(context).colorScheme.primary)),
                                const SizedBox(width: 8),
                                Expanded(child: _DiagnosticCount(label: 'Problemi', value: counts['down'], accent: kNsWarningAccent)),
                                const SizedBox(width: 8),
                                Expanded(child: _DiagnosticCount(label: 'N/D', value: counts['unknown'], accent: Colors.white54)),
                              ],
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 12),
                      _SectionCard(
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Icon(Icons.info_outline, color: kNsTextSoft),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Text(
                                _sourceText(),
                                style: Theme.of(context).textTheme.bodyMedium?.copyWith(color: kNsTextSoft),
                              ),
                            ),
                          ],
                        ),
                      ),
                      if (widget.sectionKey == 'services') ...[
                        const SizedBox(height: 14),
                        FilledButton.icon(
                          onPressed: () {
                            Navigator.of(context).push(
                              MaterialPageRoute<void>(
                                builder: (_) => _GeneralServicesPage(
                                  apiUrl: widget.apiUrl,
                                  apiKey: widget.apiKey,
                                ),
                              ),
                            );
                          },
                          icon: const Icon(Icons.tune),
                          label: const Text('APRI CONTROLLI SERVIZIO'),
                        ),
                      ],
                    ],
                  ),
                ),
    );
  }
}

class _DiagnosticCount extends StatelessWidget {
  const _DiagnosticCount({
    required this.label,
    required this.value,
    required this.accent,
  });

  final String label;
  final dynamic value;
  final Color accent;

  @override
  Widget build(BuildContext context) {
    final count = value is num ? value.toInt().toString() : '-';
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 10),
      decoration: BoxDecoration(
        color: accent.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: accent.withValues(alpha: 0.18)),
      ),
      child: Column(
        children: [
          Text(
            count,
            style: Theme.of(context).textTheme.titleLarge?.copyWith(
                  color: accent,
                  fontWeight: FontWeight.w700,
                ),
          ),
          const SizedBox(height: 2),
          Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: Theme.of(context).textTheme.bodySmall?.copyWith(color: kNsTextSoft),
          ),
        ],
      ),
    );
  }
}

enum _DeviceFilter { all, pending, registered, ignored, online, offline }

class _DevicesPage extends StatefulWidget {
  const _DevicesPage({
    required this.devices,
    required this.initialFilter,
  });

  final List<dynamic> devices;
  final _DeviceFilter initialFilter;

  @override
  State<_DevicesPage> createState() => _DevicesPageState();
}

class _DevicesPageState extends State<_DevicesPage> {
  final TextEditingController searchController = TextEditingController();
  late _DeviceFilter filter;
  String categoryFilter = 'all';

  @override
  void initState() {
    super.initState();
    filter = widget.initialFilter;
  }

  @override
  void didUpdateWidget(covariant _DevicesPage oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.initialFilter != widget.initialFilter) {
      filter = widget.initialFilter;
    }
  }

  @override
  void dispose() {
    searchController.dispose();
    super.dispose();
  }

  List<Map<String, dynamic>> get filteredDevices {
    final query = searchController.text.trim().toLowerCase();

    return widget.devices
        .cast<Map<String, dynamic>>()
        .where((device) {
          if (device['is_sentinel_host'] == true ||
              device['system_role']?.toString() == 'sentinel_host') {
            return false;
          }
          final online = device['online'] == true;
          final discoveryStatus = device['discovery_status']?.toString() ??
              (device['registered'] == true ? 'registered' : 'pending');

          final matchesFilter = switch (filter) {
            _DeviceFilter.all => true,
            _DeviceFilter.pending => discoveryStatus == 'pending',
            _DeviceFilter.registered => discoveryStatus == 'registered',
            _DeviceFilter.ignored => discoveryStatus == 'ignored',
            _DeviceFilter.online => online,
            _DeviceFilter.offline => !online,
          };

          if (!matchesFilter) return false;

          final category = device['category']?.toString() ?? 'other';
          if (categoryFilter != 'all' && category != categoryFilter) {
            return false;
          }

          if (query.isEmpty) return true;

          final searchable = [
            device['name'],
            device['hostname'],
            device['ip'],
            device['mac'],
            _friendlyInterface(device['interface']?.toString()),
            _deviceCategoryLabel(category),
          ].whereType<Object>().join(' ').toLowerCase();

          return searchable.contains(query);
        })
        .toList()
      ..sort((a, b) {
        final aOnline = a['online'] == true;
        final bOnline = b['online'] == true;
        if (aOnline != bOnline) return aOnline ? -1 : 1;
        final aName = (a['name'] ?? '').toString().toLowerCase();
        final bName = (b['name'] ?? '').toString().toLowerCase();
        return aName.compareTo(bName);
      });
  }

  @override
  Widget build(BuildContext context) {
    final visibleDevices = filteredDevices;

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        TextField(
          controller: searchController,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            hintText: 'Cerca nome, IP o MAC',
            prefixIcon: const Icon(Icons.search),
            suffixIcon: searchController.text.isEmpty
                ? null
                : IconButton(
                    tooltip: 'Cancella ricerca',
                    onPressed: () {
                      searchController.clear();
                      setState(() {});
                    },
                    icon: const Icon(Icons.close),
                  ),
            border: const OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: 12),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              ChoiceChip(
                label: const Text('Tutti'),
                selected: filter == _DeviceFilter.all,
                onSelected: (_) {
                  setState(() {
                    filter = _DeviceFilter.all;
                  });
                },
              ),
              const SizedBox(width: 8),
              ChoiceChip(
                label: const Text('Da registrare'),
                selected: filter == _DeviceFilter.pending,
                onSelected: (_) {
                  setState(() {
                    filter = _DeviceFilter.pending;
                  });
                },
              ),
              const SizedBox(width: 8),
              ChoiceChip(
                label: const Text('Registrati'),
                selected: filter == _DeviceFilter.registered,
                onSelected: (_) {
                  setState(() {
                    filter = _DeviceFilter.registered;
                  });
                },
              ),
              const SizedBox(width: 8),
              ChoiceChip(
                label: const Text('Ignorati'),
                selected: filter == _DeviceFilter.ignored,
                onSelected: (_) {
                  setState(() {
                    filter = _DeviceFilter.ignored;
                  });
                },
              ),
              const SizedBox(width: 8),
              ChoiceChip(
                label: const Text('Online'),
                selected: filter == _DeviceFilter.online,
                onSelected: (_) {
                  setState(() {
                    filter = _DeviceFilter.online;
                  });
                },
              ),
              const SizedBox(width: 8),
              ChoiceChip(
                label: const Text('Offline'),
                selected: filter == _DeviceFilter.offline,
                onSelected: (_) {
                  setState(() {
                    filter = _DeviceFilter.offline;
                  });
                },
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        DropdownButtonFormField<String>(
          initialValue: categoryFilter,
          isExpanded: true,
          decoration: const InputDecoration(
            labelText: 'Categoria',
            prefixIcon: Icon(Icons.category_outlined),
            border: OutlineInputBorder(),
          ),
          items: const [
            DropdownMenuItem(value: 'all', child: Text('Tutte le categorie')),
            DropdownMenuItem(value: 'camera', child: Text('Telecamere')),
            DropdownMenuItem(value: 'network', child: Text('Rete')),
            DropdownMenuItem(value: 'server', child: Text('Server / NAS')),
            DropdownMenuItem(value: 'computer', child: Text('Computer')),
            DropdownMenuItem(value: 'mobile', child: Text('Telefono / Tablet')),
            DropdownMenuItem(value: 'multimedia', child: Text('TV / Multimedia')),
            DropdownMenuItem(value: 'iot', child: Text('Domotica / IoT')),
            DropdownMenuItem(value: 'other', child: Text('Altro')),
          ],
          onChanged: (value) {
            if (value == null) return;
            setState(() => categoryFilter = value);
          },
        ),
        const SizedBox(height: 14),
        if (visibleDevices.isEmpty)
          const _SectionCard(
            child: ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.search_off),
              title: Text('Nessun dispositivo trovato'),
              subtitle: Text('Modifica la ricerca o il filtro selezionato.'),
            ),
          )
        else
          ...visibleDevices.map(
            (device) => Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: _DeviceCompactCard(device: device),
            ),
          ),
      ],
    );
  }
}


class _SecurityTrafficPage extends StatefulWidget {
  const _SecurityTrafficPage({
    required this.apiUrl,
    required this.apiKey,
  });

  final String apiUrl;
  final String apiKey;

  @override
  State<_SecurityTrafficPage> createState() => _SecurityTrafficPageState();
}

class _SecurityTrafficPageState extends State<_SecurityTrafficPage> {
  bool loading = true;
  String? errorMessage;
  Map<String, dynamic>? snapshot;

  Map<String, String> get headers => <String, String>{
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      loading = true;
      errorMessage = null;
    });
    try {
      final response = await http
          .get(
            Uri.parse('${widget.apiUrl}/api/v1/security/summary'),
            headers: headers,
          )
          .timeout(const Duration(seconds: 15));
      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }
      final data = jsonDecode(response.body);
      if (data is! Map<String, dynamic>) {
        throw Exception('Risposta Security Sensor non valida');
      }
      if (!mounted) return;
      setState(() {
        snapshot = data;
        loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        loading = false;
        errorMessage = error.toString();
      });
    }
  }

  String _bytes(dynamic value) {
    final n = value is num ? value.toDouble() : double.tryParse('$value') ?? 0;
    if (n >= 1024 * 1024 * 1024) return '${(n / (1024 * 1024 * 1024)).toStringAsFixed(2)} GB';
    if (n >= 1024 * 1024) return '${(n / (1024 * 1024)).toStringAsFixed(1)} MB';
    if (n >= 1024) return '${(n / 1024).toStringAsFixed(1)} KB';
    return '${n.toInt()} B';
  }

  Widget _metric(String label, String value, {IconData? icon}) {
    return SizedBox(
      width: 160,
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (icon != null) ...[
                Icon(icon, size: 20, color: kNsAccent),
                const SizedBox(height: 8),
              ],
              Text(label, style: const TextStyle(color: Colors.white70)),
              const SizedBox(height: 5),
              Text(
                value,
                style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w700),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (loading) return const Center(child: CircularProgressIndicator());
    if (errorMessage != null) {
      return ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(18),
              child: Column(
                children: [
                  const Icon(Icons.security_outlined, size: 44),
                  const SizedBox(height: 10),
                  const Text('Security Sensor non disponibile'),
                  const SizedBox(height: 8),
                  Text(errorMessage!, textAlign: TextAlign.center),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: _load,
                    icon: const Icon(Icons.refresh),
                    label: const Text('RIPROVA'),
                  ),
                ],
              ),
            ),
          ),
        ],
      );
    }

    final data = snapshot ?? <String, dynamic>{};
    final available = data['available'] == true;
    final summary = data['summary'] is Map<String, dynamic>
        ? data['summary'] as Map<String, dynamic>
        : <String, dynamic>{};
    final sensor = data['sensor'] is Map<String, dynamic>
        ? data['sensor'] as Map<String, dynamic>
        : <String, dynamic>{};
    final ti = data['threat_intelligence'] is Map<String, dynamic>
        ? data['threat_intelligence'] as Map<String, dynamic>
        : <String, dynamic>{};
    final urlhaus = ti['urlhaus'] is Map<String, dynamic>
        ? ti['urlhaus'] as Map<String, dynamic>
        : <String, dynamic>{};
    final devices = (data['devices'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .toList();
    final alerts = (data['recent_alerts'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .take(12)
        .toList();
    final iocs = (data['recent_threat_intel'] as List<dynamic>? ?? const [])
        .whereType<Map<String, dynamic>>()
        .take(10)
        .toList();

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 90),
        children: [
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Row(
                children: [
                  SizedBox(
                    width: 105,
                    height: 105,
                    child: Image.asset(
                      'assets/fraido/fry_sniffing.png',
                      fit: BoxFit.contain,
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Sicurezza rete',
                          style: TextStyle(fontSize: 22, fontWeight: FontWeight.w700),
                        ),
                        const SizedBox(height: 6),
                        Text(
                          available
                              ? 'Analisi passiva del traffico mirror attiva.'
                              : 'Telemetria del Security Sensor non ancora disponibile.',
                          style: const TextStyle(color: Colors.white70),
                        ),
                        const SizedBox(height: 8),
                        Text(
                          'Finestra: ${data['window_hours'] ?? '—'} h · Collector ${data['version'] ?? '—'}',
                          style: const TextStyle(fontSize: 12, color: Colors.white54),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              _metric('IDS utili', '${summary['alerts'] ?? 0}', icon: Icons.gpp_maybe_outlined),
              _metric('IOC URLhaus', '${summary['threat_intel_hits'] ?? 0}', icon: Icons.warning_amber_outlined),
              _metric('Dispositivi', '${summary['devices_observed'] ?? 0}', icon: Icons.devices_other_outlined),
              _metric('Destinazioni', '${summary['unique_destinations'] ?? 0}', icon: Icons.public),
              _metric('DNS', '${summary['dns_queries'] ?? 0}', icon: Icons.dns_outlined),
              _metric('TLS', '${summary['tls_sessions'] ?? 0}', icon: Icons.lock_outline),
              _metric('Upload', _bytes(summary['bytes_out']), icon: Icons.upload_outlined),
              _metric('Download', _bytes(summary['bytes_in']), icon: Icons.download_outlined),
            ],
          ),
          const SizedBox(height: 12),
          Card(
            child: ListTile(
              leading: Icon(
                urlhaus['available'] == true ? Icons.verified_user_outlined : Icons.cloud_off_outlined,
              ),
              title: const Text('Threat Intelligence · URLhaus'),
              subtitle: Text(
                urlhaus['available'] == true
                    ? '${urlhaus['domain_indicators'] ?? 0} domini IOC · ${urlhaus['ip_indicators'] ?? 0} IP IOC'
                    : 'Feed non disponibile; ET Open continua a funzionare.',
              ),
              trailing: Text('${summary['threat_intel_unique'] ?? 0} match'),
            ),
          ),
          Card(
            child: ListTile(
              leading: const Icon(Icons.sensors_outlined),
              title: const Text('Stato sensore'),
              subtitle: Text(
                'EVE ${sensor['eve_present'] == true ? 'attivo' : 'non disponibile'} · parser error ${sensor['parser_errors'] ?? 0}',
              ),
            ),
          ),
          const SizedBox(height: 12),
          const Text('Per dispositivo', style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700)),
          const SizedBox(height: 6),
          ...devices.take(12).map((d) => Card(
                child: ListTile(
                  leading: const Icon(Icons.devices_other),
                  title: Text('${d['name'] ?? d['ip'] ?? 'Dispositivo'}'),
                  subtitle: Text(
                    '${d['ip'] ?? '—'} · IDS ${d['alerts'] ?? 0} · IOC ${d['threat_intel_hits'] ?? 0} · Dest. ${d['unique_destinations'] ?? 0}',
                  ),
                  trailing: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Text('↑ ${_bytes(d['bytes_out'])}', style: const TextStyle(fontSize: 12)),
                      Text('↓ ${_bytes(d['bytes_in'])}', style: const TextStyle(fontSize: 12)),
                    ],
                  ),
                ),
              )),
          const SizedBox(height: 12),
          const Text('Segnali IDS recenti', style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700)),
          const SizedBox(height: 6),
          if (alerts.isEmpty)
            const Card(child: ListTile(title: Text('Nessun segnale IDS utile nella finestra osservata.')))
          else
            ...alerts.map((a) => Card(
                  child: ListTile(
                    leading: const Icon(Icons.shield_outlined),
                    title: Text('${a['signature'] ?? 'Alert Suricata'}'),
                    subtitle: Text(
                      '${a['device_name'] ?? a['device_ip'] ?? 'Dispositivo'} → ${a['remote_ip'] ?? '—'}\n${a['category'] ?? '—'}',
                    ),
                    isThreeLine: true,
                  ),
                )),
          const SizedBox(height: 12),
          const Text('IOC osservati', style: TextStyle(fontSize: 19, fontWeight: FontWeight.w700)),
          const SizedBox(height: 6),
          if (iocs.isEmpty)
            const Card(child: ListTile(title: Text('Nessun IOC URLhaus osservato.')))
          else
            ...iocs.map((h) => Card(
                  child: ListTile(
                    leading: const Icon(Icons.report_problem_outlined),
                    title: Text('${h['indicator'] ?? 'IOC'}'),
                    subtitle: Text(
                      '${h['device_name'] ?? h['device_ip'] ?? 'Dispositivo'} → ${h['remote_ip'] ?? '—'}',
                    ),
                  ),
                )),
        ],
      ),
    );
  }
}

class _MonitoringPage extends StatefulWidget {
  const _MonitoringPage({
    required this.links,
    required this.devices,
    required this.onOpenExternalUrl,
    required this.apiUrl,
    required this.apiKey,
  });

  final Map<String, dynamic>? links;
  final List<dynamic> devices;
  final Future<void> Function(String? value) onOpenExternalUrl;
  final String apiUrl;
  final String apiKey;

  @override
  State<_MonitoringPage> createState() => _MonitoringPageState();
}

class _MonitoringPageState extends State<_MonitoringPage> {
  bool loading = true;
  String? error;
  Map<String, dynamic> status = <String, dynamic>{};

  @override
  void initState() {
    super.initState();
    _loadStatus();
  }

  Map<String, String> get _headers => <String, String>{
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  Future<void> _loadStatus() async {
    if (!mounted) return;
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final response = await http
          .get(
            Uri.parse('${widget.apiUrl}/api/v1/sentinel-host-status'),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }
      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        status = decoded;
        loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        error = 'Stato Host Sentinel non disponibile: $e';
        loading = false;
      });
    }
  }

  Color _stateAccent(String state) => _sentinelStateAccent(context, state);

  String _stateLabel(String state) {
    return switch (state) {
      'up' => 'Operativo',
      'warning' => 'Attenzione',
      'critical' => 'Critico',
      'down' => 'Non operativo',
      _ => 'Non verificabile',
    };
  }

  String _reasonLabel(dynamic raw) {
    final reason = raw?.toString() ?? '';
    return switch (reason) {
      'dependency_influxdb_unavailable' => 'Dipende da InfluxDB, non disponibile',
      'metric_not_fresh_or_incomplete' => 'Metrica non recente o incompleta',
      'monitoring_status_not_fresh' => 'Event Monitor non aggiornato di recente',
      'not_verifiable' => 'Non verificabile',
      _ => reason,
    };
  }

  String _detailValue(Map<String, dynamic> component) {
    final detailsRaw = component['details'];
    if (detailsRaw is! Map) return '';
    final details = Map<String, dynamic>.from(detailsRaw);
    final value = details['value'];
    final unit = details['unit']?.toString() ?? '';
    final threshold = details['threshold'];
    if (value == null) return '';
    final base = '$value$unit';
    if (threshold == null) return base;
    return '$base · soglia $threshold$unit';
  }

  List<Map<String, dynamic>> _components(String key) {
    final rawGroup = status[key];
    if (rawGroup is! Map) return const [];
    final raw = rawGroup['components'];
    if (raw is! List) return const [];
    return raw.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList();
  }

  Widget _componentTile(Map<String, dynamic> item) {
    final state = item['state']?.toString() ?? 'unknown';
    final accent = _stateAccent(state);
    final detail = _detailValue(item);
    final reason = _reasonLabel(item['reason']);
    final subtitle = detail.isNotEmpty ? detail : reason;
    return ListTile(
      contentPadding: EdgeInsets.zero,
      leading: Icon(
        state == 'up'
            ? Icons.check_circle_outline
            : state == 'down'
                ? Icons.error_outline
                : Icons.help_outline,
        color: accent,
      ),
      title: Text(item['name']?.toString() ?? item['key']?.toString() ?? 'Componente'),
      subtitle: subtitle.isEmpty ? null : Text(subtitle),
      trailing: Text(
        _stateLabel(state),
        style: TextStyle(color: accent, fontWeight: FontWeight.w600),
      ),
    );
  }

  Widget _groupCard(String title, String key, IconData icon) {
    final raw = status[key];
    final group = raw is Map ? Map<String, dynamic>.from(raw) : <String, dynamic>{};
    final state = group['state']?.toString() ?? 'unknown';
    final accent = _stateAccent(state);
    final components = _components(key);
    return _SectionCard(
      borderColor: accent.withValues(alpha: 0.30),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: accent),
              const SizedBox(width: 10),
              Expanded(
                child: Text(title, style: Theme.of(context).textTheme.titleMedium),
              ),
              Text(
                _stateLabel(state),
                style: TextStyle(color: accent, fontWeight: FontWeight.w700),
              ),
            ],
          ),
          if (components.isNotEmpty) ...[
            const Divider(height: 24),
            ...components.map(_componentTile),
          ],
        ],
      ),
    );
  }

  String _formatExternalDate(dynamic raw) {
    final text = raw?.toString() ?? '';
    if (text.isEmpty) return 'Non disponibile';
    try {
      final dt = DateTime.parse(text).toLocal();
      String two(int value) => value.toString().padLeft(2, '0');
      return '${two(dt.day)}/${two(dt.month)}/${dt.year} ${two(dt.hour)}:${two(dt.minute)}:${two(dt.second)}';
    } catch (_) {
      return text;
    }
  }

  String _watchdogRawLabel(dynamic raw) {
    return switch (raw?.toString()) {
      'up' => 'UP',
      'grace' => 'IN RITARDO',
      'down' => 'DOWN',
      'paused' => 'IN PAUSA',
      'new' => 'NUOVO',
      _ => 'N/D',
    };
  }

  Widget _externalWatchdogCard() {
    final raw = status['external_watchdog'];
    final watchdog = raw is Map ? Map<String, dynamic>.from(raw) : <String, dynamic>{};
    final state = watchdog['state']?.toString() ?? 'unknown';
    final configured = watchdog['configured'] == true;
    final accent = _stateAccent(state);
    final rawStatus = watchdog['raw_status'];
    final lastPing = watchdog['last_ping'];
    final nextPing = watchdog['next_ping'];
    final summary = watchdog['summary']?.toString() ?? 'Stato esterno non disponibile';
    final name = watchdog['name']?.toString() ?? 'Healthchecks.io';

    return _SectionCard(
      borderColor: accent.withValues(alpha: 0.30),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(
                state == 'up'
                    ? Icons.cloud_done_outlined
                    : state == 'critical'
                        ? Icons.cloud_off_outlined
                        : Icons.cloud_outlined,
                color: accent,
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Text('Verifica esterna', style: Theme.of(context).textTheme.titleMedium),
              ),
              Text(
                configured ? _stateLabel(state) : 'Non configurato',
                style: TextStyle(color: accent, fontWeight: FontWeight.w700),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Text(name, style: Theme.of(context).textTheme.titleSmall),
          const SizedBox(height: 4),
          Text(summary),
          if (configured) ...[
            const Divider(height: 24),
            _kvRow('Stato Healthchecks', _watchdogRawLabel(rawStatus)),
            _kvRow('Ultimo ping', _formatExternalDate(lastPing)),
            _kvRow('Prossima scadenza', _formatExternalDate(nextPing)),
            _kvRow('Sorgente', 'Healthchecks.io · esterna'),
          ],
          const SizedBox(height: 10),
          Text(
            'Controllo indipendente da Sentinel. Se il NAS si spegne o Sentinel non invia più '
            'heartbeat, Healthchecks.io continua a rilevarlo e a notificare dall’esterno.',
            style: Theme.of(context).textTheme.bodySmall?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
          ),
        ],
      ),
    );
  }

  Widget _kvRow(String label, String value) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 138,
            child: Text(label, style: const TextStyle(fontWeight: FontWeight.w600)),
          ),
          const SizedBox(width: 10),
          Expanded(child: Text(value)),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final grafana = widget.links?['grafana']?.toString();
    final hostRaw = status['host'];
    final host = hostRaw is Map ? Map<String, dynamic>.from(hostRaw) : <String, dynamic>{};
    final pathRaw = status['observation_path'];
    final observation = pathRaw is Map ? Map<String, dynamic>.from(pathRaw) : <String, dynamic>{};
    final path = observation['path'] is List ? observation['path'] as List : const [];

    return RefreshIndicator(
      onRefresh: _loadStatus,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
        children: [
          Row(
            children: [
              Expanded(
                child: Text('Host Sentinel', style: Theme.of(context).textTheme.titleLarge),
              ),
              IconButton(
                tooltip: 'Aggiorna',
                onPressed: loading ? null : _loadStatus,
                icon: const Icon(Icons.refresh),
              ),
            ],
          ),
          const SizedBox(height: 10),
          if (loading)
            const _SectionCard(
              child: Padding(
                padding: EdgeInsets.all(24),
                child: Center(child: CircularProgressIndicator()),
              ),
            )
          else if (error != null)
            _SectionCard(
              child: Column(
                children: [
                  const Icon(Icons.error_outline, size: 44),
                  const SizedBox(height: 10),
                  Text(error!, textAlign: TextAlign.center),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: _loadStatus,
                    icon: const Icon(Icons.refresh),
                    label: const Text('RIPROVA'),
                  ),
                ],
              ),
            )
          else ...[
            _SectionCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.hub_outlined, size: 34),
                    title: Text(host['name']?.toString() ?? 'Host Network Sentinel'),
                    subtitle: Text(
                      [
                        if ((host['ip']?.toString() ?? '').isNotEmpty) host['ip'].toString(),
                        'Radice del percorso di osservazione',
                      ].join(' · '),
                    ),
                    trailing: const Text('SISTEMA'),
                  ),
                  if (path.isNotEmpty) ...[
                    const Divider(height: 24),
                    Text('Percorso di osservazione', style: Theme.of(context).textTheme.titleSmall),
                    const SizedBox(height: 10),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        for (var i = 0; i < path.length; i++) ...[
                          if (i > 0) const Icon(Icons.chevron_right, size: 18),
                          Chip(label: Text((path[i] as Map)['label']?.toString() ?? 'Nodo')),
                        ],
                      ],
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(height: 14),
            _groupCard('Piattaforma Sentinel', 'runtime', Icons.monitor_heart_outlined),
            const SizedBox(height: 14),
            _groupCard('Hardware Host', 'hardware', Icons.memory_outlined),
            const SizedBox(height: 14),
            _externalWatchdogCard(),
            const SizedBox(height: 24),
            Text('Approfondimento', style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 12),
            _MonitoringCard(
              title: 'Grafana',
              subtitle: grafana ?? 'Non configurato',
              icon: Icons.monitor_heart_outlined,
              onTap: () => widget.onOpenExternalUrl(grafana),
            ),
          ],
        ],
      ),
    );
  }
}

class _MetricPoint {
  const _MetricPoint({
    required this.cpuPercent,
    required this.memoryPercent,
    required this.cpuTemperature,
    required this.systemTemperature,
  });

  final double? cpuPercent;
  final double? memoryPercent;
  final double? cpuTemperature;
  final double? systemTemperature;

  factory _MetricPoint.fromJson(Map<String, dynamic> json) {
    double? number(dynamic value) {
      if (value is num) return value.toDouble();
      return double.tryParse(value?.toString() ?? '');
    }

    return _MetricPoint(
      cpuPercent: number(json['cpu_percent']),
      memoryPercent: number(json['memory_percent']),
      cpuTemperature: number(json['cpu_temperature_c']),
      systemTemperature: number(json['system_temperature_c']),
    );
  }
}

class _MetricChartCard extends StatelessWidget {
  const _MetricChartCard({
    required this.title,
    required this.unit,
    required this.values,
  });

  final String title;
  final String unit;
  final List<double?> values;

  @override
  Widget build(BuildContext context) {
    final valid = values.whereType<double>().toList();
    final latest = valid.isEmpty ? null : valid.last;
    final minimum =
        valid.isEmpty ? null : valid.reduce((a, b) => a < b ? a : b);
    final maximum =
        valid.isEmpty ? null : valid.reduce((a, b) => a > b ? a : b);

    String format(double? value) {
      if (value == null) return '-';
      return '${value.toStringAsFixed(1)} $unit';
    }

    return _SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Text(
                  title,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              ),
              Text(
                format(latest),
                style: Theme.of(context).textTheme.titleLarge,
              ),
            ],
          ),
          const SizedBox(height: 14),
          SizedBox(
            height: 150,
            width: double.infinity,
            child: CustomPaint(
              painter: _LineChartPainter(
                values: values,
                lineColor: Theme.of(context).colorScheme.primary,
                gridColor: Theme.of(context).dividerColor,
              ),
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(child: Text('Min ${format(minimum)}')),
              Text('Max ${format(maximum)}'),
            ],
          ),
        ],
      ),
    );
  }
}

class _LineChartPainter extends CustomPainter {
  const _LineChartPainter({
    required this.values,
    required this.lineColor,
    required this.gridColor,
  });

  final List<double?> values;
  final Color lineColor;
  final Color gridColor;

  @override
  void paint(Canvas canvas, Size size) {
    final valid = values.whereType<double>().toList();
    if (valid.length < 2) return;

    var minValue = valid.reduce((a, b) => a < b ? a : b);
    var maxValue = valid.reduce((a, b) => a > b ? a : b);

    if ((maxValue - minValue).abs() < 0.001) {
      minValue -= 1;
      maxValue += 1;
    }

    final gridPaint = Paint()
      ..color = gridColor.withValues(alpha: 0.35)
      ..strokeWidth = 1;

    for (var index = 0; index <= 3; index++) {
      final y = size.height * index / 3;
      canvas.drawLine(Offset(0, y), Offset(size.width, y), gridPaint);
    }

    final path = Path();
    var started = false;

    for (var index = 0; index < values.length; index++) {
      final value = values[index];
      if (value == null) {
        started = false;
        continue;
      }

      final x = size.width * index / (values.length - 1);
      final normalized = (value - minValue) / (maxValue - minValue);
      final y = size.height - (normalized * size.height);

      if (!started) {
        path.moveTo(x, y);
        started = true;
      } else {
        path.lineTo(x, y);
      }
    }

    final linePaint = Paint()
      ..color = lineColor
      ..strokeWidth = 3
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;

    canvas.drawPath(path, linePaint);
  }

  @override
  bool shouldRepaint(covariant _LineChartPainter oldDelegate) {
    return oldDelegate.values != values ||
        oldDelegate.lineColor != lineColor ||
        oldDelegate.gridColor != gridColor;
  }
}

class _NetworkMonitoringPage extends StatefulWidget {
  const _NetworkMonitoringPage({
    required this.apiUrl,
    required this.apiKey,
  });

  final String apiUrl;
  final String apiKey;

  @override
  State<_NetworkMonitoringPage> createState() =>
      _NetworkMonitoringPageState();
}

class _NetworkMonitoringPageState
    extends State<_NetworkMonitoringPage> {
  String selectedRange = '6h';
  bool loading = true;
  String? error;
  List<_NetworkPort> ports = [];
  Map<String, dynamic> summary = {};
  Map<String, dynamic> fritzCurrent = {};
  List<_FritzTrafficPoint> fritzWanPoints = [];
  List<_FritzWlanBand> fritzWlans = [];
  String networkSection = 'monitoring';

  @override
  void initState() {
    super.initState();
    _load();
  }

  Map<String, String> get headers => <String, String>{
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  Future<void> _load() async {
    setState(() {
      loading = true;
      error = null;
    });

    try {
      final responses = await Future.wait([
        http.get(
          Uri.parse(
            '${widget.apiUrl}/api/v1/metrics/network?range=$selectedRange',
          ),
          headers: headers,
        ).timeout(const Duration(seconds: 20)),
        http.get(
          Uri.parse(
            '${widget.apiUrl}/api/v1/metrics/fritz-network?range=$selectedRange',
          ),
          headers: headers,
        ).timeout(const Duration(seconds: 20)),
      ]);

      if (responses[0].statusCode != 200) {
        throw Exception(
          'Switch HTTP ${responses[0].statusCode}: ${responses[0].body}',
        );
      }

      if (responses[1].statusCode != 200) {
        throw Exception(
          'FRITZ HTTP ${responses[1].statusCode}: ${responses[1].body}',
        );
      }

      final data =
          jsonDecode(responses[0].body) as Map<String, dynamic>;
      final fritz =
          jsonDecode(responses[1].body) as Map<String, dynamic>;

      final rawPorts = data['ports'] as List<dynamic>? ?? [];
      final rawWan = fritz['wan_points'] as List<dynamic>? ?? [];
      final rawWlans = fritz['wlans'] as List<dynamic>? ?? [];

      if (!mounted) return;

      setState(() {
        ports = rawPorts
            .whereType<Map<String, dynamic>>()
            .map(_NetworkPort.fromJson)
            .toList();
        summary = data['summary'] as Map<String, dynamic>? ?? {};
        fritzCurrent =
            fritz['current'] as Map<String, dynamic>? ?? {};
        fritzWanPoints = rawWan
            .whereType<Map<String, dynamic>>()
            .map(_FritzTrafficPoint.fromJson)
            .toList();
        fritzWlans = rawWlans
            .whereType<Map<String, dynamic>>()
            .map(_FritzWlanBand.fromJson)
            .toList();
        loading = false;
      });
    } catch (exception) {
      if (!mounted) return;
      setState(() {
        loading = false;
        error = exception.toString();
      });
    }
  }

  Future<void> _editNetworkPort(_NetworkPort port) async {
    // La scheda porta e la scheda dispositivo modificano la stessa
    // topologia canonica esposta dall'API. Non esiste una seconda mappa locale.
    Map<String, dynamic> topology;
    List<Map<String, dynamic>> registeredDevices;
    try {
      final responses = await Future.wait([
        http.get(
          Uri.parse('${widget.apiUrl}/api/v1/network-topology'),
          headers: headers,
        ).timeout(const Duration(seconds: 15)),
        http.get(
          Uri.parse('${widget.apiUrl}/api/v1/devices'),
          headers: headers,
        ).timeout(const Duration(seconds: 15)),
      ]);
      if (responses[0].statusCode != 200) {
        throw Exception(
          'Topologia HTTP ${responses[0].statusCode}: ${responses[0].body}',
        );
      }
      if (responses[1].statusCode != 200) {
        throw Exception(
          'Dispositivi HTTP ${responses[1].statusCode}: ${responses[1].body}',
        );
      }
      topology = jsonDecode(responses[0].body) as Map<String, dynamic>;
      registeredDevices = (jsonDecode(responses[1].body) as List<dynamic>)
          .whereType<Map<String, dynamic>>()
          .where(
            (item) =>
                item['registered'] == true &&
                item['is_sentinel_host'] != true &&
                item['system_role']?.toString() != 'sentinel_host' &&
                item['attachment_type']?.toString() != 'infrastructure',
          )
          .toList();
    } catch (exception) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Impossibile leggere la topologia: $exception')),
      );
      return;
    }

    final assignments =
        (topology['port_assignments'] as List<dynamic>? ?? [])
            .whereType<Map<String, dynamic>>()
            .toList();
    final nodes = (topology['nodes'] as List<dynamic>? ?? [])
        .whereType<Map<String, dynamic>>()
        .toList();

    final currentAssignment = assignments.cast<Map<String, dynamic>?>().firstWhere(
          (item) =>
              item?['node_id']?.toString() == port.nodeId &&
              (item?['port'] as num?)?.toInt() == port.portNumber,
          orElse: () => null,
        );

    final currentDeviceId = currentAssignment?['device_id']?.toString();
    final currentDownstreamId =
        currentAssignment?['downstream_node_id']?.toString();
    final currentUpstreamId =
        currentAssignment?['upstream_node_id']?.toString();
    final passiveAssignments =
        (topology['passive_assignments'] as List<dynamic>? ?? [])
            .whereType<Map<String, dynamic>>()
            .toList();
    final selectedPassiveDeviceIds = <String>{
      ...passiveAssignments
          .where(
            (item) =>
                item['parent_node_id']?.toString() == currentDownstreamId,
          )
          .map((item) => item['device_id']?.toString() ?? '')
          .where((value) => value.isNotEmpty),
    };

    var attachmentMode = (currentUpstreamId != null &&
            currentUpstreamId.isNotEmpty)
        ? 'upstream'
        : (currentDownstreamId != null && currentDownstreamId.isNotEmpty)
            ? 'downstream'
            : (currentDeviceId != null && currentDeviceId.isNotEmpty)
                ? 'device'
                : 'none';
    String? selectedDeviceId =
        attachmentMode == 'device' ? currentDeviceId : null;
    String? selectedDownstreamId =
        attachmentMode == 'downstream' ? currentDownstreamId : null;
    String? selectedUpstreamId =
        attachmentMode == 'upstream' ? currentUpstreamId : null;
    final sentinelHosts = nodes
        .where((item) => item['type']?.toString() == 'sentinel_host')
        .toList();

    final nameController = TextEditingController(text: port.name);
    var enabled = port.enabled;
    var role = port.role;
    var monitorLink = port.monitorLink;
    var expectedUp = port.expectedUp;
    var alertErrors = port.alertErrors;
    var alertDiscards = port.alertDiscards;
    var errorThreshold = port.errorThreshold;
    var discardThreshold = port.discardThreshold;

    final confirmed = await showDialog<bool>(
          context: context,
          builder: (dialogContext) => StatefulBuilder(
            builder: (context, setDialogState) => AlertDialog(
              insetPadding: const EdgeInsets.symmetric(
                horizontal: 18,
                vertical: 24,
              ),
              title: Text('Configura porta ${port.portNumber}'),
              content: SizedBox(
                width: 520,
                child: SingleChildScrollView(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      TextField(
                        controller: nameController,
                        decoration: const InputDecoration(
                          labelText: 'Nome porta',
                        ),
                      ),
                      const SizedBox(height: 12),
                      DropdownButtonFormField<String>(
                        isExpanded: true,
                        initialValue: attachmentMode,
                        decoration: const InputDecoration(
                          labelText: 'Associazione topologica',
                          border: OutlineInputBorder(),
                        ),
                        items: const [
                          DropdownMenuItem(
                            value: 'none',
                            child: Text('Nessuna associazione'),
                          ),
                          DropdownMenuItem(
                            value: 'device',
                            child: Text('Dispositivo diretto'),
                          ),
                          DropdownMenuItem(
                            value: 'downstream',
                            child: Text('Apparato / segmento a valle'),
                          ),
                          DropdownMenuItem(
                            value: 'upstream',
                            child: Text('Porta principale Sentinel / uplink a radice'),
                          ),
                        ],
                        onChanged: (value) {
                          if (value == null) return;
                          setDialogState(() {
                            attachmentMode = value;
                            if (value != 'device') selectedDeviceId = null;
                            if (value != 'downstream') selectedDownstreamId = null;
                            if (value != 'upstream') selectedUpstreamId = null;
                            if (value == 'device') role = 'access';
                            if (value == 'downstream') role = 'downlink';
                            if (value == 'upstream') {
                              role = 'uplink';
                              selectedUpstreamId = sentinelHosts.isNotEmpty
                                  ? sentinelHosts.first['id']?.toString()
                                  : null;
                            }
                          });
                        },
                      ),
                      if (attachmentMode == 'device') ...[
                        const SizedBox(height: 12),
                        DropdownButtonFormField<String>(
                          isExpanded: true,
                          initialValue: registeredDevices.any(
                            (item) =>
                                item['mac']?.toString() == selectedDeviceId,
                          )
                              ? selectedDeviceId
                              : null,
                          decoration: const InputDecoration(
                            labelText: 'Dispositivo collegato',
                            border: OutlineInputBorder(),
                          ),
                          items: registeredDevices
                              .map(
                                (item) => DropdownMenuItem<String>(
                                  value: item['mac']?.toString(),
                                  child: Text(
                                    item['name']?.toString() ??
                                        item['mac']?.toString() ??
                                        'Dispositivo',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              )
                              .toList(),
                          onChanged: (value) => setDialogState(
                            () => selectedDeviceId = value,
                          ),
                        ),
                      ],
                      if (attachmentMode == 'downstream') ...[
                        const SizedBox(height: 12),
                        DropdownButtonFormField<String>(
                          isExpanded: true,
                          initialValue: nodes.any(
                            (item) =>
                                item['id']?.toString() ==
                                selectedDownstreamId,
                          )
                              ? selectedDownstreamId
                              : null,
                          decoration: const InputDecoration(
                            labelText: 'Apparato / segmento a valle',
                            border: OutlineInputBorder(),
                          ),
                          items: nodes
                              .where(
                                (item) =>
                                    item['id']?.toString() != port.nodeId,
                              )
                              .map(
                                (item) => DropdownMenuItem<String>(
                                  value: item['id']?.toString(),
                                  child: Text(
                                    '${item['name'] ?? item['id']}'
                                    '${item['type']?.toString() == 'unmanaged_switch' ? ' · unmanaged' : ''}',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              )
                              .toList(),
                          onChanged: (value) => setDialogState(() {
                            if (selectedDownstreamId != value) {
                              selectedPassiveDeviceIds.clear();
                            }
                            selectedDownstreamId = value;
                          }),
                        ),
                        if (nodes.any(
                          (item) =>
                              item['id']?.toString() == selectedDownstreamId &&
                              item['type']?.toString() == 'unmanaged_switch',
                        )) ...[
                          const SizedBox(height: 12),
                          const Align(
                            alignment: Alignment.centerLeft,
                            child: Text(
                              'Dispositivi dietro lo switch unmanaged',
                              style: TextStyle(fontWeight: FontWeight.w700),
                            ),
                          ),
                          const SizedBox(height: 6),
                          ...registeredDevices.map((item) {
                            final mac = item['mac']?.toString() ?? '';
                            final checked =
                                selectedPassiveDeviceIds.contains(mac);
                            return CheckboxListTile(
                              dense: true,
                              contentPadding: EdgeInsets.zero,
                              value: checked,
                              title: Text(
                                item['name']?.toString() ?? mac,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                              ),
                              subtitle: Text(mac),
                              onChanged: (value) => setDialogState(() {
                                if (value == true) {
                                  selectedPassiveDeviceIds.add(mac);
                                } else {
                                  selectedPassiveDeviceIds.remove(mac);
                                }
                              }),
                            );
                          }),
                        ],
                        const SizedBox(height: 8),
                        const Align(
                          alignment: Alignment.centerLeft,
                          child: Text(
                            'Uno switch unmanaged è un nodo passivo: non viene '
                            'monitorato direttamente e può avere più dispositivi '
                            'associati a valle.',
                          ),
                        ),
                      ],
                      const SizedBox(height: 12),
                      if (attachmentMode == 'upstream') ...[
                        const SizedBox(height: 12),
                        DropdownButtonFormField<String>(
                          isExpanded: true,
                          initialValue: sentinelHosts.any(
                            (item) => item['id']?.toString() == selectedUpstreamId,
                          )
                              ? selectedUpstreamId
                              : null,
                          decoration: const InputDecoration(
                            labelText: 'Host Sentinel a monte',
                            border: OutlineInputBorder(),
                          ),
                          items: sentinelHosts
                              .map(
                                (item) => DropdownMenuItem<String>(
                                  value: item['id']?.toString(),
                                  child: Text(
                                    item['name']?.toString() ?? 'Host Sentinel',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              )
                              .toList(),
                          onChanged: (value) => setDialogState(
                            () => selectedUpstreamId = value,
                          ),
                        ),
                        const SizedBox(height: 8),
                        const Text(
                          'Questa porta collega il primo apparato managed direttamente '
                          'all’Host Sentinel. È la porta principale da cui parte il '
                          'percorso di osservazione.',
                        ),
                      ],
                      DropdownButtonFormField<String>(
                        isExpanded: true,
                        initialValue: role,
                        decoration: const InputDecoration(
                          labelText: 'Ruolo',
                          border: OutlineInputBorder(),
                        ),
                        items: const [
                          DropdownMenuItem(
                            value: 'access',
                            child: Text('Dispositivo collegato'),
                          ),
                          DropdownMenuItem(
                            value: 'free',
                            child: Text('Porta libera'),
                          ),
                          DropdownMenuItem(
                            value: 'ignored',
                            child: Text('Ignorata / disattivata'),
                          ),
                          DropdownMenuItem(
                            value: 'uplink',
                            child: Text('Uplink verso apparato a monte'),
                          ),
                          DropdownMenuItem(
                            value: 'downlink',
                            child: Text('Collegamento a apparato a valle'),
                          ),
                          DropdownMenuItem(
                            value: 'sensor',
                            child: Text('Security Sensor / Mirror'),
                          ),
                        ],
                        onChanged: (value) {
                          if (value == null) return;
                          setDialogState(() {
                            role = value;
                            if (value == 'free' || value == 'ignored') {
                              monitorLink = false;
                              expectedUp = false;
                              alertErrors = false;
                              alertDiscards = false;
                              attachmentMode = 'none';
                              selectedDeviceId = null;
                              selectedDownstreamId = null;
                              selectedUpstreamId = null;
                            } else if (value == 'sensor') {
                              // Destinazione SPAN/mirror: nessun endpoint viene
                              // associato ai MAC osservati nel traffico duplicato.
                              enabled = true;
                              monitorLink = true;
                              expectedUp = true;
                              alertErrors = false;
                              alertDiscards = false;
                              attachmentMode = 'none';
                              selectedDeviceId = null;
                              selectedDownstreamId = null;
                              selectedUpstreamId = null;
                            }
                          });
                        },
                      ),
                      if (role == 'sensor') ...[
                        const SizedBox(height: 8),
                        const Text(
                          'Modalità passiva SPAN/mirror: la porta non rappresenta '
                          'un dispositivo LAN e non associa automaticamente i MAC '
                          'osservati. Viene controllato soltanto il link fisico.',
                        ),
                      ],
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Porta attiva'),
                        value: enabled,
                        onChanged: role == 'sensor'
                            ? null
                            : (value) => setDialogState(() => enabled = value),
                      ),
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Allarme link'),
                        subtitle: const Text(
                          'Segnala se una porta attesa UP va DOWN',
                        ),
                        value: monitorLink,
                        onChanged: enabled &&
                                role != 'free' &&
                                role != 'ignored' &&
                                role != 'sensor'
                            ? (value) => setDialogState(() {
                                  monitorLink = value;
                                  if (!value) expectedUp = false;
                                })
                            : null,
                      ),
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Link normalmente attivo'),
                        value: expectedUp,
                        onChanged: monitorLink && role != 'sensor'
                            ? (value) =>
                                setDialogState(() => expectedUp = value)
                            : null,
                      ),
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Allarme errori'),
                        value: alertErrors,
                        onChanged: enabled &&
                                role != 'free' &&
                                role != 'ignored' &&
                                role != 'sensor'
                            ? (value) =>
                                setDialogState(() => alertErrors = value)
                            : null,
                      ),
                      if (alertErrors)
                        DropdownButtonFormField<int>(
                          isExpanded: true,
                          initialValue: errorThreshold,
                          decoration: const InputDecoration(
                            labelText: 'Soglia errori',
                            border: OutlineInputBorder(),
                          ),
                          items: const [1, 10, 100, 1000]
                              .map(
                                (value) => DropdownMenuItem(
                                  value: value,
                                  child: Text('$value'),
                                ),
                              )
                              .toList(),
                          onChanged: (value) {
                            if (value != null) {
                              setDialogState(
                                () => errorThreshold = value,
                              );
                            }
                          },
                        ),
                      SwitchListTile(
                        contentPadding: EdgeInsets.zero,
                        title: const Text('Allarme discards'),
                        value: alertDiscards,
                        onChanged: enabled &&
                                role != 'free' &&
                                role != 'ignored' &&
                                role != 'sensor'
                            ? (value) => setDialogState(
                                  () => alertDiscards = value,
                                )
                            : null,
                      ),
                      if (alertDiscards)
                        DropdownButtonFormField<int>(
                          isExpanded: true,
                          initialValue: discardThreshold,
                          decoration: const InputDecoration(
                            labelText: 'Soglia discards',
                            border: OutlineInputBorder(),
                          ),
                          items: const [1, 10, 100, 1000]
                              .map(
                                (value) => DropdownMenuItem(
                                  value: value,
                                  child: Text('$value'),
                                ),
                              )
                              .toList(),
                          onChanged: (value) {
                            if (value != null) {
                              setDialogState(
                                () => discardThreshold = value,
                              );
                            }
                          },
                        ),
                    ],
                  ),
                ),
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialogContext, false),
                  child: const Text('ANNULLA'),
                ),
                FilledButton(
                  onPressed: (attachmentMode == 'device' &&
                              selectedDeviceId == null) ||
                          (attachmentMode == 'downstream' &&
                              selectedDownstreamId == null) ||
                          (attachmentMode == 'upstream' &&
                              selectedUpstreamId == null)
                      ? null
                      : () => Navigator.pop(dialogContext, true),
                  child: const Text('SALVA'),
                ),
              ],
            ),
          ),
        ) ??
        false;

    if (!confirmed) return;

    final authorized = await SentinelSensitiveAction.confirm(
      context,
      reason: 'Conferma la modifica della porta di rete',
    );
    if (!authorized) return;

    try {
      final response = await http.patch(
        Uri.parse(
          '${widget.apiUrl}/api/v1/network-topology/nodes/'
          '${port.nodeId}/ports/${port.portNumber}',
        ),
        headers: {
          ...headers,
          'Content-Type': 'application/json',
        },
        body: jsonEncode({
          'label': nameController.text.trim().isEmpty
              ? 'Porta ${port.portNumber}'
              : nameController.text.trim(),
          'enabled': enabled,
          'role': role,
          'monitor_link': monitorLink,
          'expected_up': expectedUp,
          'alert_errors': alertErrors,
          'alert_discards': alertDiscards,
          'error_threshold': errorThreshold,
          'discard_threshold': discardThreshold,
          'device_id':
              attachmentMode == 'device' ? selectedDeviceId : null,
          'downstream_node_id':
              attachmentMode == 'downstream' ? selectedDownstreamId : null,
          'passive_device_ids': attachmentMode == 'downstream' &&
                  nodes.any(
                    (item) =>
                        item['id']?.toString() == selectedDownstreamId &&
                        item['type']?.toString() == 'unmanaged_switch',
                  )
              ? selectedPassiveDeviceIds.toList()
              : null,
        }),
      ).timeout(const Duration(seconds: 15));

      if (response.statusCode != 200) {
        throw Exception(
          'HTTP ${response.statusCode}: ${response.body}',
        );
      }

      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Configurazione porta salvata')),
      );
      await _load();
    } catch (exception) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(exception.toString())),
      );
    }
  }

  Future<void> _changeRange(String value) async {
    if (selectedRange == value) return;
    setState(() => selectedRange = value);
    await _load();
  }

  String _whole(dynamic value) {
    if (value is num) return value.round().toString();
    return value?.toString() ?? '0';
  }

  @override
  Widget build(BuildContext context) {
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                'Monitoraggio Rete',
                style: Theme.of(context).textTheme.titleLarge,
              ),
            ),
            IconButton(
              tooltip: 'Gestisci topologia',
              onPressed: () async {
                await Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => _NetworkTopologyPage(
                      apiUrl: widget.apiUrl,
                      apiKey: widget.apiKey,
                    ),
                  ),
                );
                await _load();
              },
              icon: const Icon(Icons.account_tree_outlined),
            ),
            IconButton(
              tooltip: 'Servizi generali',
              onPressed: () async {
                await Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => _GeneralServicesPage(
                      apiUrl: widget.apiUrl,
                      apiKey: widget.apiKey,
                    ),
                  ),
                );
              },
              icon: const Icon(Icons.monitor_heart_outlined),
            ),
            IconButton(
              tooltip: 'Aggiorna rete',
              onPressed: loading ? null : _load,
              icon: const Icon(Icons.refresh),
            ),
          ],
        ),
        const SizedBox(height: 12),
        SegmentedButton<String>(
          segments: const [
            ButtonSegment(
              value: 'monitoring',
              icon: Icon(Icons.monitor_heart_outlined),
              label: Text('Monitoraggio'),
            ),
            ButtonSegment(
              value: 'topology',
              icon: Icon(Icons.account_tree_outlined),
              label: Text('Topologia'),
            ),
          ],
          selected: {networkSection},
          onSelectionChanged: (values) {
            setState(() => networkSection = values.first);
          },
        ),
        const SizedBox(height: 16),
        if (networkSection == 'topology')
          _NetworkTopologyOverview(
            apiUrl: widget.apiUrl,
            apiKey: widget.apiKey,
            onEdit: () async {
              await Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => _NetworkTopologyPage(
                    apiUrl: widget.apiUrl,
                    apiKey: widget.apiKey,
                  ),
                ),
              );
              if (mounted) setState(() {});
            },
          )
        else ...[
        SegmentedButton<String>(
          segments: const [
            ButtonSegment(value: '6h', label: Text('6 ore')),
            ButtonSegment(value: '24h', label: Text('24 ore')),
            ButtonSegment(value: '7d', label: Text('7 giorni')),
          ],
          selected: {selectedRange},
          onSelectionChanged: (values) => _changeRange(values.first),
        ),
        const SizedBox(height: 16),
        if (loading)
          const _SectionCard(
            child: Center(
              child: Padding(
                padding: EdgeInsets.all(20),
                child: CircularProgressIndicator(),
              ),
            ),
          )
        else if (error != null)
          _SectionCard(
            child: Column(
              children: [
                const Icon(Icons.error_outline, size: 42),
                const SizedBox(height: 10),
                const Text('Dati di rete non disponibili'),
                const SizedBox(height: 6),
                Text(error!, textAlign: TextAlign.center),
                const SizedBox(height: 12),
                FilledButton(
                  onPressed: _load,
                  child: const Text('RIPROVA'),
                ),
              ],
            ),
          )
        else ...[
          _NetworkOverviewCounters(current: fritzCurrent),
          const SizedBox(height: 8),
          _FritzNetworkSection(
            current: fritzCurrent,
            points: fritzWanPoints,
            wlans: fritzWlans,
          ),
          const SizedBox(height: 22),
          GridView.count(
            crossAxisCount: 2,
            crossAxisSpacing: 10,
            mainAxisSpacing: 10,
            childAspectRatio: 1.55,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            children: [
              _NetworkMetricCard(
                label: 'Porte attive',
                value: _whole(summary['ports_up']),
                icon: Icons.check_circle_outline,
              ),
              _NetworkMetricCard(
                label: 'Porte libere',
                value: _whole(summary['ports_free']),
                icon: Icons.power_off_outlined,
              ),
              _NetworkMetricCard(
                label: 'Porte in allarme',
                value: ports.where((port) => port.hasActiveAlarm).length.toString(),
                icon: Icons.warning_amber_outlined,
              ),
              _NetworkMetricCard(
                label: 'Errori / scartati',
                value:
                    '${_whole(summary['errors_total'])} / ${_whole(summary['discards_total'])}',
                icon: Icons.data_usage_outlined,
              ),
            ],
          ),
          const SizedBox(height: 20),
          Text(
            'SwitchPrincipale',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: 10),
          ...ports.map(
            (port) => Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: _NetworkPortCard(
                port: port,
                onTap: () => _editNetworkPort(port),
                onChart: () async {
                  await Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => _PortTrafficPage(
                        apiUrl: widget.apiUrl,
                        apiKey: widget.apiKey,
                        port: port,
                      ),
                    ),
                  );
                },
              ),
            ),
          ),
        ],
        ],
      ],
    );
  }
}



class _NetworkTopologyOverview extends StatefulWidget {
  const _NetworkTopologyOverview({
    required this.apiUrl,
    required this.apiKey,
    required this.onEdit,
  });

  final String apiUrl;
  final String apiKey;
  final Future<void> Function() onEdit;

  @override
  State<_NetworkTopologyOverview> createState() => _NetworkTopologyOverviewState();
}

class _NetworkTopologyOverviewState extends State<_NetworkTopologyOverview> {
  bool loading = true;
  String? error;
  Map<String, dynamic> topology = {};
  List<Map<String, dynamic>> devices = [];

  Map<String, String> get headers => {
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final responses = await Future.wait([
        http.get(
          Uri.parse('${widget.apiUrl}/api/v1/network-topology'),
          headers: headers,
        ).timeout(const Duration(seconds: 15)),
        http.get(
          Uri.parse('${widget.apiUrl}/api/v1/devices'),
          headers: headers,
        ).timeout(const Duration(seconds: 15)),
      ]);
      if (responses[0].statusCode != 200) {
        throw Exception('Topologia HTTP ${responses[0].statusCode}: ${responses[0].body}');
      }
      if (responses[1].statusCode != 200) {
        throw Exception('Dispositivi HTTP ${responses[1].statusCode}: ${responses[1].body}');
      }
      final topologyData = jsonDecode(responses[0].body) as Map<String, dynamic>;
      final devicesData = jsonDecode(responses[1].body);
      final rawDevices = devicesData is List
          ? devicesData
          : (devicesData is Map<String, dynamic>
              ? (devicesData['devices'] as List<dynamic>? ?? [])
              : <dynamic>[]);
      if (!mounted) return;
      setState(() {
        topology = topologyData;
        devices = rawDevices
            .whereType<Map<String, dynamic>>()
            .where((item) => item['registered'] == true)
            .toList();
        loading = false;
      });
    } catch (exception) {
      if (!mounted) return;
      setState(() {
        loading = false;
        error = exception.toString();
      });
    }
  }

  String _norm(String? value) => (value ?? '').trim().toUpperCase();

  Map<String, dynamic>? _deviceById(String id) {
    final wanted = _norm(id);
    for (final device in devices) {
      final mac = _norm(device['mac']?.toString());
      final deviceId = _norm(device['id']?.toString());
      if (mac == wanted || deviceId == wanted) return device;
    }
    return null;
  }

  String _deviceName(String id) {
    final device = _deviceById(id);
    return device?['name']?.toString() ?? device?['display_name']?.toString() ?? id;
  }

  Future<void> _openDevice(String id) async {
    final device = _deviceById(id);
    if (device == null) return;
    await Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => _DeviceDetailPage(
          device: Map<String, dynamic>.from(device),
          apiUrl: widget.apiUrl,
          apiKey: widget.apiKey,
        ),
      ),
    );
    if (mounted) await _load();
  }

  Widget _deviceRow(String id, String relation) {
    final device = _deviceById(id);
    final online = device?['online'] == true || device?['is_online'] == true;
    final statusKnown = device != null &&
        (device.containsKey('online') || device.containsKey('is_online'));
    final color = statusKnown
        ? (online ? Theme.of(context).colorScheme.primary : Theme.of(context).colorScheme.tertiary)
        : Theme.of(context).colorScheme.onSurfaceVariant;
    final content = Padding(
      padding: const EdgeInsets.only(left: 26, top: 8, bottom: 2),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.devices_other_outlined, size: 18, color: color),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(_deviceName(id), style: const TextStyle(fontWeight: FontWeight.w600)),
                Text(relation, style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
          ),
          if (device != null) ...[
            const SizedBox(width: 6),
            Icon(Icons.chevron_right, size: 18, color: Theme.of(context).colorScheme.onSurfaceVariant),
          ],
        ],
      ),
    );
    if (device == null) return content;
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: () => _openDevice(id),
      child: content,
    );
  }

  Widget _nodeTree(
    Map<String, dynamic> node,
    Map<String, List<Map<String, dynamic>>> childrenByParent,
    Map<String, List<Map<String, dynamic>>> portsByNode,
    Map<String, List<String>> passiveByNode,
    Map<String, List<String>> wifiByNode,
    Set<String> visited,
    int depth,
  ) {
    final id = node['id']?.toString() ?? '';
    if (id.isEmpty || visited.contains(id)) return const SizedBox.shrink();
    visited.add(id);
    final type = node['type']?.toString() ?? 'node';
    final name = node['name']?.toString() ?? id;
    final childLinks = childrenByParent[id] ?? const [];
    final portRows = portsByNode[id] ?? const [];
    final directDevices = <MapEntry<String, String>>[];
    for (final port in portRows) {
      final deviceId = port['device_id']?.toString();
      if (deviceId != null && deviceId.isNotEmpty) {
        final number = (port['port'] as num?)?.toInt();
        directDevices.add(MapEntry(deviceId, number == null ? 'Cablato diretto' : 'Porta $number · cablato diretto'));
      }
    }
    final passiveDevices = passiveByNode[id] ?? const [];
    final wifiDevices = wifiByNode[id] ?? const [];
    IconData icon;
    switch (type) {
      case 'router':
        icon = Icons.router_outlined;
        break;
      case 'switch':
        icon = Icons.hub_outlined;
        break;
      case 'sentinel_host':
        icon = Icons.hub_outlined;
        break;
      case 'unmanaged_switch':
        icon = Icons.device_hub_outlined;
        break;
      case 'access_point':
        icon = Icons.wifi_outlined;
        break;
      default:
        icon = Icons.lan_outlined;
    }
    return Padding(
      padding: EdgeInsets.only(left: depth * 16.0, bottom: 10),
      child: _SectionCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(icon, size: 22),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(name, style: const TextStyle(fontWeight: FontWeight.w700)),
                      Text(
                        type == 'sentinel_host'
                            ? 'Host Sentinel · radice osservazione'
                            : type == 'unmanaged_switch'
                            ? 'Switch unmanaged · nodo passivo'
                            : type.replaceAll('_', ' '),
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                      if ((node['device_id']?.toString() ?? '').isNotEmpty && type != 'sentinel_host')
                        Text(
                          'Identità dispositivo registrato associata',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                    ],
                  ),
                ),
              ],
            ),
            ...directDevices.map((entry) => _deviceRow(entry.key, entry.value)),
            ...passiveDevices.map((id) => _deviceRow(id, 'Dietro switch unmanaged')),
            ...wifiDevices.map((id) => _deviceRow(id, 'Wi-Fi')),
            ...childLinks.map((link) {
              final childId = link['to_node']?.toString() ?? '';
              final nodes = (topology['nodes'] as List<dynamic>? ?? []).whereType<Map<String, dynamic>>();
              Map<String, dynamic>? child;
              for (final candidate in nodes) {
                if (candidate['id']?.toString() == childId) {
                  child = candidate;
                  break;
                }
              }
              if (child == null) return const SizedBox.shrink();
              final fromPort = (link['from_port'] as num?)?.toInt();
              final toPort = (link['to_port'] as num?)?.toInt();
              final parentType = type;
              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding: const EdgeInsets.only(left: 18, top: 10, bottom: 4),
                    child: Row(
                      children: [
                        const Icon(Icons.south_east, size: 16),
                        const SizedBox(width: 6),
                        Text(
                          parentType == 'sentinel_host' && toPort != null
                              ? 'Porta principale Sentinel $toPort →'
                              : (fromPort == null ? 'A valle' : 'Porta $fromPort →'),
                        ),
                      ],
                    ),
                  ),
                  _nodeTree(child!, childrenByParent, portsByNode, passiveByNode, wifiByNode, visited, depth + 1),
                ],
              );
            }),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    if (loading) {
      return const _SectionCard(
        child: Padding(
          padding: EdgeInsets.all(24),
          child: Center(child: CircularProgressIndicator()),
        ),
      );
    }
    if (error != null) {
      return _SectionCard(
        child: Column(
          children: [
            const Icon(Icons.error_outline, size: 40),
            const SizedBox(height: 8),
            const Text('Topologia non disponibile'),
            const SizedBox(height: 6),
            Text(error!, textAlign: TextAlign.center),
            const SizedBox(height: 12),
            FilledButton(onPressed: _load, child: const Text('RIPROVA')),
          ],
        ),
      );
    }

    final nodes = (topology['nodes'] as List<dynamic>? ?? []).whereType<Map<String, dynamic>>().toList();
    final links = (topology['links'] as List<dynamic>? ?? []).whereType<Map<String, dynamic>>().where((l) => l['enabled'] != false).toList();
    final ports = (topology['port_assignments'] as List<dynamic>? ?? []).whereType<Map<String, dynamic>>().toList();
    final passive = (topology['passive_assignments'] as List<dynamic>? ?? []).whereType<Map<String, dynamic>>().toList();
    final wifi = (topology['wireless_assignments'] as List<dynamic>? ?? []).whereType<Map<String, dynamic>>().toList();

    final childrenByParent = <String, List<Map<String, dynamic>>>{};
    final childIds = <String>{};
    for (final link in links) {
      final parent = link['from_node']?.toString() ?? '';
      final child = link['to_node']?.toString() ?? '';
      if (parent.isEmpty || child.isEmpty) continue;
      childrenByParent.putIfAbsent(parent, () => []).add(link);
      childIds.add(child);
    }
    final portsByNode = <String, List<Map<String, dynamic>>>{};
    for (final port in ports) {
      final nodeId = port['node_id']?.toString() ?? '';
      if (nodeId.isNotEmpty) portsByNode.putIfAbsent(nodeId, () => []).add(port);
    }
    final passiveByNode = <String, List<String>>{};
    for (final assignment in passive) {
      final nodeId = assignment['parent_node_id']?.toString() ?? '';
      final deviceId = assignment['device_id']?.toString() ?? '';
      if (nodeId.isNotEmpty && deviceId.isNotEmpty) {
        passiveByNode.putIfAbsent(nodeId, () => []).add(deviceId);
      }
    }
    final wifiByNode = <String, List<String>>{};
    for (final assignment in wifi) {
      final nodeId = assignment['parent_node_id']?.toString() ?? '';
      final deviceId = assignment['device_id']?.toString() ?? '';
      if (nodeId.isNotEmpty && deviceId.isNotEmpty) {
        wifiByNode.putIfAbsent(nodeId, () => []).add(deviceId);
      }
    }
    final roots = nodes.where((node) => !childIds.contains(node['id']?.toString() ?? '')).toList();

    final assigned = <String>{};
    for (final node in nodes) {
      final representedDevice = node['device_id']?.toString();
      if (representedDevice != null && representedDevice.isNotEmpty) {
        assigned.add(_norm(representedDevice));
      }
    }
    for (final port in ports) {
      final id = port['device_id']?.toString();
      if (id != null && id.isNotEmpty) assigned.add(_norm(id));
    }
    for (final assignment in passive) {
      assigned.add(_norm(assignment['device_id']?.toString()));
    }
    for (final assignment in wifi) {
      assigned.add(_norm(assignment['device_id']?.toString()));
    }
    final unassigned = devices.where((device) {
      final mac = _norm(device['mac']?.toString());
      final id = _norm(device['id']?.toString());
      return !assigned.contains(mac) && !assigned.contains(id);
    }).toList();

    final nodeById = <String, Map<String, dynamic>>{
      for (final node in nodes)
        if ((node['id']?.toString() ?? '').isNotEmpty) node['id'].toString(): node,
    };
    final incompleteLinks = links.where((link) {
      final parentId = link['from_node']?.toString() ?? '';
      final parentType = nodeById[parentId]?['type']?.toString() ?? '';
      if (parentType == 'sentinel_host') {
        return (link['to_port'] as num?)?.toInt() == null;
      }
      return (link['from_port'] as num?)?.toInt() == null;
    }).toList();
    final associatedCount = devices.length >= unassigned.length
        ? devices.length - unassigned.length
        : 0;
    final topologyComplete = nodes.isNotEmpty &&
        unassigned.isEmpty &&
        incompleteLinks.isEmpty &&
        roots.length == 1 &&
        roots.first['type']?.toString() == 'sentinel_host';

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                'Mappa topologica',
                style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700),
              ),
            ),
            IconButton(onPressed: _load, tooltip: 'Aggiorna topologia', icon: const Icon(Icons.refresh)),
          ],
        ),
        const SizedBox(height: 6),
        Text('Mostra apparati, collegamenti strutturali e dispositivi associati. Lo stato degli allarmi resta deciso dall’Event Monitor.'),
        const SizedBox(height: 12),
        _SectionCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(
                    topologyComplete ? Icons.verified_outlined : Icons.rule_folder_outlined,
                    color: topologyComplete
                        ? Theme.of(context).colorScheme.primary
                        : Theme.of(context).colorScheme.tertiary,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      topologyComplete ? 'Topologia completa' : 'Copertura topologica',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${nodes.length}', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
                        const Text('Nodi'),
                      ],
                    ),
                  ),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('$associatedCount', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
                        const Text('Dispositivi associati'),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${unassigned.length}', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
                        const Text('Da associare'),
                      ],
                    ),
                  ),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${incompleteLinks.length}', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
                        const Text('Collegamenti da completare'),
                      ],
                    ),
                  ),
                ],
              ),
              if (!topologyComplete) ...[
                const SizedBox(height: 10),
                Text(
                  'Questi indicatori descrivono solo la completezza della configurazione. Non generano warning o criticità operative.',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: 12),
        OutlinedButton.icon(
          onPressed: () async {
            await widget.onEdit();
            await _load();
          },
          icon: const Icon(Icons.edit_outlined),
          label: const Text('MODIFICA TOPOLOGIA'),
        ),
        const SizedBox(height: 14),
        if (roots.isEmpty)
          const _SectionCard(child: Text('Nessun nodo topologico configurato.'))
        else
          ...roots.map((node) => _nodeTree(
                node,
                childrenByParent,
                portsByNode,
                passiveByNode,
                wifiByNode,
                <String>{},
                0,
              )),
        if (incompleteLinks.isNotEmpty) ...[
          const SizedBox(height: 8),
          Text('Collegamenti da completare', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          _SectionCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: incompleteLinks.map((link) {
                final parentId = link['from_node']?.toString() ?? '';
                final childId = link['to_node']?.toString() ?? '';
                final parentNode = nodeById[parentId];
                final childNode = nodeById[childId];
                final parentName = parentNode?['name']?.toString() ?? parentId;
                final childName = childNode?['name']?.toString() ?? childId;
                final isSentinelRoot = parentNode?['type']?.toString() == 'sentinel_host';
                return Padding(
                  padding: const EdgeInsets.symmetric(vertical: 7),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(Icons.link_off_outlined, size: 19, color: Theme.of(context).colorScheme.tertiary),
                      const SizedBox(width: 9),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('$parentName → $childName', style: const TextStyle(fontWeight: FontWeight.w600)),
                            Text(
                              isSentinelRoot
                                  ? 'Porta principale Sentinel non specificata'
                                  : 'Porta fisica a monte non specificata',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                );
              }).toList(),
            ),
          ),
        ],
        if (unassigned.isNotEmpty) ...[
          const SizedBox(height: 8),
          Text('Dispositivi senza dipendenza', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 4),
          Text('Tocca un dispositivo per aprire il suo profilo e completare l’associazione.', style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 8),
          _SectionCard(
            child: Column(
              children: unassigned.map((device) {
                final id = device['mac']?.toString() ?? device['id']?.toString() ?? '';
                return _deviceRow(id, 'Nessuna associazione topologica');
              }).toList(),
            ),
          ),
        ],
      ],
    );
  }
}

class _NetworkTopologyPage extends StatefulWidget {
  const _NetworkTopologyPage({
    required this.apiUrl,
    required this.apiKey,
  });

  final String apiUrl;
  final String apiKey;

  @override
  State<_NetworkTopologyPage> createState() =>
      _NetworkTopologyPageState();
}

class _NetworkTopologyPageState extends State<_NetworkTopologyPage> {
  bool loading = true;
  bool saving = false;
  String? errorMessage;
  int version = 1;
  List<Map<String, dynamic>> nodes = [];
  List<Map<String, dynamic>> links = [];
  List<Map<String, dynamic>> portAssignments = [];
  List<Map<String, dynamic>> wirelessAssignments = [];
  List<Map<String, dynamic>> passiveAssignments = [];
  List<Map<String, dynamic>> snmpProfiles = [];
  List<Map<String, dynamic>> registeredDevices = [];

  Map<String, String> get headers => {
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
        'Content-Type': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      loading = true;
      errorMessage = null;
    });
    try {
      final responses = await Future.wait([
        http.get(
          Uri.parse('${widget.apiUrl}/api/v1/network-topology'),
          headers: headers,
        ).timeout(const Duration(seconds: 15)),
        http.get(
          Uri.parse(
            '${widget.apiUrl}/api/v1/network-topology/snmp-profiles',
          ),
          headers: headers,
        ).timeout(const Duration(seconds: 15)),
        http.get(
          Uri.parse('${widget.apiUrl}/api/v1/devices'),
          headers: headers,
        ).timeout(const Duration(seconds: 15)),
      ]);

      if (responses[0].statusCode != 200) {
        throw Exception(
          'Topologia HTTP ${responses[0].statusCode}: '
          '${responses[0].body}',
        );
      }
      if (responses[1].statusCode != 200) {
        throw Exception(
          'Profili SNMP HTTP ${responses[1].statusCode}: '
          '${responses[1].body}',
        );
      }
      if (responses[2].statusCode != 200) {
        throw Exception(
          'Dispositivi HTTP ${responses[2].statusCode}: '
          '${responses[2].body}',
        );
      }

      final data =
          jsonDecode(responses[0].body) as Map<String, dynamic>;
      final loadedProfiles =
          (jsonDecode(responses[1].body) as List<dynamic>)
              .whereType<Map<String, dynamic>>()
              .toList();
      final loadedDevices =
          (jsonDecode(responses[2].body) as List<dynamic>)
              .whereType<Map<String, dynamic>>()
              .where((item) => item['registered'] == true)
              .map((item) => Map<String, dynamic>.from(item))
              .toList();
      if (!mounted) return;
      setState(() {
        version = (data['version'] as num?)?.toInt() ?? 1;
        nodes = (data['nodes'] as List<dynamic>? ?? [])
            .whereType<Map<String, dynamic>>()
            .map((item) => Map<String, dynamic>.from(item))
            .toList();
        links = (data['links'] as List<dynamic>? ?? [])
            .whereType<Map<String, dynamic>>()
            .map((item) => Map<String, dynamic>.from(item))
            .toList();
        snmpProfiles = loadedProfiles;
        registeredDevices = loadedDevices;
        portAssignments =
            (data['port_assignments'] as List<dynamic>? ?? [])
                .whereType<Map<String, dynamic>>()
                .map((item) => Map<String, dynamic>.from(item))
                .toList();
        wirelessAssignments =
            (data['wireless_assignments'] as List<dynamic>? ?? [])
                .whereType<Map<String, dynamic>>()
                .map((item) => Map<String, dynamic>.from(item))
                .toList();
        passiveAssignments =
            (data['passive_assignments'] as List<dynamic>? ?? [])
                .whereType<Map<String, dynamic>>()
                .map((item) => Map<String, dynamic>.from(item))
                .toList();
        loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        loading = false;
        errorMessage = error.toString();
      });
    }
  }

  Map<String, dynamic>? _linkTo(String nodeId) {
    for (final link in links) {
      if (link['enabled'] != false && link['to_node'] == nodeId) {
        return link;
      }
    }
    return null;
  }

  String? _parentOf(String nodeId) =>
      _linkTo(nodeId)?['from_node']?.toString();

  int? _parentPortOf(String nodeId) =>
      (_linkTo(nodeId)?['from_port'] as num?)?.toInt();

  Map<String, dynamic>? _nodeById(String? nodeId) {
    if (nodeId == null) return null;
    return nodes.cast<Map<String, dynamic>?>().firstWhere(
          (item) => item?['id']?.toString() == nodeId,
          orElse: () => null,
        );
  }

  Map<String, dynamic> _defaultPortAssignment(
    String nodeId,
    int port,
  ) {
    return {
      'node_id': nodeId,
      'port': port,
      'label': '',
      'device_id': null,
      'enabled': true,
      'role': 'access',
      'monitor_link': false,
      'alert_errors': false,
      'alert_discards': false,
      'error_threshold': 1,
      'discard_threshold': 1,
      'expected_up': false,
      'downstream_node_id': null,
      'upstream_node_id': null,
    };
  }

  Map<String, dynamic> _portAssignment(String nodeId, int port) {
    final existing = portAssignments.cast<Map<String, dynamic>?>().firstWhere(
          (item) =>
              item?['node_id']?.toString() == nodeId &&
              (item?['port'] as num?)?.toInt() == port,
          orElse: () => null,
        );
    return existing ?? _defaultPortAssignment(nodeId, port);
  }

  String _parentConnectionLabel(String nodeId) {
    final link = _linkTo(nodeId);
    if (link == null) return 'Nessun apparato a monte';
    final parentId = link['from_node']?.toString();
    final parentName = _nodeName(parentId);
    final port = (link['from_port'] as num?)?.toInt();
    if (port == null) return '$parentName · porta non specificata';
    final assignment = _portAssignment(parentId ?? '', port);
    final label = assignment['label']?.toString().trim() ?? '';
    return '$parentName · porta $port${label.isNotEmpty ? ' · $label' : ''}';
  }

  List<String> _childrenOf(String nodeId) {
    return links
        .where(
          (link) =>
              link['enabled'] != false &&
              link['from_node'] == nodeId,
        )
        .map((link) => link['to_node'].toString())
        .toList();
  }

  String _nodeName(String? nodeId) {
    if (nodeId == null) return 'Nessun apparato a monte';
    final node = nodes.cast<Map<String, dynamic>?>().firstWhere(
          (item) => item?['id'] == nodeId,
          orElse: () => null,
        );
    return node?['name']?.toString() ?? nodeId;
  }

  Future<void> _editNode([Map<String, dynamic>? original]) async {
    final isNew = original == null;
    final nameController = TextEditingController(
      text: original?['name']?.toString() ?? '',
    );
    final ipController = TextEditingController(
      text: original?['ip']?.toString() ?? '',
    );
    final modelController = TextEditingController(
      text: original?['model']?.toString() ?? '',
    );
    final locationController = TextEditingController(
      text: original?['location']?.toString() ?? '',
    );
    var type = original?['type']?.toString() ?? 'switch';
    var ports = (original?['ports'] as num?)?.toInt() ?? 8;
    var enabled = original?['enabled'] != false;
    var monitor = original?['monitor'] != false;
    var monitoringMode =
        original?['monitoring_mode']?.toString() ?? 'ping';
    var snmpProfile =
        original?['snmp_profile']?.toString() ?? 'generic_managed_switch';
    String? associatedDeviceId = original?['device_id']?.toString();
    String? parent = original == null ? null : _parentOf(original['id']);
    int? parentPort = original == null ? null : _parentPortOf(original['id']);
    final existingParentLink = original == null
        ? null
        : links
            .cast<Map<String, dynamic>?>()
            .firstWhere(
              (link) => link?['to_node']?.toString() == original['id']?.toString(),
              orElse: () => null,
            );
    int? childUpstreamPort =
        (existingParentLink?['to_port'] as num?)?.toInt();

    final saved = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          insetPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 24),
          title: Text(isNew ? 'Aggiungi apparato' : 'Modifica apparato'),
          content: SizedBox(
            width: 540,
            child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: nameController,
                  decoration: const InputDecoration(labelText: 'Nome'),
                ),
                TextField(
                  controller: ipController,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Indirizzo IP'),
                ),
                TextField(
                  controller: modelController,
                  decoration: const InputDecoration(labelText: 'Modello'),
                ),
                TextField(
                  controller: locationController,
                  decoration: const InputDecoration(labelText: 'Posizione'),
                ),
                const SizedBox(height: 12),
                DropdownButtonFormField<String>(
                  isExpanded: true,
                  initialValue: type,
                  decoration: const InputDecoration(
                    labelText: 'Tipo',
                    border: OutlineInputBorder(),
                  ),
                  items: const [
                    DropdownMenuItem(value: 'router', child: Text('Router', maxLines: 1, overflow: TextOverflow.ellipsis)),
                    DropdownMenuItem(value: 'switch', child: Text('Switch managed', maxLines: 1, overflow: TextOverflow.ellipsis)),
                    DropdownMenuItem(
                      value: 'unmanaged_switch',
                      child: Text('Switch unmanaged / segmento passivo', maxLines: 1, overflow: TextOverflow.ellipsis),
                    ),
                    DropdownMenuItem(
                      value: 'access_point',
                      child: Text('Access Point', maxLines: 1, overflow: TextOverflow.ellipsis),
                    ),
                    DropdownMenuItem(
                      value: 'sentinel_host',
                      child: Text('Host Sentinel / radice osservazione', maxLines: 1, overflow: TextOverflow.ellipsis),
                    ),
                  ],
                  onChanged: (value) {
                    if (value == null) return;
                    setDialogState(() {
                      type = value;
                      if (type == 'unmanaged_switch' || type == 'sentinel_host') {
                        ports = 0;
                        monitor = false;
                        monitoringMode = 'disabled';
                      }
                      if (!{'router', 'switch', 'access_point', 'sentinel_host'}.contains(type)) {
                        associatedDeviceId = null;
                      }
                      if (type == 'sentinel_host') {
                        parent = null;
                        parentPort = null;
                        childUpstreamPort = null;
                      }
                    });
                  },
                ),
                if ({'router', 'switch', 'access_point', 'sentinel_host'}.contains(type)) ...[
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    isExpanded: true,
                    initialValue: associatedDeviceId,
                    decoration: InputDecoration(
                      labelText: type == 'sentinel_host'
                          ? 'Dispositivo che ospita Sentinel'
                          : 'Dispositivo registrato associato',
                      border: const OutlineInputBorder(),
                    ),
                    items: registeredDevices
                        .where((device) {
                          final mac = device['mac']?.toString();
                          if (mac == null || mac.isEmpty) return false;
                          if (mac == associatedDeviceId) return true;
                          return !nodes.any((node) =>
                              node['id']?.toString() != original?['id']?.toString() &&
                              node['device_id']?.toString().toUpperCase() == mac.toUpperCase());
                        })
                        .map(
                          (device) => DropdownMenuItem<String>(
                            value: device['mac']?.toString(),
                            child: Text(
                              '${device['name'] ?? device['hostname'] ?? device['mac']}',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                        )
                        .toList(),
                    onChanged: (value) =>
                        setDialogState(() => associatedDeviceId = value),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    type == 'sentinel_host'
                        ? 'Questo nodo rappresenta il NAS/host su cui gira Network Sentinel. Non viene monitorato come un dispositivo ordinario: è la radice del percorso di osservazione.'
                        : 'Binding 1:1: il dispositivo registrato rappresenta questo stesso apparato infrastrutturale. Non viene creata una seconda dipendenza sulla porta.',
                  ),
                ],
                const SizedBox(height: 12),
                DropdownButtonFormField<String?>(
                  isExpanded: true,
                  initialValue: parent,
                  decoration: const InputDecoration(
                    labelText: 'Apparato a monte',
                    border: OutlineInputBorder(),
                  ),
                  items: [
                    const DropdownMenuItem<String?>(
                      value: null,
                      child: Text('Nessuno'),
                    ),
                    ...nodes
                        .where((node) => node['id'] != original?['id'])
                        .map(
                          (node) => DropdownMenuItem<String?>(
                            value: node['id'].toString(),
                            child: Text(node['name'].toString(), maxLines: 1, overflow: TextOverflow.ellipsis),
                          ),
                        ),
                  ],
                  onChanged: type == 'sentinel_host'
                      ? null
                      : (value) => setDialogState(() {
                            parent = value;
                            parentPort = null;
                            childUpstreamPort = null;
                          }),
                ),
                if (parent != null &&
                    _nodeById(parent)?['type']?.toString() != 'sentinel_host' &&
                    ((_nodeById(parent)?['ports'] as num?)?.toInt() ?? 0) > 0) ...[
                  const SizedBox(height: 12),
                  DropdownButtonFormField<int?>(
                    initialValue: parentPort,
                    isExpanded: true,
                    decoration: const InputDecoration(
                      labelText: 'Porta sull’apparato a monte',
                      border: OutlineInputBorder(),
                    ),
                    items: [
                      const DropdownMenuItem<int?>(
                        value: null,
                        child: Text('Non specificata'),
                      ),
                      ...List.generate(
                        ((_nodeById(parent)?['ports'] as num?)?.toInt() ?? 0),
                        (index) {
                          final port = index + 1;
                          final assignment = _portAssignment(parent!, port);
                          final label = assignment['label']?.toString().trim() ?? '';
                          final downstream = assignment['downstream_node_id']?.toString();
                          final device = assignment['device_id']?.toString();
                          final busy = (downstream != null && downstream.isNotEmpty && downstream != original?['id']?.toString()) ||
                              (device != null && device.isNotEmpty);
                          final suffix = label.isNotEmpty ? ' · $label' : '';
                          final state = busy ? ' · OCCUPATA' : '';
                          return DropdownMenuItem<int?>(
                            value: port,
                            child: Text(
                              '$port$suffix$state',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          );
                        },
                      ),
                    ],
                    onChanged: (value) =>
                        setDialogState(() => parentPort = value),
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Specificare la porta rende strutturale la dipendenza '
                    'e permette di correlare correttamente i guasti a valle.',
                  ),
                ],
                if (parent != null &&
                    _nodeById(parent)?['type']?.toString() == 'sentinel_host' &&
                    type != 'sentinel_host' &&
                    ports > 0) ...[
                  const SizedBox(height: 12),
                  DropdownButtonFormField<int?>(
                    initialValue: childUpstreamPort,
                    isExpanded: true,
                    decoration: const InputDecoration(
                      labelText: 'Porta principale Sentinel su questo apparato',
                      border: OutlineInputBorder(),
                    ),
                    items: [
                      const DropdownMenuItem<int?>(
                        value: null,
                        child: Text('Seleziona porta'),
                      ),
                      ...List.generate(
                        ports,
                        (index) {
                          final port = index + 1;
                          final assignment = _portAssignment(
                            original?['id']?.toString() ?? '',
                            port,
                          );
                          final label = assignment['label']?.toString().trim() ?? '';
                          return DropdownMenuItem<int?>(
                            value: port,
                            child: Text(
                              '$port${label.isNotEmpty ? ' · $label' : ''}',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          );
                        },
                      ),
                    ],
                    onChanged: (value) =>
                        setDialogState(() => childUpstreamPort = value),
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'È la porta dello switch direttamente collegata all’Host Sentinel. '
                    'Da questa porta parte la topologia a cascata vista dal software.',
                  ),
                ],
                const SizedBox(height: 12),
                DropdownButtonFormField<int>(
                  initialValue: ports,
                  decoration: const InputDecoration(
                    labelText: 'Numero porte',
                    border: OutlineInputBorder(),
                  ),
                  items: [0, 4, 5, 8, 16, 24, 48]
                      .map(
                        (value) => DropdownMenuItem(
                          value: value,
                          child: Text(value == 0 ? 'Non applicabile' : '$value'),
                        ),
                      )
                      .toList(),
                  onChanged: (type == 'unmanaged_switch' || type == 'sentinel_host')
                      ? null
                      : (value) {
                          if (value != null) setDialogState(() => ports = value);
                        },
                ),
                DropdownButtonFormField<String>(
                  isExpanded: true,
                  initialValue: monitoringMode,
                  decoration: const InputDecoration(
                    labelText: 'Modalità monitoraggio',
                    border: OutlineInputBorder(),
                  ),
                  items: const [
                    DropdownMenuItem(
                      value: 'disabled',
                      child: Text('Disattivato'),
                    ),
                    DropdownMenuItem(
                      value: 'ping',
                      child: Text('Solo ping'),
                    ),
                    DropdownMenuItem(
                      value: 'snmp',
                      child: Text('Ping + SNMP'),
                    ),
                  ],
                  onChanged: (type == 'unmanaged_switch' || type == 'sentinel_host')
                      ? null
                      : (value) {
                          if (value != null) {
                            setDialogState(() => monitoringMode = value);
                          }
                        },
                ),
                if (monitoringMode == 'snmp') ...[
                  const SizedBox(height: 12),
                  DropdownButtonFormField<String>(
                    isExpanded: true,
                    initialValue: snmpProfile,
                    decoration: const InputDecoration(
                      labelText: 'Profilo SNMP',
                      border: OutlineInputBorder(),
                    ),
                    items: snmpProfiles
                        .map(
                          (profile) => DropdownMenuItem(
                            value: profile['id'].toString(),
                            child: Text(
                              '${profile['name']}'
                              '${profile['verified'] == true ? ' · verificato' : ''}',
                            ),
                          ),
                        )
                        .toList(),
                    onChanged: (value) {
                      if (value != null) {
                        setDialogState(() => snmpProfile = value);
                      }
                    },
                  ),
                  const SizedBox(height: 8),
                  Builder(
                    builder: (context) {
                      final selected = snmpProfiles
                          .cast<Map<String, dynamic>?>()
                          .firstWhere(
                            (item) => item?['id'] == snmpProfile,
                            orElse: () => null,
                          );
                      final verified = selected?['verified'] == true;
                      return Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          border: Border.all(
                            color: Theme.of(context)
                                .colorScheme
                                .outlineVariant,
                          ),
                          borderRadius: BorderRadius.circular(10),
                        ),
                        child: Text(
                          verified
                              ? 'Profilo verificato. Le statistiche '
                                  'SNMP dello SwitchPrincipale sono già '
                                  'raccolte dal NAS.'
                              : 'Profilo generico. Verranno utilizzate '
                                  'solo le informazioni standard '
                                  'realmente disponibili sullo switch.',
                        ),
                      );
                    },
                  ),
                ],
                const SizedBox(height: 12),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Apparato attivo'),
                  value: enabled,
                  onChanged: (value) =>
                      setDialogState(() => enabled = value),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Monitoraggio attivo'),
                  value: monitor,
                  onChanged: enabled && type != 'unmanaged_switch' && type != 'sentinel_host'
                      ? (value) => setDialogState(() => monitor = value)
                      : null,
                ),
              ],
            ),
          ),
          ),
          actions: [
            if (!isNew)
              TextButton.icon(
                onPressed: () {
                  Navigator.pop(dialogContext, false);
                  _deleteNode(original);
                },
                icon: const Icon(Icons.delete_outline),
                label: const Text('ELIMINA'),
              ),
            TextButton(
              onPressed: () => Navigator.pop(dialogContext, false),
              child: const Text('ANNULLA'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialogContext, true),
              child: const Text('CONFERMA'),
            ),
          ],
        ),
      ),
    );

    if (saved != true) return;
    final name = nameController.text.trim();
    final ip = ipController.text.trim();
    if (name.isEmpty) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Inserisci il nome dell’apparato')),
        );
      }
      return;
    }

    final id = original?['id']?.toString() ??
        '${type}-${DateTime.now().millisecondsSinceEpoch}';

    if (type == 'sentinel_host' && (associatedDeviceId == null || associatedDeviceId!.isEmpty)) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Seleziona il dispositivo che ospita Network Sentinel')),
        );
      }
      return;
    }

    if (parent != null &&
        _nodeById(parent)?['type']?.toString() == 'sentinel_host' &&
        childUpstreamPort == null) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Seleziona la porta principale Sentinel su questo apparato')),
        );
      }
      return;
    }

    if (parent != null && parentPort != null) {
      final assignment = _portAssignment(parent!, parentPort!);
      final downstream = assignment['downstream_node_id']?.toString();
      final device = assignment['device_id']?.toString();
      final occupiedByOtherNode = downstream != null &&
          downstream.isNotEmpty &&
          downstream != id;
      final occupiedByDevice = device != null && device.isNotEmpty;
      if (occupiedByOtherNode || occupiedByDevice) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            SnackBar(
              content: Text(
                occupiedByDevice
                    ? 'La porta $parentPort è già assegnata direttamente a un dispositivo. '
                        'Rimuovi o sposta prima quella dipendenza.'
                    : 'La porta $parentPort è già usata da un altro apparato a valle.',
              ),
            ),
          );
        }
        return;
      }
    }

    final updated = {
      'id': id,
      'name': name,
      'type': type,
      'device_id': {'router', 'switch', 'access_point', 'sentinel_host'}.contains(type) ? associatedDeviceId : null,
      'ip': ip,
      'model': modelController.text.trim(),
      'location': locationController.text.trim(),
      'enabled': enabled,
      'monitor': (type == 'unmanaged_switch' || type == 'sentinel_host') ? false : monitor,
      'monitoring_mode': (type == 'unmanaged_switch' || type == 'sentinel_host') ? 'disabled' : monitoringMode,
      'snmp_profile': snmpProfile,
      'snmp_source': original?['snmp_source']?.toString() ?? '',
      'snmp_status': original?['snmp_status']?.toString() ??
          (snmpProfile == 'dlink_dgs1100_08pv2_a1'
              ? 'verified'
              : 'not_verified'),
      'capabilities': original?['capabilities'] ?? [],
      'vendor': original?['vendor']?.toString() ?? '',
      'ports': (type == 'unmanaged_switch' || type == 'sentinel_host') ? 0 : ports,
      'notes': original?['notes']?.toString() ?? '',
    };

    setState(() {
      if (isNew) {
        nodes.add(updated);
      } else {
        final index = nodes.indexWhere((node) => node['id'] == id);
        nodes[index] = updated;
      }

      for (final assignment in portAssignments) {
        if (assignment['downstream_node_id']?.toString() == id) {
          assignment['downstream_node_id'] = null;
        }
        if (assignment['upstream_node_id']?.toString() == id) {
          assignment['upstream_node_id'] = null;
        }
      }

      if ({'router', 'switch', 'access_point', 'sentinel_host'}.contains(type) && associatedDeviceId != null) {
        for (final assignment in portAssignments) {
          if (assignment['device_id']?.toString().toUpperCase() ==
              associatedDeviceId!.toUpperCase()) {
            assignment['device_id'] = null;
          }
        }
        wirelessAssignments.removeWhere(
          (item) => item['device_id']?.toString().toUpperCase() ==
              associatedDeviceId!.toUpperCase(),
        );
        passiveAssignments.removeWhere(
          (item) => item['device_id']?.toString().toUpperCase() ==
              associatedDeviceId!.toUpperCase(),
        );
      }

      links.removeWhere((link) => link['to_node'] == id);
      if (parent != null) {
        final parentIsSentinel =
            _nodeById(parent)?['type']?.toString() == 'sentinel_host';
        links.add({
          'id': 'link-$parent-$id',
          'from_node': parent,
          'from_port': parentIsSentinel ? null : parentPort,
          'to_node': id,
          'to_port': parentIsSentinel ? childUpstreamPort : null,
          'enabled': true,
        });

        if (parentIsSentinel && childUpstreamPort != null) {
          for (final assignment in portAssignments) {
            if (assignment['node_id']?.toString() == id) {
              assignment['upstream_node_id'] = null;
            }
          }
          final index = portAssignments.indexWhere(
            (item) =>
                item['node_id']?.toString() == id &&
                (item['port'] as num?)?.toInt() == childUpstreamPort,
          );
          final assignment = index >= 0
              ? Map<String, dynamic>.from(portAssignments[index])
              : _defaultPortAssignment(id, childUpstreamPort!);
          assignment['device_id'] = null;
          assignment['downstream_node_id'] = null;
          assignment['upstream_node_id'] = parent;
          assignment['role'] = 'uplink';
          if (index >= 0) {
            portAssignments[index] = assignment;
          } else {
            portAssignments.add(assignment);
          }
        } else if (parentPort != null) {
          final index = portAssignments.indexWhere(
            (item) =>
                item['node_id']?.toString() == parent &&
                (item['port'] as num?)?.toInt() == parentPort,
          );
          final assignment = index >= 0
              ? Map<String, dynamic>.from(portAssignments[index])
              : _defaultPortAssignment(parent!, parentPort!);
          assignment['downstream_node_id'] = id;
          if (index >= 0) {
            portAssignments[index] = assignment;
          } else {
            portAssignments.add(assignment);
          }
        }
      }
    });
  }

  Future<void> _editPorts(Map<String, dynamic> node) async {
    final nodeId = node['id'].toString();
    final count = (node['ports'] as num?)?.toInt() ?? 0;

    if (count <= 0) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Questo apparato non ha porte configurate'),
        ),
      );
      return;
    }

    final local = <int, Map<String, dynamic>>{};
    for (var port = 1; port <= count; port++) {
      final existing = portAssignments.cast<Map<String, dynamic>?>().firstWhere(
            (item) =>
                item?['node_id'] == nodeId &&
                item?['port'] == port,
            orElse: () => null,
          );
      local[port] = {
        ..._defaultPortAssignment(nodeId, port),
        if (existing != null) ...Map<String, dynamic>.from(existing),
        'node_id': nodeId,
        'port': port,
        'label': existing?['label']?.toString() ?? '',
      };
    }

    final saved = await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: Text('Porte ${node['name']}'),
            content: SizedBox(
              width: double.maxFinite,
              height: 480,
              child: ListView.builder(
                itemCount: count,
                itemBuilder: (context, index) {
                  final port = index + 1;
                  final controller = TextEditingController(
                    text: local[port]!['label'].toString(),
                  );
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 10),
                    child: TextField(
                      controller: controller,
                      decoration: InputDecoration(
                        labelText: 'Porta $port',
                        border: const OutlineInputBorder(),
                      ),
                      onChanged: (value) {
                        local[port]!['label'] = value.trim();
                      },
                    ),
                  );
                },
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('ANNULLA'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: const Text('CONFERMA'),
              ),
            ],
          ),
        ) ??
        false;

    if (!saved) return;

    setState(() {
      portAssignments.removeWhere(
        (item) => item['node_id'] == nodeId,
      );
      portAssignments.addAll(local.values);
    });
  }

  Future<void> _deleteNode(Map<String, dynamic> node) async {
    final nodeId = node['id']?.toString() ?? '';
    final nodeName = node['name']?.toString() ?? nodeId;
    final children = _childrenOf(nodeId);

    if (children.isNotEmpty) {
      final childNames = children.map(_nodeName).join(', ');
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Impossibile eliminare'),
          content: Text(
            '$nodeName ha apparati collegati a valle: $childNames.\n\n'
            'Prima sposta o elimina gli apparati a valle.',
          ),
          actions: [
            FilledButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('OK'),
            ),
          ],
        ),
      );
      return;
    }

    final confirmed = await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: const Text('Eliminare apparato?'),
            content: Text(
              'Vuoi eliminare $nodeName dalla topologia?\n\n'
              'La modifica diventerà effettiva solo dopo '
              'SALVA TOPOLOGIA.',
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('ANNULLA'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: const Text('ELIMINA'),
              ),
            ],
          ),
        ) ??
        false;

    if (!confirmed) return;

    setState(() {
      nodes.removeWhere((item) => item['id'] == nodeId);
      links.removeWhere(
        (link) =>
            link['from_node'] == nodeId ||
            link['to_node'] == nodeId,
      );
      portAssignments.removeWhere(
        (assignment) => assignment['node_id'] == nodeId,
      );
      for (final assignment in portAssignments) {
        if (assignment['downstream_node_id']?.toString() == nodeId) {
          assignment['downstream_node_id'] = null;
        }
      }
      wirelessAssignments.removeWhere(
        (assignment) => assignment['parent_node_id']?.toString() == nodeId,
      );
      passiveAssignments.removeWhere(
        (assignment) => assignment['parent_node_id']?.toString() == nodeId,
      );
    });
  }

  Future<void> _save() async {
    final authorized = await SentinelSensitiveAction.confirm(
      context,
      reason: 'Conferma la modifica della topologia di rete',
    );
    if (!authorized) return;

    setState(() {
      saving = true;
      errorMessage = null;
    });

    try {
      final response = await http.put(
        Uri.parse('${widget.apiUrl}/api/v1/network-topology'),
        headers: headers,
        body: jsonEncode({
          'version': version,
          'nodes': nodes,
          'links': links,
          'port_assignments': portAssignments,
          'wireless_assignments': wirelessAssignments,
          'passive_assignments': passiveAssignments,
        }),
      ).timeout(const Duration(seconds: 20));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }
      if (!mounted) return;
      setState(() => saving = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Topologia di rete salvata')),
      );
      await _load();
    } catch (error) {
      if (!mounted) return;
      setState(() {
        saving = false;
        errorMessage = error.toString();
      });
    }
  }

  Widget _nodeCard(Map<String, dynamic> node, int depth) {
    final nodeId = node['id'].toString();
    final children = _childrenOf(nodeId);
    return Padding(
      padding: EdgeInsets.only(left: depth * 18.0, bottom: 10),
      child: Column(
        children: [
          Card(
            child: ListTile(
              leading: Icon(
                node['type'] == 'router'
                    ? Icons.router_outlined
                    : node['type'] == 'access_point'
                        ? Icons.wifi_tethering_outlined
                        : node['type'] == 'unmanaged_switch'
                            ? Icons.device_hub_outlined
                            : Icons.hub_outlined,
              ),
              title: Text(
                node['name'].toString(),
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
              subtitle: Text(
                '${node['ip'] ?? '-'}'
                '${(node['model']?.toString() ?? '').isNotEmpty ? ' · ${node['model']}' : ''}\n'
                '${_parentConnectionLabel(nodeId)} → ${node['name']}',
              ),
              isThreeLine: true,
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if ((node['ports'] as num?)?.toInt() != 0)
                    IconButton(
                      tooltip: 'Configura porte',
                      icon: const Icon(Icons.settings_input_component),
                      onPressed: () => _editPorts(node),
                    ),
                  IconButton(
                    tooltip: 'Modifica apparato',
                    icon: const Icon(Icons.edit_outlined),
                    onPressed: () => _editNode(node),
                  ),
                ],
              ),
            ),
          ),
          ...children.map((childId) {
            final child = nodes.firstWhere(
              (item) => item['id'] == childId,
            );
            return _nodeCard(child, depth + 1);
          }),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final childIds = links
        .where((link) => link['enabled'] != false)
        .map((link) => link['to_node'].toString())
        .toSet();
    final roots = nodes
        .where((node) => !childIds.contains(node['id'].toString()))
        .toList();
    final incompleteStructuralLinks = links.where((link) {
      if (link['enabled'] == false || link['from_port'] != null) return false;
      final parentNode = _nodeById(link['from_node']?.toString());
      return ((parentNode?['ports'] as num?)?.toInt() ?? 0) > 0;
    }).length;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Topologia di rete'),
        actions: [
          IconButton(
            tooltip: 'Aggiungi apparato',
            onPressed: loading ? null : () => _editNode(),
            icon: const Icon(Icons.add),
          ),
          IconButton(
            tooltip: 'Aggiorna',
            onPressed: loading ? null : _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 110),
              children: [
                Text(
                  'Architettura configurata',
                  style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                ),
                const SizedBox(height: 6),
                Text(
                  'Versione $version · Gli apparati a valle dipendono '
                  'automaticamente da quelli a monte.',
                ),
                if (incompleteStructuralLinks > 0) ...[
                  const SizedBox(height: 12),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Icon(
                            Icons.account_tree_outlined,
                            color: Theme.of(context).colorScheme.tertiary,
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              '$incompleteStructuralLinks collegament${incompleteStructuralLinks == 1 ? 'o' : 'i'} '
                              'a valle senza porta a monte specificata. '
                              'La gerarchia è valida, ma la correlazione di un guasto '
                              'di porta diventa completa solo indicando la porta fisica.',
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
                if (errorMessage != null) ...[
                  const SizedBox(height: 12),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Text(errorMessage!),
                    ),
                  ),
                ],
                const SizedBox(height: 14),
                ...roots.map((node) => _nodeCard(node, 0)),
                const SizedBox(height: 8),
                const Card(
                  child: Padding(
                    padding: EdgeInsets.all(16),
                    child: Text(
                      'Sono disponibili un profilo verificato per '
                      'il D-Link DGS-1100-08PV2 A1 e un profilo '
                      'generico per gli switch managed. Il profilo '
                      'generico mostra solo le informazioni standard '
                      'realmente disponibili. I modelli non compatibili '
                      'vengono segnalati senza simulare dati mancanti.',
                    ),
                  ),
                ),
                const SizedBox(height: 10),
                const Card(
                  child: Padding(
                    padding: EdgeInsets.all(16),
                    child: Text(
                      'Se un apparato a monte non è raggiungibile, '
                      'Network Sentinel sospende gli allarmi autonomi '
                      'degli apparati collegati a valle. Quando il monte '
                      'torna operativo, i dispositivi a valle vengono '
                      'controllati nuovamente.',
                    ),
                  ),
                ),
              ],
            ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(16, 8, 16, 12),
        child: FilledButton.icon(
          onPressed: loading || saving ? null : _save,
          icon: saving
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.save_outlined),
          label: const Padding(
            padding: EdgeInsets.symmetric(vertical: 13),
            child: Text('SALVA TOPOLOGIA'),
          ),
        ),
      ),
    );
  }
}



class _GeneralServicesPage extends StatefulWidget {
  const _GeneralServicesPage({
    required this.apiUrl,
    required this.apiKey,
  });

  final String apiUrl;
  final String apiKey;

  @override
  State<_GeneralServicesPage> createState() =>
      _GeneralServicesPageState();
}

class _GeneralServicesPageState extends State<_GeneralServicesPage> {
  bool loading = true;
  String? errorMessage;
  List<Map<String, dynamic>> services = [];

  Map<String, String> get headers => {
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
        'Content-Type': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      loading = true;
      errorMessage = null;
    });

    try {
      final response = await http.get(
        Uri.parse(
          '${widget.apiUrl}/api/v1/kuma/general-services',
        ),
        headers: headers,
      ).timeout(const Duration(seconds: 15));

      if (response.statusCode != 200) {
        throw Exception(
          'HTTP ${response.statusCode}: ${response.body}',
        );
      }

      final data =
          jsonDecode(response.body) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        services = (data['services'] as List<dynamic>? ?? [])
            .whereType<Map<String, dynamic>>()
            .toList();
        loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        loading = false;
        errorMessage = error.toString();
      });
    }
  }

  Future<void> _changeService(
    Map<String, dynamic> service, {
    bool? active,
    bool? alertsEnabled,
  }) async {
    final authorized = await SentinelSensitiveAction.confirm(
      context,
      reason: 'Conferma la modifica del servizio generale',
    );
    if (!authorized) return;

    final response = await http.put(
      Uri.parse(
        '${widget.apiUrl}/api/v1/kuma/monitors/${service['id']}',
      ),
      headers: headers,
      body: jsonEncode({
        if (active != null) 'active': active,
        if (alertsEnabled != null)
          'alerts_enabled': alertsEnabled,
      }),
    ).timeout(const Duration(seconds: 25));

    if (response.statusCode != 200) {
      throw Exception(
        'HTTP ${response.statusCode}: ${response.body}',
      );
    }

    await Future<void>.delayed(const Duration(seconds: 2));
    await _load();
  }

  Future<void> _finalizeKumaIntegration() async {
    final previewResponse = await http.get(
      Uri.parse(
        '${widget.apiUrl}/api/v1/kuma/finalize-preview',
      ),
      headers: headers,
    ).timeout(const Duration(seconds: 20));

    if (previewResponse.statusCode != 200) {
      throw Exception(
        'HTTP ${previewResponse.statusCode}: '
        '${previewResponse.body}',
      );
    }

    final preview =
        jsonDecode(previewResponse.body) as Map<String, dynamic>;
    final pings =
        (preview['ping_monitors'] as List<dynamic>? ?? []);
    final notifications =
        (preview['notifications'] as List<dynamic>? ?? []);
    final assigned = (preview[
            'monitors_with_native_notifications'] as List<dynamic>? ??
        []);

    final confirmed = await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: const Text('Finalizzare integrazione Kuma?'),
            content: Text(
              'Verranno eliminati:\n'
              '• ${pings.length} monitor ping ridondanti\n'
              '• ${notifications.length} configurazioni di notifica '
              'native\n\n'
              'Le notifiche saranno scollegate da '
              '${assigned.length} monitor.\n\n'
              'Web, RTSP, TCP e DNS resteranno attivi e saranno '
              'notificati soltanto da Network Sentinel.',
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('ANNULLA'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: const Text('CONFERMA'),
              ),
            ],
          ),
        ) ??
        false;

    if (!confirmed) return;

    final authorized = await SentinelSensitiveAction.confirm(
      context,
      reason: 'Conferma la finalizzazione di Uptime Kuma',
    );
    if (!authorized) return;

    final response = await http.put(
      Uri.parse('${widget.apiUrl}/api/v1/kuma/finalize'),
      headers: headers,
      body: '{}',
    ).timeout(const Duration(seconds: 60));

    if (response.statusCode != 200) {
      throw Exception(
        'HTTP ${response.statusCode}: ${response.body}',
      );
    }

    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text(
          'Kuma finalizzato: ping e notifiche native rimossi',
        ),
      ),
    );
    await Future<void>.delayed(const Duration(seconds: 2));
    await _load();
  }

  String _typeLabel(String value) {
    return switch (value) {
      'web' => 'Web',
      'rtsp' => 'RTSP',
      'dns' => 'DNS',
      'tcp' => 'Porta TCP',
      _ => value.toUpperCase(),
    };
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Servizi generali'),
        actions: [
          IconButton(
            tooltip: 'Aggiorna',
            onPressed: loading ? null : _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: loading ? null : _finalizeKumaIntegration,
        icon: const Icon(Icons.verified_user_outlined),
        label: const Text('FINALIZZA KUMA'),
      ),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : errorMessage != null
              ? Center(child: Text(errorMessage!))
              : services.isEmpty
                  ? const Center(
                      child: Text(
                        'Nessun servizio generale configurato.',
                      ),
                    )
                  : ListView.builder(
                      padding: const EdgeInsets.all(16),
                      itemCount: services.length,
                      itemBuilder: (context, index) {
                        final service = services[index];
                        final active = service['active'] == true;
                        final alerts =
                            service['alerts_enabled'] != false;
                        final status =
                            service['status']?.toString() ?? 'unknown';
                        final good = status == 'up';

                        return Card(
                          margin: const EdgeInsets.only(bottom: 12),
                          child: Padding(
                            padding: const EdgeInsets.all(12),
                            child: Column(
                              children: [
                                ListTile(
                                  contentPadding: EdgeInsets.zero,
                                  leading: Icon(
                                    !active
                                        ? Icons.pause_circle_outline
                                        : good
                                            ? Icons.check_circle_outline
                                            : Icons.error_outline,
                                    color: !active
                                        ? Colors.orangeAccent
                                        : good
                                            ? Colors.greenAccent
                                            : Colors.redAccent,
                                  ),
                                  title: Text(
                                    service['name']?.toString() ??
                                        'Servizio',
                                  ),
                                  subtitle: Text(
                                    _typeLabel(
                                      service['type']?.toString() ??
                                          'servizio',
                                    ),
                                  ),
                                  trailing: Text(
                                    !active
                                        ? 'IN PAUSA'
                                        : good
                                            ? 'OPERATIVO'
                                            : 'NON OPERATIVO',
                                    style: TextStyle(
                                      fontWeight: FontWeight.w700,
                                      color: !active
                                          ? Colors.orangeAccent
                                          : good
                                              ? Colors.greenAccent
                                              : Colors.redAccent,
                                    ),
                                  ),
                                ),
                                SwitchListTile(
                                  contentPadding: EdgeInsets.zero,
                                  title: const Text('Controllo attivo'),
                                  value: active,
                                  onChanged: (value) =>
                                      _changeService(
                                    service,
                                    active: value,
                                  ),
                                ),
                                SwitchListTile(
                                  contentPadding: EdgeInsets.zero,
                                  title: const Text('Genera allarmi'),
                                  subtitle: const Text(
                                    'Categoria Servizi nel Centro '
                                    'notifiche',
                                  ),
                                  value: alerts,
                                  onChanged: active
                                      ? (value) => _changeService(
                                            service,
                                            alertsEnabled: value,
                                          )
                                      : null,
                                ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
    );
  }
}


class _FritzTrafficPoint {
  const _FritzTrafficPoint({
    required this.downloadBps,
    required this.uploadBps,
  });

  final double? downloadBps;
  final double? uploadBps;

  factory _FritzTrafficPoint.fromJson(Map<String, dynamic> json) {
    double? number(dynamic value) {
      if (value is num) return value.toDouble();
      return double.tryParse(value?.toString() ?? '');
    }

    return _FritzTrafficPoint(
      downloadBps: number(json['download_bps']),
      uploadBps: number(json['upload_bps']),
    );
  }
}

class _FritzWlanBand {
  const _FritzWlanBand({
    required this.band,
    required this.associations,
    required this.radioUp,
    required this.channel,
  });

  final String band;
  final int associations;
  final bool radioUp;
  final int channel;

  factory _FritzWlanBand.fromJson(Map<String, dynamic> json) {
    int integer(dynamic value) {
      if (value is num) return value.round();
      return int.tryParse(value?.toString() ?? '') ?? 0;
    }

    return _FritzWlanBand(
      band: json['frequency_band']?.toString() ?? 'Wi-Fi',
      associations: integer(json['associations']),
      radioUp: integer(json['radio_up']) == 1,
      channel: integer(json['channel']),
    );
  }
}

class _FritzNetworkSection extends StatelessWidget {
  const _FritzNetworkSection({
    required this.current,
    required this.points,
    required this.wlans,
  });

  final Map<String, dynamic> current;
  final List<_FritzTrafficPoint> points;
  final List<_FritzWlanBand> wlans;

  String _uptime(dynamic value) {
    final seconds = value is num
        ? value.toInt()
        : int.tryParse(value?.toString() ?? '') ?? 0;

    final duration = Duration(seconds: seconds);
    final days = duration.inDays;
    final hours = duration.inHours.remainder(24);
    final minutes = duration.inMinutes.remainder(60);

    if (days > 0) return '${days}g ${hours}h';
    if (hours > 0) return '${hours}h ${minutes}m';
    return '${minutes}m';
  }

  String _bytes(dynamic value) {
    final bytes = value is num
        ? value.toDouble()
        : double.tryParse(value?.toString() ?? '') ?? 0;

    const gib = 1073741824.0;
    return '${(bytes / gib).toStringAsFixed(1)} GiB';
  }

  @override
  Widget build(BuildContext context) {
    final connected =
        (current['internet_connected'] as num?)?.round() == 1;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'FRITZ!Box e Internet',
          style: Theme.of(context).textTheme.titleLarge,
        ),
        const SizedBox(height: 10),
        _DualTrafficChartCard(points: points),
        const SizedBox(height: 12),
        if (wlans.isNotEmpty)
          _SectionCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Wi-Fi',
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 10),
                ...wlans.map(
                  (wlan) => ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: Icon(
                      wlan.radioUp
                          ? Icons.wifi
                          : Icons.wifi_off,
                    ),
                    title: Text(wlan.band),
                    subtitle: Text(
                      'Canale ${wlan.channel} · '
                      '${wlan.associations} dispositivi associati',
                    ),
                    trailing: Text(
                      wlan.radioUp ? 'ATTIVA' : 'SPENTA',
                      style: TextStyle(
                        fontWeight: FontWeight.w700,
                        color: wlan.radioUp
                            ? Colors.greenAccent
                            : Colors.redAccent,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

class _DualTrafficChartCard extends StatelessWidget {
  const _DualTrafficChartCard({required this.points});

  final List<_FritzTrafficPoint> points;

  @override
  Widget build(BuildContext context) {
    final download = points
        .map((item) => item.downloadBps == null
            ? null
            : item.downloadBps! / 1000000.0)
        .toList();
    final upload = points
        .map((item) => item.uploadBps == null
            ? null
            : item.uploadBps! / 1000000.0)
        .toList();

    double latest(List<double?> values) {
      final valid = values.whereType<double>().toList();
      return valid.isEmpty ? 0 : valid.last;
    }

    return _SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Traffico Internet',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 6),
          Text(
            'Download ${latest(download).toStringAsFixed(1)} Mbps · '
            'Upload ${latest(upload).toStringAsFixed(1)} Mbps',
          ),
          const SizedBox(height: 14),
          SizedBox(
            height: 170,
            width: double.infinity,
            child: CustomPaint(
              painter: _DualLineChartPainter(
                first: download,
                second: upload,
                firstColor: Theme.of(context).colorScheme.primary,
                secondColor: Theme.of(context).colorScheme.secondary,
                gridColor: Theme.of(context).dividerColor,
              ),
            ),
          ),
          const SizedBox(height: 8),
          const Row(
            children: [
              Expanded(child: Text('Download')),
              Text('Upload'),
            ],
          ),
        ],
      ),
    );
  }
}

class _DualLineChartPainter extends CustomPainter {
  const _DualLineChartPainter({
    required this.first,
    required this.second,
    required this.firstColor,
    required this.secondColor,
    required this.gridColor,
    this.valueFormatter,
    this.xAxisLabels,
    this.niceScale = false,
  });

  final List<double?> first;
  final List<double?> second;
  final Color firstColor;
  final Color secondColor;
  final Color gridColor;
  final String Function(double)? valueFormatter;
  final List<String>? xAxisLabels;
  final bool niceScale;

  @override
  void paint(Canvas canvas, Size size) {
    final all = [
      ...first.whereType<double>(),
      ...second.whereType<double>(),
    ];

    if (all.length < 2) return;

    var minimum = 0.0;
    var maximum = all.reduce((a, b) => a > b ? a : b);

    if (maximum < 1.0) {
      maximum = 1.0;
    } else if (niceScale) {
      final exponent = (math.log(maximum) / math.ln10).floor();
      final magnitude = math.pow(10.0, exponent).toDouble();
      final normalized = maximum / magnitude;
      final niceNormalized = normalized <= 1
          ? 1.0
          : normalized <= 2
              ? 2.0
              : normalized <= 5
                  ? 5.0
                  : 10.0;
      maximum = niceNormalized * magnitude;
    } else {
      final step = maximum <= 10
          ? 1.0
          : maximum <= 50
              ? 5.0
              : 10.0;
      maximum = (maximum / step).ceil() * step;
    }

    const leftPadding = 82.0;
    const rightPadding = 6.0;
    const topPadding = 4.0;
    final bottomPadding = xAxisLabels == null ? 4.0 : 24.0;

    final chartWidth = size.width - leftPadding - rightPadding;
    final chartHeight = size.height - topPadding - bottomPadding;

    final gridPaint = Paint()
      ..color = gridColor.withValues(alpha: 0.35)
      ..strokeWidth = 1;

    String formatAxis(double value) {
      if (valueFormatter != null) return valueFormatter!(value);
      if (value == 0) return '0';
      if (value < 10) return '${value.toStringAsFixed(1)} Mbps';
      return '${value.toStringAsFixed(0)} Mbps';
    }

    for (var index = 0; index <= 3; index++) {
      final ratio = index / 3;
      final y = topPadding + chartHeight * ratio;
      final value = maximum * (1 - ratio);

      canvas.drawLine(
        Offset(leftPadding, y),
        Offset(size.width - rightPadding, y),
        gridPaint,
      );

      final textPainter = TextPainter(
        text: TextSpan(
          text: formatAxis(value),
          style: TextStyle(
            color: gridColor.withValues(alpha: 0.9),
            fontSize: 11,
          ),
        ),
        textDirection: TextDirection.ltr,
        textAlign: TextAlign.right,
      )..layout(maxWidth: leftPadding - 8);

      textPainter.paint(
        canvas,
        Offset(
          leftPadding - textPainter.width - 8,
          y - textPainter.height / 2,
        ),
      );
    }

    void drawSeries(List<double?> values, Color color) {
      if (values.length < 2) return;

      final path = Path();
      var started = false;

      for (var index = 0; index < values.length; index++) {
        final value = values[index];
        if (value == null) {
          started = false;
          continue;
        }

        final x = leftPadding +
            chartWidth * index / (values.length - 1);
        final normalized = (value - minimum) / (maximum - minimum);
        final y = topPadding + chartHeight - (normalized * chartHeight);

        if (!started) {
          path.moveTo(x, y);
          started = true;
        } else {
          path.lineTo(x, y);
        }
      }

      canvas.drawPath(
        path,
        Paint()
          ..color = color
          ..strokeWidth = 3
          ..style = PaintingStyle.stroke
          ..strokeCap = StrokeCap.round
          ..strokeJoin = StrokeJoin.round,
      );
    }

    drawSeries(first, firstColor);
    drawSeries(second, secondColor);

    final labels = xAxisLabels;
    if (labels != null && labels.isNotEmpty) {
      for (var index = 0; index < labels.length; index++) {
        final ratio = labels.length == 1 ? 0.0 : index / (labels.length - 1);
        final textPainter = TextPainter(
          text: TextSpan(
            text: labels[index],
            style: TextStyle(
              color: gridColor.withValues(alpha: 0.9),
              fontSize: 10,
            ),
          ),
          textDirection: TextDirection.ltr,
        )..layout();
        final centerX = leftPadding + chartWidth * ratio;
        final dx = (centerX - textPainter.width / 2)
            .clamp(leftPadding - 4, size.width - rightPadding - textPainter.width);
        textPainter.paint(canvas, Offset(dx.toDouble(), size.height - textPainter.height));
      }
    }
  }

  @override
  bool shouldRepaint(covariant _DualLineChartPainter oldDelegate) {
    return oldDelegate.first != first ||
        oldDelegate.second != second ||
        oldDelegate.firstColor != firstColor ||
        oldDelegate.secondColor != secondColor ||
        oldDelegate.gridColor != gridColor ||
        oldDelegate.valueFormatter != valueFormatter ||
        oldDelegate.xAxisLabels != xAxisLabels ||
        oldDelegate.niceScale != niceScale;
  }
}

class _NetworkPort {
  const _NetworkPort({
    required this.nodeId,
    required this.portNumber,
    required this.portId,
    required this.name,
    required this.isUp,
    required this.isFree,
    required this.enabled,
    required this.role,
    required this.monitorLink,
    required this.expectedUp,
    required this.alertErrors,
    required this.alertDiscards,
    required this.errorThreshold,
    required this.discardThreshold,
    required this.errors,
    required this.discards,
    required this.speedBps,
  });

  final String nodeId;
  final int portNumber;
  final String portId;
  final String name;
  final bool isUp;
  final bool isFree;
  final bool enabled;
  final String role;
  final bool monitorLink;
  final bool expectedUp;
  final bool alertErrors;
  final bool alertDiscards;
  final int errorThreshold;
  final int discardThreshold;
  final double errors;
  final double discards;
  final double? speedBps;

  bool get isIgnored => !enabled || role == 'ignored';
  bool get isUnused => isIgnored || role == 'free' || isFree;
  bool get alertsConfigured =>
      enabled &&
      !isUnused &&
      (monitorLink || alertErrors || alertDiscards);
  bool get linkAlarm =>
      enabled && !isUnused && monitorLink && expectedUp && !isUp;
  bool get errorAlarm =>
      enabled && !isUnused && alertErrors && errors >= errorThreshold;
  bool get discardAlarm =>
      enabled &&
      !isUnused &&
      alertDiscards &&
      discards >= discardThreshold;
  bool get hasActiveAlarm => linkAlarm || errorAlarm || discardAlarm;

  factory _NetworkPort.fromJson(Map<String, dynamic> json) {
    double number(dynamic value) {
      if (value is num) return value.toDouble();
      return double.tryParse(value?.toString() ?? '') ?? 0;
    }

    return _NetworkPort(
      nodeId: json['node_id']?.toString() ?? 'switch-principale',
      portNumber: (json['port_number'] as num?)?.toInt() ?? 0,
      portId: json['port_id']?.toString() ?? '-',
      name: json['name']?.toString() ?? 'Porta',
      isUp: json['is_up'] == true,
      isFree: json['is_free'] == true,
      enabled: json['enabled'] != false,
      role: json['role']?.toString() ?? 'access',
      monitorLink: json['monitor_link'] == true,
      expectedUp: json['expected_up'] == true,
      alertErrors: json['alert_errors'] == true,
      alertDiscards: json['alert_discards'] == true,
      errorThreshold:
          (json['error_threshold'] as num?)?.toInt() ?? 1,
      discardThreshold:
          (json['discard_threshold'] as num?)?.toInt() ?? 1,
      errors: number(json['errors']),
      discards: number(json['discards']),
      speedBps: json['speed_bps'] is num
          ? (json['speed_bps'] as num).toDouble()
          : double.tryParse(json['speed_bps']?.toString() ?? ''),
    );
  }
}

String _formatBitsPerSecond(double value) {
  final safeValue = value.isFinite && value > 0 ? value : 0.0;
  if (safeValue >= 1000000000) {
    return '${(safeValue / 1000000000).toStringAsFixed(1)} Gbit/s';
  }
  if (safeValue >= 1000000) {
    return '${(safeValue / 1000000).toStringAsFixed(2)} Mbit/s';
  }
  if (safeValue >= 1000) {
    return '${(safeValue / 1000).toStringAsFixed(1)} kbit/s';
  }
  return '${safeValue.toStringAsFixed(0)} bit/s';
}

String _formatBitsPerSecondAxis(double value) {
  final safeValue = value.isFinite && value > 0 ? value : 0.0;
  if (safeValue == 0) return '0';
  if (safeValue >= 1000000000) {
    final scaled = safeValue / 1000000000;
    return '${scaled.toStringAsFixed(scaled < 10 ? 1 : 0)} Gbit/s';
  }
  if (safeValue >= 1000000) {
    final scaled = safeValue / 1000000;
    return '${scaled.toStringAsFixed(scaled < 10 ? 1 : 0)} Mbit/s';
  }
  if (safeValue >= 1000) {
    final scaled = safeValue / 1000;
    return '${scaled.toStringAsFixed(scaled < 10 ? 1 : 0)} kbit/s';
  }
  return '${safeValue.toStringAsFixed(0)} bit/s';
}

class _PortTrafficPoint {
  const _PortTrafficPoint({required this.time, required this.rx, required this.tx});
  final DateTime? time;
  final double? rx;
  final double? tx;
}

class _PortTrafficPage extends StatefulWidget {
  const _PortTrafficPage({
    required this.apiUrl,
    required this.apiKey,
    required this.port,
  });
  final String apiUrl;
  final String apiKey;
  final _NetworkPort port;

  @override
  State<_PortTrafficPage> createState() => _PortTrafficPageState();
}

class _PortTrafficPageState extends State<_PortTrafficPage> {
  String range = '6h';
  bool loading = true;
  String? error;
  Map<String, dynamic> data = {};
  List<_PortTrafficPoint> points = [];

  Map<String, String> get headers => {
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      loading = true;
      error = null;
    });
    try {
      final response = await http.get(
        Uri.parse(
          '${widget.apiUrl}/api/v1/metrics/network/ports/'
          '${widget.port.nodeId}/${widget.port.portNumber}?range=$range',
        ),
        headers: headers,
      ).timeout(const Duration(seconds: 20));
      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }
      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      final rawPoints = decoded['points'] as List<dynamic>? ?? [];
      if (!mounted) return;
      setState(() {
        data = decoded;
        points = rawPoints.map((raw) {
          final item = raw as Map<String, dynamic>;
          double? n(dynamic v) => v is num ? v.toDouble() : double.tryParse(v?.toString() ?? '');
          return _PortTrafficPoint(
            time: DateTime.tryParse(item['time']?.toString() ?? ''),
            rx: n(item['rx_bps']),
            tx: n(item['tx_bps']),
          );
        }).toList();
        loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        loading = false;
        error = e.toString();
      });
    }
  }

  double? _latestValue(double? Function(_PortTrafficPoint point) getter) {
    for (final point in points.reversed) {
      final value = getter(point);
      if (value != null && value.isFinite) return value;
    }
    return null;
  }

  double? _peakValue(double? Function(_PortTrafficPoint point) getter) {
    final values = points
        .map(getter)
        .whereType<double>()
        .where((value) => value.isFinite)
        .toList();
    if (values.isEmpty) return null;
    return values.reduce((a, b) => a > b ? a : b);
  }

  String _timeLabel(DateTime? value) {
    if (value == null) return '-';
    final local = value.toLocal();
    String two(int number) => number.toString().padLeft(2, '0');
    if (range == '7d') return '${two(local.day)}/${two(local.month)}';
    return '${two(local.hour)}:${two(local.minute)}';
  }

  List<String>? _chartTimeLabels() {
    final withTime = points.where((point) => point.time != null).toList();
    if (withTime.length < 2) return null;
    final middle = withTime[withTime.length ~/ 2];
    return [
      _timeLabel(withTime.first.time),
      _timeLabel(middle.time),
      _timeLabel(withTime.last.time),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final speed = data['speed_bps'] is num ? (data['speed_bps'] as num).toDouble() : null;
    final errors = data['errors'] is num ? (data['errors'] as num).toDouble() : 0.0;
    final discards = data['discards'] is num ? (data['discards'] as num).toDouble() : 0.0;
    final currentRx = _latestValue((point) => point.rx);
    final currentTx = _latestValue((point) => point.tx);
    final peakRx = _peakValue((point) => point.rx);
    final peakTx = _peakValue((point) => point.tx);
    return Scaffold(
      appBar: AppBar(
        title: Text('Porta ${widget.port.portNumber} · ${widget.port.name}'),
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: '6h', label: Text('6 ore')),
              ButtonSegment(value: '24h', label: Text('24 ore')),
              ButtonSegment(value: '7d', label: Text('7 giorni')),
            ],
            selected: {range},
            onSelectionChanged: (values) {
              final next = values.first;
              if (next == range) return;
              setState(() => range = next);
              _load();
            },
          ),
          const SizedBox(height: 16),
          if (loading)
            const Center(child: Padding(
              padding: EdgeInsets.all(32),
              child: CircularProgressIndicator(),
            ))
          else if (error != null)
            _SectionCard(
              child: Column(
                children: [
                  const Icon(Icons.error_outline, size: 40),
                  const SizedBox(height: 8),
                  const Text('Traffico porta non disponibile'),
                  const SizedBox(height: 6),
                  Text(error!, textAlign: TextAlign.center),
                  const SizedBox(height: 10),
                  FilledButton(onPressed: _load, child: const Text('RIPROVA')),
                ],
              ),
            )
          else ...[
            Row(
              children: [
                Expanded(child: _NetworkMetricCard(
                  label: 'Link',
                  value: data['is_up'] == true ? 'UP' : 'DOWN',
                  icon: Icons.lan_outlined,
                )),
                const SizedBox(width: 10),
                Expanded(child: _NetworkMetricCard(
                  label: 'Velocità',
                  value: speed == null ? '-' : _formatBitsPerSecond(speed),
                  icon: Icons.speed,
                )),
              ],
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(child: _NetworkMetricCard(
                  label: 'Errori',
                  value: errors.round().toString(),
                  icon: Icons.error_outline,
                )),
                const SizedBox(width: 10),
                Expanded(child: _NetworkMetricCard(
                  label: 'Scartati',
                  value: discards.round().toString(),
                  icon: Icons.data_usage_outlined,
                )),
              ],
            ),
            const SizedBox(height: 18),
            Text('Traffico RX / TX', style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 10),
            Row(
              children: [
                Expanded(
                  child: _NetworkMetricCard(
                    label: 'RX attuale',
                    value: currentRx == null ? '-' : _formatBitsPerSecond(currentRx),
                    icon: Icons.south_west,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _NetworkMetricCard(
                    label: 'TX attuale',
                    value: currentTx == null ? '-' : _formatBitsPerSecond(currentTx),
                    icon: Icons.north_east,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            _SectionCard(
              child: points.length < 2
                  ? const Padding(
                      padding: EdgeInsets.all(20),
                      child: Text('Non ci sono ancora abbastanza campioni per il grafico.'),
                    )
                  : Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Picco periodo · RX ${peakRx == null ? '-' : _formatBitsPerSecond(peakRx)}'
                          ' · TX ${peakTx == null ? '-' : _formatBitsPerSecond(peakTx)}',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                        const SizedBox(height: 8),
                        SizedBox(
                          height: 210,
                          width: double.infinity,
                          child: CustomPaint(
                            painter: _DualLineChartPainter(
                              first: points.map((p) => p.rx).toList(),
                              second: points.map((p) => p.tx).toList(),
                              firstColor: kNsAccent,
                              secondColor: kNsWarningAccent,
                              gridColor: Colors.white12,
                              valueFormatter: _formatBitsPerSecondAxis,
                              xAxisLabels: _chartTimeLabels(),
                              niceScale: true,
                            ),
                          ),
                        ),
                        const SizedBox(height: 10),
                        const Wrap(
                          spacing: 16,
                          children: [
                            Text('RX', style: TextStyle(color: kNsAccent)),
                            Text('TX', style: TextStyle(color: kNsWarningAccent)),
                          ],
                        ),
                      ],
                    ),
            ),
          ],
        ],
      ),
    );
  }
}

class _NetworkMetricCard extends StatelessWidget {
  const _NetworkMetricCard({
    required this.label,
    required this.value,
    required this.icon,
  });

  final String label;
  final String value;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: FittedBox(
          fit: BoxFit.scaleDown,
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(icon, size: 28),
              const SizedBox(height: 6),
              Text(
                value,
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              Text(label),
            ],
          ),
        ),
      ),
    );
  }
}

class _NetworkPortCard extends StatelessWidget {
  const _NetworkPortCard({
    required this.port,
    required this.onTap,
    required this.onChart,
  });

  final _NetworkPort port;
  final VoidCallback onTap;
  final VoidCallback onChart;

  String get _usageLabel {
    if (!port.enabled || port.role == 'ignored') return 'DISATTIVATA';
    if (port.role == 'free' || port.isFree) return 'NON USATA';
    return 'USATA';
  }

  @override
  Widget build(BuildContext context) {
    final statusColor = port.isUp
        ? Colors.greenAccent
        : port.hasActiveAlarm
            ? kNsWarningAccent
            : Colors.white54;
    final usageColor = port.isUnused ? Colors.white60 : kNsTextSoft;

    return Card(
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(
          color: port.hasActiveAlarm
              ? kNsWarningAccent.withValues(alpha: 0.75)
              : Colors.white.withValues(alpha: 0.08),
        ),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(
                    port.isUp
                        ? Icons.check_circle_outline
                        : Icons.cancel_outlined,
                    color: statusColor,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Porta ${port.portNumber} · ${port.name}',
                          style: Theme.of(context).textTheme.titleMedium,
                        ),
                        const SizedBox(height: 3),
                        Text(
                          _usageLabel,
                          style: TextStyle(
                            color: usageColor,
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ],
                    ),
                  ),
                  IconButton(
                    tooltip: 'Traffico porta',
                    onPressed: onChart,
                    icon: const Icon(Icons.show_chart),
                  ),
                  Tooltip(
                    message: port.alertsConfigured
                        ? 'Allarmi configurati'
                        : 'Allarmi disattivati',
                    child: Icon(
                      port.alertsConfigured
                          ? Icons.notifications_active_outlined
                          : Icons.notifications_off_outlined,
                      color: port.alertsConfigured
                          ? (port.hasActiveAlarm
                              ? kNsWarningAccent
                              : Theme.of(context).colorScheme.primary)
                          : Colors.white38,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Text(
                    port.isUp ? 'UP' : 'DOWN',
                    style: TextStyle(
                      color: statusColor,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ],
              ),
              if (port.hasActiveAlarm) ...[
                const SizedBox(height: 8),
                Row(
                  children: [
                    const Icon(
                      Icons.warning_amber_rounded,
                      color: kNsWarningAccent,
                      size: 18,
                    ),
                    const SizedBox(width: 7),
                    Expanded(
                      child: Text(
                        port.linkAlarm
                            ? 'Attenzione: porta attesa attiva ma collegamento assente'
                            : port.errorAlarm
                                ? 'Anomalia: soglia errori superata'
                                : 'Anomalia: soglia scartati superata',
                        style: const TextStyle(
                          color: kNsWarningAccent,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                  ],
                ),
              ] else ...[
                const SizedBox(height: 8),
                Text(
                  port.isUnused
                      ? 'Stato coerente con una porta non utilizzata o disattivata.'
                      : port.isUp
                          ? 'Collegamento operativo.'
                          : 'Porta DOWN senza allarme link attivo.',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
              if (port.speedBps != null) ...[
                const SizedBox(height: 10),
                Text(
                  'Velocità link: ${_formatBitsPerSecond(port.speedBps!)}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ],
              const SizedBox(height: 12),
              Row(
                children: [
                  Expanded(
                    child: _NetworkCounter(
                      label: 'Errori',
                      value: port.errors,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: _NetworkCounter(
                      label: 'Scartati',
                      value: port.discards,
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _NetworkCounter extends StatelessWidget {
  const _NetworkCounter({
    required this.label,
    required this.value,
  });

  final String label;
  final double value;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      decoration: BoxDecoration(
        border: Border.all(color: Theme.of(context).dividerColor),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Column(
        children: [
          Text(label),
          const SizedBox(height: 4),
          Text(
            value.round().toString(),
            style: Theme.of(context).textTheme.titleLarge,
          ),
        ],
      ),
    );
  }
}

class _SummaryCard extends StatelessWidget {
  const _SummaryCard({
    required this.item,
    required this.onTap,
  });

  final _SummaryItem item;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final accent = item.accentColor ?? Theme.of(context).colorScheme.primary;

    return Container(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(24),
        gradient: const LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [kNsCard, kNsCardAlt],
        ),
        border: Border.all(
          color: item.alert
              ? accent.withValues(alpha: 0.34)
              : Colors.white.withValues(alpha: 0.045),
        ),
        boxShadow: [
          if (item.alert)
            BoxShadow(
              color: accent.withValues(alpha: 0.16),
              blurRadius: 24,
              spreadRadius: 1,
              offset: const Offset(0, 12),
            ),
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.18),
            blurRadius: 18,
            offset: const Offset(0, 10),
          ),
        ],
      ),
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          borderRadius: BorderRadius.circular(24),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 16),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: SizedBox(
                width: 130,
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(
                      item.icon,
                      size: 44,
                      color: accent,
                    ),
                    const SizedBox(height: 14),
                    Text(
                      item.value,
                      style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                        color: accent,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      item.label,
                      textAlign: TextAlign.center,
                      maxLines: 2,
                      style: Theme.of(context).textTheme.bodyLarge?.copyWith(
                        color: Colors.white.withValues(alpha: 0.82),
                      ),
                    ),
                    if (item.note != null) ...[
                      const SizedBox(height: 6),
                      Text(
                        item.note!,
                        textAlign: TextAlign.center,
                        maxLines: 2,
                        style: Theme.of(context).textTheme.bodySmall?.copyWith(
                              color: item.alert
                                  ? accent.withValues(alpha: 0.96)
                                  : kNsTextSoft,
                              fontWeight: item.alert
                                  ? FontWeight.w600
                                  : FontWeight.w400,
                            ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _DeviceCompactCard extends StatelessWidget {
  const _DeviceCompactCard({required this.device});

  final Map<String, dynamic> device;

  @override
  Widget build(BuildContext context) {
    final online = device['online'] == true;
    final registered = device['registered'] == true;
    final discoveryStatus = device['discovery_status']?.toString() ??
        (registered ? 'registered' : 'pending');
    final onboardingLabel = switch (discoveryStatus) {
      'registered' => 'registrato',
      'ignored' => 'ignorato',
      _ => 'da registrare',
    };
    final wakeOnLan = device['wake_on_lan'] == true;
    final finalStatus = device['final_status']?.toString() ?? 'PENDING';
    final discordant = device['discordant'] == true;
    final internetBlocked = device['internet_blocked'];
    final internetManageable = device['internet_manageable'] == true;

    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () {
          Navigator.of(context).push(
            MaterialPageRoute(
              builder: (_) => _DeviceDetailPage(
                device: device,
                apiUrl: SentinelApiConfig.apiUrl,
                apiKey: SentinelApiConfig.apiKey,
              ),
            ),
          );
        },
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              Stack(
                clipBehavior: Clip.none,
                children: [
                  Container(
                    width: 42,
                    height: 42,
                    decoration: BoxDecoration(
                      color: kNsBg.withValues(alpha: 0.38),
                      borderRadius: BorderRadius.circular(13),
                    ),
                    child: Icon(
                      _deviceCategoryIcon(
                        device['category']?.toString() ?? 'other',
                      ),
                      color: online
                          ? Theme.of(context).colorScheme.primary
                          : Colors.white54,
                      size: 24,
                    ),
                  ),
                  Positioned(
                    right: -4,
                    bottom: -4,
                    child: _DeviceOperationalIndicator(
                      registered: registered,
                      online: online,
                      size: 15,
                    ),
                  ),
                ],
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      device['name']?.toString() ?? 'Dispositivo',
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    const SizedBox(height: 4),
                    Text(
                      [
                        device['ip']?.toString() ?? 'IP non disponibile',
                        _friendlyInterface(device['interface']?.toString()),
                        _deviceCategoryLabel(
                          device['category']?.toString() ?? 'other',
                        ),
                        _friendlyReachabilityStatus(finalStatus),
                        onboardingLabel,
                      ].join(' · '),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              if (discordant)
                const Tooltip(
                  message: 'Stato ping e FRITZ!Box discordanti',
                  child: Icon(Icons.sync_problem, color: Colors.amberAccent),
                ),
              if (discordant) const SizedBox(width: 6),
              if (internetManageable)
                Tooltip(
                  message: internetBlocked == true
                      ? 'Accesso Internet bloccato'
                      : internetBlocked == false
                          ? 'Accesso Internet consentito'
                          : 'Stato Internet non disponibile',
                  child: Icon(
                    internetBlocked == true
                        ? Icons.public_off
                        : internetBlocked == false
                            ? Icons.public
                            : Icons.public_outlined,
                    color: internetBlocked == true
                        ? Colors.redAccent
                        : internetBlocked == false
                            ? Colors.greenAccent
                            : Colors.grey,
                  ),
                ),
              if (internetManageable) const SizedBox(width: 6),
              if (wakeOnLan)
                const Tooltip(
                  message: 'Wake-on-LAN disponibile',
                  child: Icon(Icons.power_settings_new),
                ),
              const SizedBox(width: 4),
              const Icon(Icons.chevron_right),
            ],
          ),
        ),
      ),
    );
  }
}

class _DeviceDetailPage extends StatefulWidget {
  const _DeviceDetailPage({
    required this.device,
    required this.apiUrl,
    required this.apiKey,
  });

  final Map<String, dynamic> device;
  final String apiUrl;
  final String apiKey;

  @override
  State<_DeviceDetailPage> createState() => _DeviceDetailPageState();
}

class _DeviceDetailPageState extends State<_DeviceDetailPage> {
  late Map<String, dynamic> device;
  bool loading = true;
  bool actionInProgress = false;
  bool wakeInProgress = false;
  String? actionStatus;
  String? wakeStatus;
  bool kumaLoading = true;
  bool kumaAvailable = false;
  List<Map<String, dynamic>> kumaServices = [];

  Map<String, String> get _headers => <String, String>{
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  Map<String, String> get _jsonHeaders => <String, String>{
        ..._headers,
        'Content-Type': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    device = Map<String, dynamic>.from(widget.device);
    _reloadDevice();
  }

  Future<void> _reloadDevice() async {
    try {
      final mac = device['mac'].toString();
      final response = await http.get(
        Uri.parse('${widget.apiUrl}/api/v1/devices/$mac'),
        headers: _headers,
      ).timeout(const Duration(seconds: 15));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      final loadedDevice =
          jsonDecode(response.body) as Map<String, dynamic>;
      final ip = loadedDevice['ip']?.toString() ?? '';

      List<Map<String, dynamic>> loadedKumaServices = [];
      bool loadedKumaAvailable = false;

      if (ip.isNotEmpty) {
        final kumaResponse = await http.get(
          Uri.parse(
            '${widget.apiUrl}/api/v1/kuma/device-services'
            '?ip=${Uri.encodeQueryComponent(ip)}',
          ),
          headers: _headers,
        ).timeout(const Duration(seconds: 15));

        if (kumaResponse.statusCode == 200) {
          final kumaData =
              jsonDecode(kumaResponse.body) as Map<String, dynamic>;
          loadedKumaAvailable = kumaData['available'] == true;
          loadedKumaServices =
              (kumaData['services'] as List<dynamic>? ?? [])
                  .whereType<Map<String, dynamic>>()
                  .toList();
        }
      }

      if (!mounted) return;
      setState(() {
        device = loadedDevice;
        kumaAvailable = loadedKumaAvailable;
        kumaServices = loadedKumaServices;
        kumaLoading = false;
        loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        loading = false;
        kumaLoading = false;
        actionStatus = 'Aggiornamento non riuscito: $error';
      });
    }
  }

  Future<Map<String, dynamic>> _post(
    String path, [
    Map<String, dynamic> body = const {},
  ]) async {
    final response = await http.post(
      Uri.parse('${widget.apiUrl}$path'),
      headers: _jsonHeaders,
      body: jsonEncode(body),
    ).timeout(const Duration(seconds: 90));

    if (response.statusCode != 200) {
      throw Exception('HTTP ${response.statusCode}: ${response.body}');
    }

    return jsonDecode(response.body) as Map<String, dynamic>;
  }

  Future<bool> _confirm(String title, String message, String action) async {
    return await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: Text(title),
            content: Text(message),
            actions: [
              TextButton(
                onPressed: () => Navigator.of(context).pop(false),
                child: const Text('ANNULLA'),
              ),
              FilledButton(
                onPressed: () => Navigator.of(context).pop(true),
                child: Text(action),
              ),
            ],
          ),
        ) ??
        false;
  }

  Future<String?> _nicknameDialog({
    required String title,
    String initialValue = '',
  }) async {
    final controller = TextEditingController(text: initialValue);

    return showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: TextField(
          controller: controller,
          autofocus: true,
          maxLength: 64,
          decoration: const InputDecoration(labelText: 'Nome dispositivo'),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(),
            child: const Text('ANNULLA'),
          ),
          FilledButton(
            onPressed: () {
              final value = controller.text.trim();
              if (value.isNotEmpty) Navigator.of(context).pop(value);
            },
            child: const Text('SALVA'),
          ),
        ],
      ),
    );
  }

  Future<void> _runAction(
    Future<Map<String, dynamic>> Function() operation,
    String successMessage,
  ) async {
    setState(() {
      actionInProgress = true;
      actionStatus = null;
    });

    try {
      await operation();
      if (!mounted) return;
      setState(() {
        actionStatus = successMessage;
      });
      await _reloadDevice();
    } catch (error) {
      if (!mounted) return;
      setState(() {
        actionStatus = 'Operazione non riuscita: $error';
      });
    } finally {
      if (mounted) {
        setState(() {
          actionInProgress = false;
        });
      }
    }
  }

  Future<Map<String, dynamic>?> _registrationDialog() async {
    final suggested =
        device['hostname']?.toString() ?? device['name']?.toString() ?? '';
    final nameController = TextEditingController(text: suggested);
    var category = 'other';
    var web = false;
    var rtsp = false;

    return showDialog<Map<String, dynamic>>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) => AlertDialog(
          insetPadding: const EdgeInsets.symmetric(
            horizontal: 18,
            vertical: 24,
          ),
          title: const Text('Registra dispositivo'),
          content: SizedBox(
            width: 520,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextField(
                    controller: nameController,
                    decoration: const InputDecoration(
                      labelText: 'Nome dispositivo',
                    ),
                  ),
                  const SizedBox(height: 14),
                  DropdownButtonFormField<String>(
                    isExpanded: true,
                    initialValue: category,
                    decoration: const InputDecoration(
                      labelText: 'Categoria',
                      border: OutlineInputBorder(),
                    ),
                    items: const [
                      DropdownMenuItem(
                        value: 'camera',
                        child: Text('Telecamera'),
                      ),
                      DropdownMenuItem(
                        value: 'network',
                        child: Text('Infrastruttura di rete'),
                      ),
                      DropdownMenuItem(
                        value: 'server',
                        child: Text('Server / NAS'),
                      ),
                      DropdownMenuItem(
                        value: 'computer',
                        child: Text('Computer'),
                      ),
                      DropdownMenuItem(
                        value: 'mobile',
                        child: Text('Telefono / Tablet'),
                      ),
                      DropdownMenuItem(
                        value: 'multimedia',
                        child: Text('TV / Multimedia'),
                      ),
                      DropdownMenuItem(
                        value: 'iot',
                        child: Text('Domotica / IoT'),
                      ),
                      DropdownMenuItem(
                        value: 'other',
                        child: Text('Altro'),
                      ),
                    ],
                    onChanged: (value) {
                      if (value == null) return;
                      setDialogState(() {
                        category = value;
                        if (value != 'camera') {
                          rtsp = false;
                        }
                      });
                    },
                  ),
                  if (category == 'camera') ...[
                    const SizedBox(height: 14),
                    const Align(
                      alignment: Alignment.centerLeft,
                      child: Text(
                        'Controlli applicativi',
                        style: TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Web HTTP'),
                      subtitle: const Text(
                        'Crea o adotta il controllo sulla porta 80',
                      ),
                      value: web,
                      onChanged: (value) =>
                          setDialogState(() => web = value),
                    ),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('RTSP'),
                      subtitle: const Text(
                        'Crea o adotta il controllo TCP sulla porta 554',
                      ),
                      value: rtsp,
                      onChanged: (value) =>
                          setDialogState(() => rtsp = value),
                    ),
                    const Text(
                      'Il ping resta gestito da Network Sentinel '
                      'Reachability e non viene duplicato in Kuma.',
                    ),
                  ],
                ],
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('ANNULLA'),
            ),
            FilledButton(
              onPressed: () {
                final name = nameController.text.trim();
                if (name.isEmpty) return;
                Navigator.pop(dialogContext, {
                  'nickname': name,
                  'category': category,
                  'service_controls': [
                    if (web) 'web',
                    if (rtsp) 'rtsp',
                  ],
                });
              },
              child: const Text('REGISTRA'),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _register() async {
    final registration = await _registrationDialog();
    if (registration == null) return;

    final mac = device['mac'].toString();
    await _runAction(
      () => _post(
        '/api/v1/devices/$mac/register',
        registration,
      ),
      'Dispositivo e controlli registrati.',
    );
  }

  Future<void> _ignoreDevice() async {
    final mac = device['mac'].toString();
    final confirmed = await showDialog<bool>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: const Text('Ignora dispositivo'),
            content: const Text(
              'Il dispositivo resterà conosciuto ma ignorato: nessuna nuova discovery, nessun impatto sullo stato generale e nessuna modifica automatica della topologia.',
            ),
            actions: [
              TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('ANNULLA')),
              FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('CONFERMA')),
            ],
          ),
        ) ??
        false;
    if (!confirmed) return;
    await _runAction(
      () => _post('/api/v1/devices/$mac/ignore', const {}),
      'Dispositivo ignorato.',
    );
  }

  Future<void> _restorePending() async {
    final mac = device['mac'].toString();
    final confirmed = await showDialog<bool>(
          context: context,
          builder: (dialogContext) => AlertDialog(
            title: const Text('Ripristina dispositivo'),
            content: const Text(
              'Il dispositivo tornerà tra quelli da registrare e potrà generare una nuova discovery gestita dall’Event Monitor.',
            ),
            actions: [
              TextButton(onPressed: () => Navigator.pop(dialogContext, false), child: const Text('ANNULLA')),
              FilledButton(onPressed: () => Navigator.pop(dialogContext, true), child: const Text('RIPRISTINA')),
            ],
          ),
        ) ??
        false;
    if (!confirmed) return;
    await _runAction(
      () => _post('/api/v1/devices/$mac/restore-pending', const {}),
      'Dispositivo ripristinato tra quelli da registrare.',
    );
  }

  Future<void> _rename() async {
    final nickname = await _nicknameDialog(
      title: 'Modifica nome',
      initialValue: device['name']?.toString() ?? '',
    );
    if (nickname == null) return;

    final mac = device['mac'].toString();
    await _runAction(
      () => _post(
        '/api/v1/devices/$mac/rename',
        {'nickname': nickname},
      ),
      'Nome aggiornato.',
    );
  }

  Future<void> _manageServiceControls() async {
    final currentTypes = kumaServices
        .map((item) => item['type']?.toString())
        .whereType<String>()
        .toSet();
    var web = currentTypes.contains('web');
    var rtsp = currentTypes.contains('rtsp');

    final confirmed = await showDialog<bool>(
          context: context,
          builder: (dialogContext) => StatefulBuilder(
            builder: (context, setDialogState) => AlertDialog(
              title: const Text('Gestisci controlli servizio'),
              content: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('Web HTTP'),
                    subtitle: const Text(
                      'Controllo applicativo sulla porta 80',
                    ),
                    value: web,
                    onChanged: (value) =>
                        setDialogState(() => web = value),
                  ),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: const Text('RTSP'),
                    subtitle: const Text(
                      'Controllo TCP sulla porta 554',
                    ),
                    value: rtsp,
                    onChanged: (value) =>
                        setDialogState(() => rtsp = value),
                  ),
                  const Text(
                    'Il ping resta gestito esclusivamente da '
                    'Network Sentinel Reachability.',
                  ),
                ],
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialogContext, false),
                  child: const Text('ANNULLA'),
                ),
                FilledButton(
                  onPressed: () => Navigator.pop(dialogContext, true),
                  child: const Text('SALVA'),
                ),
              ],
            ),
          ),
        ) ??
        false;

    if (!confirmed) return;

    final authorized = await SentinelSensitiveAction.confirm(
      context,
      reason: 'Conferma la modifica dei controlli servizio',
    );
    if (!authorized) return;

    final mac = device['mac'].toString();
    final response = await http.put(
      Uri.parse(
        '${widget.apiUrl}/api/v1/devices/$mac/service-controls',
      ),
      headers: _jsonHeaders,
      body: jsonEncode({
        'controls': [
          if (web) 'web',
          if (rtsp) 'rtsp',
        ],
      }),
    ).timeout(const Duration(seconds: 30));

    if (response.statusCode != 200) {
      throw Exception(
        'HTTP ${response.statusCode}: ${response.body}',
      );
    }

    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Controlli servizio sincronizzati'),
      ),
    );
    await Future<void>.delayed(const Duration(seconds: 2));
    await _reloadDevice();
  }

  Future<void> _remove() async {
    final mac = device['mac'].toString();
    List<dynamic> services = [];

    try {
      final preview = await http.get(
        Uri.parse(
          '${widget.apiUrl}/api/v1/devices/$mac/removal-preview',
        ),
        headers: _headers,
      ).timeout(const Duration(seconds: 15));

      if (preview.statusCode == 200) {
        final data =
            jsonDecode(preview.body) as Map<String, dynamic>;
        services = data['services'] as List<dynamic>? ?? [];
      }
    } catch (_) {
      // La rimozione del dispositivo resta disponibile anche
      // quando l'anteprima Kuma non è temporaneamente raggiungibile.
    }

    final serviceNames = services
        .whereType<Map<String, dynamic>>()
        .map((item) => item['name']?.toString() ?? 'Servizio')
        .join('\n• ');

    final confirmed = await _confirm(
      'Rimuovere il dispositivo?',
      services.isEmpty
          ? 'Il dispositivo tornerà nello stato sconosciuto. '
              'L’accesso Internet non verrà modificato.'
          : 'Il dispositivo tornerà nello stato sconosciuto.\n\n'
              'Saranno eliminati anche questi controlli:\n'
              '• $serviceNames\n\n'
              'I servizi generali e i controlli di altri dispositivi '
              'non verranno toccati.',
      'RIMUOVI',
    );
    if (!confirmed) return;

    await _runAction(
      () => _post(
        '/api/v1/devices/$mac/remove',
        {'remove_service_controls': services.isNotEmpty},
      ),
      services.isEmpty
          ? 'Dispositivo rimosso dai registrati.'
          : 'Dispositivo e controlli applicativi rimossi.',
    );
  }

  Future<void> _configureMonitoringProfile() async {
    final topologyResponse = await http.get(
      Uri.parse('${widget.apiUrl}/api/v1/network-topology'),
      headers: _headers,
    ).timeout(const Duration(seconds: 15));
    if (topologyResponse.statusCode != 200) {
      throw Exception('Topologia HTTP ${topologyResponse.statusCode}: ${topologyResponse.body}');
    }
    final topology = jsonDecode(topologyResponse.body) as Map<String, dynamic>;
    final nodes = (topology['nodes'] as List<dynamic>? ?? []).whereType<Map<String, dynamic>>().toList();
    final ports = (topology['port_assignments'] as List<dynamic>? ?? []).whereType<Map<String, dynamic>>().toList();

    var notificationsEnabled = device['state_notifications_enabled'] != false;
    var impact = device['state_impact']?.toString() ?? 'none';
    var attachmentType = device['attachment_type']?.toString() ?? 'none';
    String? parentNodeId = device['parent_node_id']?.toString();
    int? parentPort = (device['parent_port'] as num?)?.toInt();

    final result = await showDialog<Map<String, dynamic>>(
      context: context,
      builder: (dialogContext) => StatefulBuilder(
        builder: (context, setDialogState) {
          final availablePorts = ports.where((p) => parentNodeId != null && p['node_id']?.toString() == parentNodeId).toList();
          final parentCandidates = attachmentType == 'wifi'
              ? nodes.where((n) {
                  final type = n['type']?.toString();
                  return type == 'router' || type == 'access_point';
                }).toList()
              : attachmentType == 'passive'
                  ? nodes.where((n) => n['type']?.toString() == 'unmanaged_switch').toList()
                  : attachmentType == 'infrastructure'
                      ? nodes.where((n) {
                          final type = n['type']?.toString();
                          return type == 'router' || type == 'switch' || type == 'access_point';
                        }).toList()
                      : nodes;
          return AlertDialog(
            title: const Text('Monitoraggio dispositivo'),
            content: SizedBox(
              width: 540,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Notifiche raggiungibilità'),
                      subtitle: const Text('Invia online/offline tramite i canali centralizzati'),
                      value: notificationsEnabled,
                      onChanged: (v) => setDialogState(() => notificationsEnabled = v),
                    ),
                    const SizedBox(height: 8),
                    DropdownButtonFormField<String>(
                      value: impact,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Impatto sullo stato generale', border: OutlineInputBorder()),
                      items: const [
                        DropdownMenuItem(value: 'none', child: Text('Nessun impatto', maxLines: 1, overflow: TextOverflow.ellipsis)),
                        DropdownMenuItem(value: 'info', child: Text('Solo informazione', maxLines: 1, overflow: TextOverflow.ellipsis)),
                        DropdownMenuItem(value: 'warning', child: Text('Warning', maxLines: 1, overflow: TextOverflow.ellipsis)),
                        DropdownMenuItem(value: 'critical', child: Text('Critical', maxLines: 1, overflow: TextOverflow.ellipsis)),
                      ],
                      onChanged: (v) { if (v != null) setDialogState(() => impact = v); },
                    ),
                    const SizedBox(height: 16),
                    DropdownButtonFormField<String>(
                      value: attachmentType,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Tipo collegamento', border: OutlineInputBorder()),
                      items: const [
                        DropdownMenuItem(value: 'none', child: Text('Nessuna dipendenza specifica', maxLines: 1, overflow: TextOverflow.ellipsis)),
                        DropdownMenuItem(value: 'wired', child: Text('Cablato diretto', maxLines: 1, overflow: TextOverflow.ellipsis)),
                        DropdownMenuItem(value: 'passive', child: Text('Cablato tramite switch unmanaged', maxLines: 1, overflow: TextOverflow.ellipsis)),
                        DropdownMenuItem(value: 'infrastructure', child: Text('Rappresenta nodo infrastrutturale', maxLines: 1, overflow: TextOverflow.ellipsis)),
                        DropdownMenuItem(value: 'wifi', child: Text('Wi-Fi', maxLines: 1, overflow: TextOverflow.ellipsis)),
                      ],
                      onChanged: (v) => setDialogState(() { attachmentType = v ?? 'none'; parentNodeId = null; parentPort = null; }),
                    ),
                    if (attachmentType != 'none') ...[
                      const SizedBox(height: 12),
                      DropdownButtonFormField<String>(
                        value: parentCandidates.any((n) => n['id']?.toString() == parentNodeId) ? parentNodeId : null,
                        isExpanded: true,
                        decoration: InputDecoration(
                          labelText: attachmentType == 'wifi'
                              ? 'Router / Access Point'
                              : attachmentType == 'passive'
                                  ? 'Switch unmanaged / segmento passivo'
                                  : attachmentType == 'infrastructure'
                                      ? 'Nodo infrastrutturale rappresentato'
                                      : 'Apparato padre',
                          border: const OutlineInputBorder(),
                        ),
                        items: parentCandidates.map((n) => DropdownMenuItem(
                          value: n['id']?.toString(),
                          child: Text(
                            n['name']?.toString() ?? n['id']?.toString() ?? 'Apparato',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        )).toList(),
                        onChanged: (v) => setDialogState(() { parentNodeId = v; parentPort = null; }),
                      ),
                    ],
                    if (attachmentType == 'wired' && parentNodeId != null) ...[
                      const SizedBox(height: 12),
                      DropdownButtonFormField<int>(
                        value: availablePorts.any((p) => (p['port'] as num?)?.toInt() == parentPort) ? parentPort : null,
                        isExpanded: true,
                        decoration: const InputDecoration(labelText: 'Porta', border: OutlineInputBorder()),
                        items: availablePorts.map((p) {
                          final number = (p['port'] as num?)?.toInt() ?? 0;
                          final label = p['label']?.toString() ?? 'Porta $number';
                          return DropdownMenuItem(
                            value: number,
                            child: Text(
                              '$number · $label',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          );
                        }).toList(),
                        onChanged: (v) => setDialogState(() => parentPort = v),
                      ),
                    ],
                  ],
                ),
              ),
            ),
            actions: [
              TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('ANNULLA')),
              FilledButton(
                onPressed: (attachmentType == 'wired' && (parentNodeId == null || parentPort == null)) ||
                        ((attachmentType == 'wifi' || attachmentType == 'passive' || attachmentType == 'infrastructure') && parentNodeId == null)
                    ? null
                    : () => Navigator.pop(dialogContext, {
                        'notifications_enabled': notificationsEnabled,
                        'impact': impact,
                        'attachment_type': attachmentType,
                        'parent_node_id': parentNodeId,
                        'parent_port': parentPort,
                      }),
                child: const Text('SALVA'),
              ),
            ],
          );
        },
      ),
    );
    if (result == null) return;

    final authorized = await SentinelSensitiveAction.confirm(
      context,
      reason: 'Conferma la modifica del profilo di monitoraggio',
    );
    if (!authorized) return;

    final mac = device['mac'].toString();
    setState(() { actionInProgress = true; actionStatus = null; });
    try {
      final response = await http.put(
        Uri.parse('${widget.apiUrl}/api/v1/devices/$mac/monitoring-profile'),
        headers: _jsonHeaders,
        body: jsonEncode(result),
      ).timeout(const Duration(seconds: 30));
      if (response.statusCode != 200) throw Exception('HTTP ${response.statusCode}: ${response.body}');
      if (!mounted) return;
      setState(() => actionStatus = 'Profilo di monitoraggio aggiornato.');
      await _reloadDevice();
    } catch (error) {
      if (!mounted) return;
      setState(() => actionStatus = 'Operazione non riuscita: $error');
    } finally {
      if (mounted) setState(() => actionInProgress = false);
    }
  }

  Future<void> _changeStateNotifications(bool enabled) async {
    final mac = device['mac'].toString();

    await _runAction(
      () => _post(
        '/api/v1/devices/$mac/notifications',
        {'enabled': enabled},
      ),
      enabled
          ? 'Notifiche di stato abilitate.'
          : 'Notifiche di stato disabilitate.',
    );
  }

  Future<void> _changeInternet(bool blocked) async {
    final name = device['name']?.toString() ?? 'dispositivo';
    final confirmed = await _confirm(
      blocked ? 'Bloccare Internet?' : 'Ripristinare Internet?',
      blocked
          ? 'Bloccare l’accesso Internet per $name? '
              'La rete locale resterà disponibile.'
          : 'Ripristinare l’accesso Internet per $name?',
      blocked ? 'BLOCCA' : 'RIPRISTINA',
    );
    if (!confirmed) return;

    final mac = device['mac'].toString();
    await _runAction(
      () => _post(
        '/api/v1/devices/$mac/internet',
        {'blocked': blocked},
      ),
      blocked
          ? 'Accesso Internet bloccato e verificato.'
          : 'Accesso Internet ripristinato e verificato.',
    );
  }

  Future<void> _requestWake() async {
    final confirmed = await _confirm(
      'Conferma accensione',
      'Inviare il comando Wake-on-LAN a ${device['name']}?',
      'ACCENDI',
    );
    if (!confirmed) return;

    setState(() {
      wakeInProgress = true;
      wakeStatus = 'Invio del comando al FRITZ!Box...';
    });

    try {
      final mac = device['mac'].toString();
      final response = await http.post(
        Uri.parse('${widget.apiUrl}/api/v1/devices/$mac/wake'),
        headers: _headers,
      ).timeout(const Duration(seconds: 15));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      final data = jsonDecode(response.body) as Map<String, dynamic>;
      if (data['status']?.toString() == 'already_online') {
        setState(() {
          wakeInProgress = false;
          wakeStatus = 'Il dispositivo è già online.';
        });
        return;
      }

      setState(() {
        wakeStatus = 'Comando inviato. Verifica dell’accensione in corso...';
      });
      await _pollReachability(mac);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        wakeInProgress = false;
        wakeStatus = 'Errore: $error';
      });
    }
  }

  Future<void> _pollReachability(String mac) async {
    for (var attempt = 0; attempt < 36; attempt++) {
      await Future<void>.delayed(const Duration(seconds: 5));
      if (!mounted) return;

      try {
        final response = await http.get(
          Uri.parse('${widget.apiUrl}/api/v1/devices/$mac/reachability'),
          headers: _headers,
        ).timeout(const Duration(seconds: 5));

        if (response.statusCode != 200) continue;
        final data = jsonDecode(response.body) as Map<String, dynamic>;

        if (data['reachable'] == true) {
          setState(() {
            wakeInProgress = false;
            wakeStatus = 'Dispositivo acceso e raggiungibile.';
          });
          return;
        }
      } catch (_) {}
    }

    if (!mounted) return;
    setState(() {
      wakeInProgress = false;
      wakeStatus =
          'Comando inviato, ma il dispositivo non ha risposto entro tre minuti.';
    });
  }

  String _categoryLabel(String value) => _deviceCategoryLabel(value);

  Future<void> _changeCategory() async {
    var selected = device['category']?.toString() ?? 'other';

    final confirmed = await showDialog<bool>(
          context: context,
          builder: (context) => StatefulBuilder(
            builder: (context, setDialogState) => AlertDialog(
              title: const Text('Categoria dispositivo'),
              content: DropdownButtonFormField<String>(
                isExpanded: true,
                initialValue: selected,
                decoration: const InputDecoration(
                  labelText: 'Categoria',
                  border: OutlineInputBorder(),
                ),
                items: const [
                  DropdownMenuItem(
                    value: 'camera',
                    child: Text('Telecamera'),
                  ),
                  DropdownMenuItem(
                    value: 'network',
                    child: Text('Infrastruttura di rete'),
                  ),
                  DropdownMenuItem(
                    value: 'server',
                    child: Text('Server / NAS'),
                  ),
                  DropdownMenuItem(
                    value: 'computer',
                    child: Text('Computer'),
                  ),
                  DropdownMenuItem(
                    value: 'mobile',
                    child: Text('Telefono / Tablet'),
                  ),
                  DropdownMenuItem(
                    value: 'multimedia',
                    child: Text('TV / Multimedia'),
                  ),
                  DropdownMenuItem(
                    value: 'iot',
                    child: Text('Domotica / IoT'),
                  ),
                  DropdownMenuItem(
                    value: 'other',
                    child: Text('Altro'),
                  ),
                ],
                onChanged: (value) {
                  if (value != null) {
                    setDialogState(() => selected = value);
                  }
                },
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(context, false),
                  child: const Text('ANNULLA'),
                ),
                FilledButton(
                  onPressed: () => Navigator.pop(context, true),
                  child: const Text('SALVA'),
                ),
              ],
            ),
          ),
        ) ??
        false;

    if (!confirmed) return;

    final response = await http.put(
      Uri.parse(
        '${widget.apiUrl}/api/v1/devices/'
        '${device['mac']}/category',
      ),
      headers: _jsonHeaders,
      body: jsonEncode({'category': selected}),
    ).timeout(const Duration(seconds: 15));

    if (response.statusCode != 200) {
      throw Exception('HTTP ${response.statusCode}: ${response.body}');
    }
    await _reloadDevice();
  }

  Future<void> _changeKumaMonitor(
    Map<String, dynamic> service, {
    bool? active,
    bool? alertsEnabled,
  }) async {
    final authorized = await SentinelSensitiveAction.confirm(
      context,
      reason: 'Conferma la modifica del controllo servizio',
    );
    if (!authorized) return;

    final response = await http.put(
      Uri.parse(
        '${widget.apiUrl}/api/v1/kuma/monitors/${service['id']}',
      ),
      headers: _jsonHeaders,
      body: jsonEncode({
        if (active != null) 'active': active,
        if (alertsEnabled != null)
          'alerts_enabled': alertsEnabled,
      }),
    ).timeout(const Duration(seconds: 25));

    if (response.statusCode != 200) {
      throw Exception('HTTP ${response.statusCode}: ${response.body}');
    }

    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Controllo servizio aggiornato')),
    );
    await Future<void>.delayed(const Duration(seconds: 2));
    await _reloadDevice();
  }

  @override
  Widget build(BuildContext context) {
    final online = device['ping_reachable'] == true;
    final registered = device['registered'] == true;
    final discoveryStatus = device['discovery_status']?.toString() ??
        (registered ? 'registered' : 'pending');
    final onboardingLabel = switch (discoveryStatus) {
      'registered' => 'Dispositivo registrato',
      'ignored' => 'Dispositivo ignorato',
      _ => 'Dispositivo da registrare',
    };
    final wakeOnLan = device['wake_on_lan'] == true;
    final finalStatus = device['final_status']?.toString() ?? 'PENDING';
    final fritzActive = device['fritz_active'] == true;
    final manageable = device['internet_manageable'] == true;
    final blocked = device['internet_blocked'] == true;
    final internetKnown = device['internet_blocked'] is bool;
    final stateNotificationsEnabled =
        device['state_notifications_enabled'] != false;

    return Scaffold(
      appBar: AppBar(
        title: Text(device['name']?.toString() ?? 'Dispositivo'),
        actions: [
          IconButton(
            tooltip: 'Aggiorna',
            onPressed: loading || actionInProgress ? null : _reloadDevice,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                _SectionCard(
                  child: Row(
                    children: [
                      _DeviceOperationalIndicator(
                        registered: registered,
                        online: online,
                        size: 42,
                      ),
                      const SizedBox(width: 16),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              registered
                                  ? (online ? 'Online' : 'Offline')
                                  : (discoveryStatus == 'ignored'
                                      ? 'Ignorato'
                                      : 'Da registrare'),
                              style: Theme.of(context).textTheme.titleLarge,
                            ),
                            const SizedBox(height: 4),
                            Text(
                              onboardingLabel,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                _SectionCard(
                  child: Column(
                    children: [
                      _DetailRow(
                        'Nome',
                        device['name']?.toString() ?? '-',
                      ),
                      _DetailRow(
                        'Categoria',
                        _categoryLabel(
                          device['category']?.toString() ?? 'other',
                        ),
                      ),
                      _DetailRow(
                        'Hostname',
                        device['hostname']?.toString() ?? '-',
                      ),
                      _DetailRow('IP', device['ip']?.toString() ?? '-'),
                      _DetailRow('MAC', device['mac']?.toString() ?? '-'),
                      _DetailRow(
                        'Interfaccia',
                        _friendlyInterface(
                          device['interface']?.toString(),
                        ),
                      ),
                      _DetailRow(
                        'Stato verificato',
                        _friendlyReachabilityStatus(finalStatus),
                      ),
                      _DetailRow(
                        'Ping reale',
                        online ? 'Raggiungibile' : 'Non raggiungibile',
                      ),
                      _DetailRow(
                        'Stato FRITZ!Box',
                        fritzActive ? 'Attivo' : 'Non attivo',
                      ),
                      _DetailRow(
                        'Ultima verifica',
                        device['last_reachability_check']?.toString() ?? '-',
                      ),
                      _DetailRow(
                        'Notifiche stato',
                        !registered
                            ? 'Disponibili dopo la registrazione'
                            : stateNotificationsEnabled
                                ? 'Attive su Telegram'
                                : 'Disattivate',
                      ),
                      _DetailRow(
                        'Accesso Internet',
                        !manageable
                            ? 'Non gestibile'
                            : !internetKnown
                                ? 'Stato non disponibile'
                                : blocked
                                    ? 'Bloccato'
                                    : 'Consentito',
                      ),
                      _DetailRow(
                        'Wake-on-LAN',
                        wakeOnLan ? 'Disponibile' : 'Non configurato',
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                _SectionCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          const Icon(Icons.monitor_heart_outlined),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Text(
                              'Controlli servizio',
                              style: Theme.of(context)
                                  .textTheme
                                  .titleLarge,
                            ),
                          ),
                          const Text('Kuma · gestito'),
                        ],
                      ),
                      const SizedBox(height: 12),
                      if (kumaLoading)
                        const Center(
                          child: CircularProgressIndicator(),
                        )
                      else if (!kumaAvailable)
                        const Text(
                          'Stato Uptime Kuma non disponibile.',
                        )
                      else if (kumaServices
                          .where(
                            (service) =>
                                service['type']?.toString() != 'ping',
                          )
                          .isEmpty)
                        const Text(
                          'Nessun controllo applicativo aggiuntivo '
                          'associato a questo dispositivo.',
                        )
                      else
                        ...kumaServices
                            .where(
                              (service) =>
                                  service['type']?.toString() != 'ping',
                            )
                            .map((service) {
                          final status =
                              service['status']?.toString() ?? 'unknown';
                          final good = status == 'up';
                          final type =
                              service['type']?.toString() ?? 'servizio';
                          final typeLabel = switch (type) {
                            'web' => 'Web',
                            'rtsp' => 'RTSP',
                            'dns' => 'DNS',
                            'tcp' => 'Porta TCP',
                            _ => type,
                          };

                          final active = service['active'] == true;
                          final alertsEnabled =
                              service['alerts_enabled'] != false;

                          return Card(
                            margin: const EdgeInsets.only(bottom: 8),
                            child: Padding(
                              padding: const EdgeInsets.fromLTRB(
                                12,
                                8,
                                8,
                                8,
                              ),
                              child: Column(
                                children: [
                                  ListTile(
                                    contentPadding: EdgeInsets.zero,
                                    leading: Icon(
                                      !active
                                          ? Icons.pause_circle_outline
                                          : good
                                              ? Icons.check_circle_outline
                                              : Icons.error_outline,
                                      color: !active
                                          ? Colors.orangeAccent
                                          : good
                                              ? Colors.greenAccent
                                              : Colors.redAccent,
                                    ),
                                    title: Text(
                                      service['name']?.toString() ??
                                          'Servizio',
                                    ),
                                    subtitle: Text(
                                      '$typeLabel'
                                      '${service['port'] != null ? ' · porta ${service['port']}' : ''}',
                                    ),
                                    trailing: Text(
                                      !active
                                          ? 'IN PAUSA'
                                          : status == 'up'
                                              ? 'OPERATIVO'
                                              : status == 'down'
                                                  ? 'NON OPERATIVO'
                                                  : status.toUpperCase(),
                                      style: TextStyle(
                                        fontWeight: FontWeight.w700,
                                        color: !active
                                            ? Colors.orangeAccent
                                            : good
                                                ? Colors.greenAccent
                                                : Colors.redAccent,
                                      ),
                                    ),
                                  ),
                                  SwitchListTile(
                                    contentPadding: EdgeInsets.zero,
                                    title: const Text('Controllo attivo'),
                                    value: active,
                                    onChanged: (value) =>
                                        _changeKumaMonitor(
                                      service,
                                      active: value,
                                    ),
                                  ),
                                  SwitchListTile(
                                    contentPadding: EdgeInsets.zero,
                                    title: const Text('Genera allarmi'),
                                    subtitle: const Text(
                                      'I canali dipendono dal Centro '
                                      'notifiche, categoria Servizi',
                                    ),
                                    value: alertsEnabled,
                                    onChanged: active
                                        ? (value) => _changeKumaMonitor(
                                              service,
                                              alertsEnabled: value,
                                            )
                                        : null,
                                  ),
                                ],
                              ),
                            ),
                          );
                        }),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                _SectionCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(
                        'Gestione dispositivo',
                        style: Theme.of(context).textTheme.titleLarge,
                      ),
                      const SizedBox(height: 14),
                      if (discoveryStatus == 'pending') ...[
                        FilledButton.icon(
                          onPressed: actionInProgress ? null : _register,
                          icon: const Icon(Icons.person_add_alt_1),
                          label: const Text('REGISTRA DISPOSITIVO'),
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          onPressed: actionInProgress ? null : _ignoreDevice,
                          icon: const Icon(Icons.visibility_off_outlined),
                          label: const Text('IGNORA DISPOSITIVO'),
                        ),
                      ] else if (discoveryStatus == 'ignored') ...[
                        FilledButton.icon(
                          onPressed: actionInProgress ? null : _restorePending,
                          icon: const Icon(Icons.restore),
                          label: const Text('RIPRISTINA COME DA REGISTRARE'),
                        ),
                      ] else ...[
                        OutlinedButton.icon(
                          onPressed: actionInProgress
                              ? null
                              : _manageServiceControls,
                          icon: const Icon(
                            Icons.monitor_heart_outlined,
                          ),
                          label: const Text(
                            'GESTISCI CONTROLLI SERVIZIO',
                          ),
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          onPressed: actionInProgress
                              ? null
                              : _changeCategory,
                          icon: const Icon(Icons.category_outlined),
                          label: const Text('MODIFICA CATEGORIA'),
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          onPressed: actionInProgress ? null : _rename,
                          icon: const Icon(Icons.edit_outlined),
                          label: const Text('MODIFICA NOME'),
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          onPressed: actionInProgress ? null : _remove,
                          icon: const Icon(Icons.person_remove_outlined),
                          label: const Text('RIMUOVI DAI REGISTRATI'),
                        ),
                        const SizedBox(height: 8),
                        if (device['is_sentinel_host'] == true ||
                            device['system_role']?.toString() == 'sentinel_host')
                          const ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: Icon(Icons.hub_outlined),
                            title: Text('Host Network Sentinel'),
                            subtitle: Text(
                              'Radice del percorso di osservazione. '
                              'Non viene trattato come dispositivo ordinario.',
                            ),
                          )
                        else
                          ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const Icon(Icons.monitor_heart_outlined),
                            title: const Text('Profilo monitoraggio'),
                            subtitle: Text(
                              '${stateNotificationsEnabled ? 'Notifiche ON' : 'Notifiche OFF'} · '
                              '${_friendlyImpact(device['state_impact']?.toString() ?? 'none')}\n'
                              '${_friendlyAttachment(device)}',
                            ),
                            trailing: const Icon(Icons.chevron_right),
                            onTap: actionInProgress ? null : _configureMonitoringProfile,
                          ),
                      ],
                      if (manageable && internetKnown) ...[
                        const SizedBox(height: 8),
                        blocked
                            ? FilledButton.icon(
                                onPressed: actionInProgress
                                    ? null
                                    : () => _changeInternet(false),
                                icon: const Icon(Icons.public),
                                label: const Text(
                                  'RIPRISTINA ACCESSO INTERNET',
                                ),
                              )
                            : FilledButton.icon(
                                onPressed: actionInProgress
                                    ? null
                                    : () => _changeInternet(true),
                                icon: const Icon(Icons.public_off),
                                label: const Text(
                                  'BLOCCA ACCESSO INTERNET',
                                ),
                              ),
                      ],
                      if (wakeOnLan) ...[
                        const SizedBox(height: 8),
                        FilledButton.icon(
                          onPressed: wakeInProgress || online
                              ? null
                              : _requestWake,
                          icon: wakeInProgress
                              ? const SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(
                                    strokeWidth: 2,
                                  ),
                                )
                              : Icon(
                                  online
                                      ? Icons.check_circle_outline
                                      : Icons.power_settings_new,
                                ),
                          label: Text(
                            wakeInProgress
                                ? 'VERIFICA IN CORSO'
                                : online
                                    ? 'DISPOSITIVO GIÀ ACCESO'
                                    : 'ACCENDI DISPOSITIVO',
                          ),
                        ),
                      ],
                      if (actionStatus != null) ...[
                        const SizedBox(height: 12),
                        Container(
                          width: double.infinity,
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            border: Border.all(color: Theme.of(context).colorScheme.outlineVariant),
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Text(
                            actionStatus!,
                            textAlign: TextAlign.center,
                          ),
                        ),
                        const SizedBox(height: 8),
                      ],
                      if (wakeStatus != null) ...[
                        const SizedBox(height: 12),
                        Text(
                          wakeStatus!,
                          textAlign: TextAlign.center,
                        ),
                      ],
                    ],
                  ),
                ),
              ],
            ),
    );
  }
}

class _CompactNetworkValue extends StatelessWidget {
  const _CompactNetworkValue({
    required this.label,
    required this.value,
    required this.icon,
    required this.good,
  });

  final String label;
  final String value;
  final IconData icon;
  final bool good;

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(
          icon,
          size: 22,
          color: good ? Colors.greenAccent : Colors.redAccent,
        ),
        const SizedBox(width: 9),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(label, style: Theme.of(context).textTheme.bodySmall),
              const SizedBox(height: 2),
              Text(
                value,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.titleSmall,
              ),
            ],
          ),
        ),
      ],
    );
  }
}





String _humanizeTechnicalValue(String value) {
  final known = <String, String>{
    'AVAILABLE': 'Operativo',
    'UNAVAILABLE': 'Non operativo',
    'ONLINE': 'Online',
    'OFFLINE': 'Offline',
    'UP': 'Attivo',
    'DOWN': 'Non attivo',
    'CONNECTED': 'Connesso',
    'DISCONNECTED': 'Disconnesso',
    'ENABLED': 'Abilitato',
    'DISABLED': 'Disabilitato',
    'UPDATED': 'Aggiornato',
    'OPEN': 'Aperto',
    'RESOLVED': 'Risolto',
    'instant': 'Istantaneo',
    'active': 'Attivo',
    'resolved': 'Risolto',
    'simple': 'Notifica semplice',
    'silent': 'Solo registrazione',
    'suppressed_by_recovery': 'Soppressa durante il ripristino',
    'not_requested': 'Non richiesta',
    'no_recipients': 'Nessun dispositivo registrato',
    'sent': 'Inviata',
    'failed': 'Invio non riuscito',
    'disabled': 'Disabilitata',
  };

  final direct = known[value];
  if (direct != null) return direct;

  final normalized = value
      .replaceAll('_', ' ')
      .replaceAll('.', ' › ')
      .replaceAll(RegExp(r'\s+'), ' ')
      .trim();

  if (normalized.isEmpty) return '-';

  return normalized[0].toUpperCase() + normalized.substring(1);
}


String _friendlyState(dynamic value) {
  if (value == null || value.toString().trim().isEmpty) return '-';
  return _humanizeTechnicalValue(value.toString().trim());
}







class _WireGuardInfoRow extends StatelessWidget {
  final String label;
  final String value;

  const _WireGuardInfoRow({
    required this.label,
    required this.value,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 112,
          child: Text(
            label,
            style: const TextStyle(
              color: kNsTextSoft,
              fontSize: 12,
            ),
          ),
        ),
        const SizedBox(width: 12),
        Expanded(
          child: Text(
            value,
            textAlign: TextAlign.right,
            style: const TextStyle(
              fontWeight: FontWeight.w600,
            ),
          ),
        ),
      ],
    );
  }
}


class _WireGuardAutoAccess {
  static const FlutterSecureStorage _secureStorage = FlutterSecureStorage();
  static const String _configKey = 'network_sentinel_wireguard_config';
  static const String _autoManagedKey =
      'network_sentinel_wireguard_auto_managed';

  static bool _inProgress = false;
  static bool _autoConnectEnabled = true;

  static void setAutoConnectEnabled(bool enabled) {
    _autoConnectEnabled = enabled;
  }

  static Future<bool> tryRecoverApiAccess() async {
    if (!_autoConnectEnabled || _inProgress) return false;
    _inProgress = true;

    try {
      final config = await _secureStorage.read(key: _configKey);
      if (config == null || config.trim().isEmpty) {
        return false;
      }

      final currentState = await _WireGuardBridge.status();
      if (currentState == 'up') {
        return true;
      }

      final newState = await _WireGuardBridge.connect(config);
      if (newState != 'up') {
        return false;
      }

      // Sentinel può spegnere automaticamente solo un tunnel che ha aperto
      // lui stesso tramite il fallback automatico.
      await _secureStorage.write(
        key: _autoManagedKey,
        value: 'true',
      );

      // Il backend può dichiarare il tunnel UP qualche istante prima
      // che il routing applicativo sia effettivamente utilizzabile.
      await Future<void>.delayed(const Duration(milliseconds: 900));
      return true;
    } on PlatformException {
      return false;
    } finally {
      _inProgress = false;
    }
  }

  static Future<void> markManualConnection() async {
    await _secureStorage.delete(key: _autoManagedKey);
  }

  static Future<void> clearOwnership() async {
    await _secureStorage.delete(key: _autoManagedKey);
  }

  static Future<bool> isAutoManaged() async {
    return await _secureStorage.read(key: _autoManagedKey) == 'true';
  }

  static Future<bool> disconnectIfAutoManaged() async {
    if (!await isAutoManaged()) {
      return false;
    }

    try {
      final state = await _WireGuardBridge.status();
      if (state == 'up') {
        final newState = await _WireGuardBridge.disconnect();
        if (newState != 'down') {
          return false;
        }
      }

      await clearOwnership();
      return true;
    } on PlatformException {
      return false;
    }
  }
}

class _WireGuardBridge {
  static const MethodChannel _channel =
      MethodChannel('it.fraido.network_sentinel/wireguard');

  static Future<Map<String, dynamic>?> pickConfigFile() async {
    final raw = await _channel.invokeMethod<dynamic>('pickConfigFile');
    if (raw == null) return null;
    return Map<String, dynamic>.from(raw as Map);
  }

  static Future<Map<String, dynamic>> validateConfig(String config) async {
    final raw = await _channel.invokeMethod<dynamic>(
      'validateConfig',
      <String, dynamic>{'config': config},
    );
    return Map<String, dynamic>.from(raw as Map);
  }

  static Future<String> status() async {
    final value = await _channel.invokeMethod<String>('status');
    return value ?? 'unknown';
  }

  static Future<String> connect(String config) async {
    final value = await _channel.invokeMethod<String>(
      'connect',
      <String, dynamic>{'config': config},
    );
    return value ?? 'unknown';
  }

  static Future<String> disconnect() async {
    final value = await _channel.invokeMethod<String>('disconnect');
    return value ?? 'unknown';
  }
}

class _WireGuardPage extends StatefulWidget {
  const _WireGuardPage();

  @override
  State<_WireGuardPage> createState() => _WireGuardPageState();
}

class _WireGuardPageState extends State<_WireGuardPage> {
  static const FlutterSecureStorage _secureStorage = FlutterSecureStorage();
  static const String _configKey = 'network_sentinel_wireguard_config';
  static const String _configNameKey = 'network_sentinel_wireguard_config_name';

  bool _loading = true;
  bool _busy = false;
  bool _configured = false;
  String _state = 'unknown';
  String? _configName;
  String? _message;

  @override
  void initState() {
    super.initState();
    _refresh();
  }

  String get _stateLabel {
    return switch (_state) {
      'up' => 'Collegato',
      'down' => 'Disconnesso',
      'unknown' => 'Non verificabile',
      _ => _state,
    };
  }

  IconData get _stateIcon {
    return switch (_state) {
      'up' => Icons.vpn_lock,
      'down' => Icons.vpn_lock_outlined,
      _ => Icons.help_outline,
    };
  }

  Future<void> _refresh() async {
    try {
      final config = await _secureStorage.read(key: _configKey);
      final configName = await _secureStorage.read(key: _configNameKey);
      final state = await _WireGuardBridge.status();
      if (!mounted) return;
      setState(() {
        _configured = config != null && config.trim().isNotEmpty;
        _configName = configName;
        _state = state;
        _message = null;
        _loading = false;
      });
    } on PlatformException catch (e) {
      if (!mounted) return;
      setState(() {
        _state = 'unknown';
        _message = e.message ?? 'Stato WireGuard non disponibile.';
        _loading = false;
      });
    }
  }

  Future<void> _importConfig() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _message = null;
    });

    try {
      final picked = await _WireGuardBridge.pickConfigFile();
      if (picked == null) {
        if (mounted) setState(() => _busy = false);
        return;
      }

      final config = picked['content']?.toString().trim() ?? '';
      final fileName = picked['name']?.toString().trim();

      if (config.isEmpty) {
        throw const FormatException(
          'Il file selezionato è vuoto o non può essere letto.',
        );
      }

      final validation = await _WireGuardBridge.validateConfig(config);
      final valid = validation['valid'] == true;
      if (!valid) {
        throw FormatException(
          validation['message']?.toString() ??
              'Configurazione WireGuard non valida.',
        );
      }

      await _secureStorage.write(key: _configKey, value: config);
      await _secureStorage.write(
        key: _configNameKey,
        value: (fileName == null || fileName.isEmpty)
            ? 'Profilo WireGuard'
            : fileName,
      );

      if (!mounted) return;
      setState(() {
        _configured = true;
        _configName = (fileName == null || fileName.isEmpty)
            ? 'Profilo WireGuard'
            : fileName;
        _message = 'Configurazione importata e salvata in archivio protetto.';
        _busy = false;
      });
    } on PlatformException catch (e) {
      if (!mounted) return;
      setState(() {
        _message = e.message ?? 'Importazione WireGuard non riuscita.';
        _busy = false;
      });
    } on FormatException catch (e) {
      if (!mounted) return;
      setState(() {
        _message = e.message;
        _busy = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _message = 'Importazione non riuscita: $e';
        _busy = false;
      });
    }
  }

  Future<void> _connect() async {
    if (_busy) return;
    final config = await _secureStorage.read(key: _configKey);
    if (config == null || config.trim().isEmpty) {
      if (!mounted) return;
      setState(() => _message = 'Importa prima una configurazione WireGuard.');
      return;
    }

    setState(() {
      _busy = true;
      _message = 'Connessione WireGuard in corso…';
    });

    try {
      final state = await _WireGuardBridge.connect(config);
      if (state == 'up') {
        await _WireGuardAutoAccess.markManualConnection();
      }
      if (!mounted) return;
      setState(() {
        _state = state;
        _message = state == 'up'
            ? 'Tunnel WireGuard collegato.'
            : 'Il tunnel non risulta collegato.';
        _busy = false;
      });
    } on PlatformException catch (e) {
      if (!mounted) return;
      setState(() {
        _message = e.message ?? 'Connessione WireGuard non riuscita.';
        _busy = false;
      });
    }
  }

  Future<void> _disconnect() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _message = 'Disconnessione WireGuard in corso…';
    });

    try {
      final state = await _WireGuardBridge.disconnect();
      if (state == 'down') {
        await _WireGuardAutoAccess.clearOwnership();
      }
      if (!mounted) return;
      setState(() {
        _state = state;
        _message = state == 'down'
            ? 'Tunnel WireGuard disconnesso.'
            : 'Stato tunnel non atteso: $state';
        _busy = false;
      });
    } on PlatformException catch (e) {
      if (!mounted) return;
      setState(() {
        _message = e.message ?? 'Disconnessione WireGuard non riuscita.';
        _busy = false;
      });
    }
  }

  Future<void> _removeConfig() async {
    if (_busy || _state == 'up') return;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Rimuovere configurazione?'),
        content: const Text(
          'La configurazione WireGuard salvata localmente verrà eliminata. '
          'Il core Network Sentinel non viene modificato.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('ANNULLA'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('RIMUOVI'),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    await _secureStorage.delete(key: _configKey);
    await _secureStorage.delete(key: _configNameKey);
    if (!mounted) return;
    setState(() {
      _configured = false;
      _configName = null;
      _message = 'Configurazione WireGuard rimossa.';
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Accesso remoto'),
        actions: [
          IconButton(
            tooltip: 'Aggiorna stato',
            onPressed: _busy ? null : _refresh,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 110),
              children: [
                _SectionCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(
                            _stateIcon,
                            size: 28,
                            color: _state == 'up'
                                ? Theme.of(context).colorScheme.primary
                                : null,
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'WireGuard',
                                  style: Theme.of(context)
                                      .textTheme
                                      .titleMedium
                                      ?.copyWith(fontWeight: FontWeight.w700),
                                ),
                                const SizedBox(height: 3),
                                Text(
                                  _stateLabel,
                                  style: const TextStyle(color: kNsTextSoft),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 16),
                      _WireGuardInfoRow(
                        label: 'Configurazione',
                        value: _configured ? 'Configurata' : 'Non configurata',
                      ),
                      if (_configName != null) ...[
                        const SizedBox(height: 8),
                        _WireGuardInfoRow(
                          label: 'Profilo',
                          value: _configName!,
                        ),
                      ],
                      const SizedBox(height: 14),
                      const Text(
                        'WireGuard è un livello di accesso remoto dell’app. '
                        'Non modifica Event Monitor, notifiche, topologia o il core congelato.',
                        style: TextStyle(color: kNsTextSoft, fontSize: 12),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                _SectionCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      OutlinedButton.icon(
                        onPressed: _busy ? null : _importConfig,
                        icon: const Icon(Icons.file_open_outlined),
                        label: Text(
                          _configured
                              ? 'Sostituisci configurazione'
                              : 'Importa configurazione',
                        ),
                      ),
                      const SizedBox(height: 10),
                      FilledButton.icon(
                        onPressed:
                            _busy || !_configured || _state == 'up'
                                ? null
                                : _connect,
                        icon: const Icon(Icons.vpn_key_outlined),
                        label: const Text('Collega'),
                      ),
                      const SizedBox(height: 10),
                      OutlinedButton.icon(
                        onPressed:
                            _busy || _state != 'up' ? null : _disconnect,
                        icon: const Icon(Icons.link_off),
                        label: const Text('Scollega'),
                      ),
                      const SizedBox(height: 10),
                      TextButton.icon(
                        onPressed:
                            _busy || !_configured || _state == 'up'
                                ? null
                                : _removeConfig,
                        icon: const Icon(Icons.delete_outline),
                        label: const Text('Rimuovi configurazione'),
                      ),
                    ],
                  ),
                ),
                if (_busy) ...[
                  const SizedBox(height: 16),
                  const Center(child: CircularProgressIndicator()),
                ],
                if (_message != null) ...[
                  const SizedBox(height: 12),
                  _SectionCard(
                    child: Text(
                      _message!,
                      style: const TextStyle(color: kNsTextSoft),
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                const Text(
                  'Alpha 85: connessione manuale soltanto. '
                  'L’attivazione automatica quando l’API locale non è raggiungibile '
                  'verrà aggiunta solo dopo la verifica reale di questo foundation.',
                  style: TextStyle(color: kNsTextSoft, fontSize: 12),
                ),
              ],
            ),
    );
  }
}


class _SettingsPage extends StatefulWidget {
  final String apiUrl;
  final String apiKey;
  final String selectedMascotId;
  final String pushRegistrationStatus;
  final bool quietModeEnabled;
  final bool quietModeUpdating;
  final Future<void> Function(bool enabled) onQuietModeChanged;

  const _SettingsPage({
    required this.apiUrl,
    required this.apiKey,
    required this.selectedMascotId,
    required this.pushRegistrationStatus,
    required this.quietModeEnabled,
    required this.quietModeUpdating,
    required this.onQuietModeChanged,
  });

  @override
  State<_SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<_SettingsPage> {
  late final TextEditingController _apiController;
  late final TextEditingController _keyController;
  late String _selectedMascotId;
  late bool _quietModeEnabled;
  bool _quietModeUpdating = false;
  bool _obscureApiKey = true;

  @override
  void initState() {
    super.initState();
    _apiController = TextEditingController(text: widget.apiUrl);
    _keyController = TextEditingController(text: widget.apiKey);
    _selectedMascotId = widget.selectedMascotId;
    _quietModeEnabled = widget.quietModeEnabled;
    _quietModeUpdating = widget.quietModeUpdating;
  }

  @override
  void dispose() {
    _apiController.dispose();
    _keyController.dispose();
    super.dispose();
  }

  Map<String, String> _result() => <String, String>{
        'api_url': _apiController.text,
        'api_key': _keyController.text,
        'selected_mascot': _selectedMascotId,
      };

  Future<void> _changeQuietMode(bool enabled) async {
    if (_quietModeUpdating) return;
    setState(() => _quietModeUpdating = true);
    await widget.onQuietModeChanged(enabled);
    if (!mounted) return;
    setState(() {
      _quietModeEnabled = enabled;
      _quietModeUpdating = false;
    });
  }

  Widget _settingsCard({
    required String title,
    required IconData icon,
    required List<Widget> children,
  }) {
    return _SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, size: 22),
              const SizedBox(width: 10),
              Text(
                title,
                style: Theme.of(context).textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          ...children,
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final configured = _keyController.text.trim().isNotEmpty;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Impostazioni'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(_result()),
            child: const Text('SALVA'),
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 110),
        children: [
          _settingsCard(
            title: 'Connessione Sentinel',
            icon: Icons.hub_outlined,
            children: [
              TextField(
                controller: _apiController,
                keyboardType: TextInputType.url,
                decoration: const InputDecoration(
                  labelText: 'Indirizzo API',
                  hintText: 'http://192.168.10.150:8088',
                ),
                onChanged: (_) => setState(() {}),
              ),
              const SizedBox(height: 14),
              TextField(
                controller: _keyController,
                obscureText: _obscureApiKey,
                enableSuggestions: false,
                autocorrect: false,
                decoration: InputDecoration(
                  labelText: 'Chiave API',
                  suffixIcon: IconButton(
                    tooltip: _obscureApiKey ? 'Mostra chiave' : 'Nascondi chiave',
                    onPressed: () => setState(() {
                      _obscureApiKey = !_obscureApiKey;
                    }),
                    icon: Icon(
                      _obscureApiKey
                          ? Icons.visibility_outlined
                          : Icons.visibility_off_outlined,
                    ),
                  ),
                ),
                onChanged: (_) => setState(() {}),
              ),
              const SizedBox(height: 8),
              const Text(
                'Questi dati restano memorizzati localmente nell’app. Le chiavi dei servizi backend non vengono mostrate qui.',
                style: TextStyle(color: kNsTextSoft, fontSize: 12),
              ),
            ],
          ),
          const SizedBox(height: 12),
          _settingsCard(
            title: 'Interfaccia',
            icon: Icons.palette_outlined,
            children: [
              DropdownButtonFormField<String>(
                value: _selectedMascotId,
                isExpanded: true,
                decoration: const InputDecoration(
                  labelText: 'Personaggio interfaccia',
                ),
                items: kMascotProfiles
                    .map(
                      (profile) => DropdownMenuItem<String>(
                        value: profile.id,
                        child: Text(
                          profile.label,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    )
                    .toList(),
                onChanged: (value) {
                  if (value == null) return;
                  setState(() => _selectedMascotId = value);
                },
              ),
              const SizedBox(height: 8),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                secondary: const Icon(Icons.nightlight_round),
                title: const Text('Modalità notturna'),
                subtitle: const Text(
                  'Silenzia Telegram e Android mantenendo monitoraggio ed eventi attivi.',
                ),
                value: _quietModeEnabled,
                onChanged: _quietModeUpdating ? null : _changeQuietMode,
              ),
            ],
          ),
          const SizedBox(height: 12),
          _settingsCard(
            title: 'Notifiche e sicurezza',
            icon: Icons.notifications_active_outlined,
            children: [
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(
                  widget.pushRegistrationStatus ==
                          'Telefono registrato su Firebase'
                      ? Icons.notifications_active_outlined
                      : Icons.notifications_none_outlined,
                ),
                title: const Text('Notifiche push Android'),
                subtitle: Text(widget.pushRegistrationStatus),
              ),
              const SizedBox(height: 6),
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: configured
                      ? () => Navigator.of(context).push(
                            MaterialPageRoute<void>(
                              builder: (_) => _NotificationCenterPage(
                                apiUrl: widget.apiUrl,
                                apiKey: widget.apiKey,
                              ),
                            ),
                          )
                      : null,
                  icon: const Icon(Icons.tune),
                  label: const Text('Centro notifiche'),
                ),
              ),
              const SizedBox(height: 8),
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: () => Navigator.of(context).push(
                    MaterialPageRoute<void>(
                      builder: (_) => const _AppSecurityPage(),
                    ),
                  ),
                  icon: const Icon(Icons.fingerprint),
                  label: const Text('Sicurezza app'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          _settingsCard(
            title: 'Accesso remoto',
            icon: Icons.vpn_key_outlined,
            children: [
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.vpn_lock_outlined),
                title: const Text('WireGuard'),
                subtitle: const Text(
                  'Importa un profilo e collega il tunnel manualmente.',
                ),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => const _WireGuardPage(),
                  ),
                ),
              ),
              const SizedBox(height: 6),
              const Text(
                'Foundation manuale: nessun automatismo di fallback è ancora attivo.',
                style: TextStyle(color: kNsTextSoft, fontSize: 12),
              ),
            ],
          ),
          const SizedBox(height: 12),
          _settingsCard(
            title: 'Sistema',
            icon: Icons.admin_panel_settings_outlined,
            children: [
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: configured
                      ? () => Navigator.of(context).push(
                            MaterialPageRoute<void>(
                              builder: (_) => _BackupPage(
                                apiUrl: widget.apiUrl,
                                apiKey: widget.apiKey,
                              ),
                            ),
                          )
                      : null,
                  icon: const Icon(Icons.backup_outlined),
                  label: const Text('Backup sistema'),
                ),
              ),
              const SizedBox(height: 8),
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: configured
                      ? () => Navigator.of(context).push(
                            MaterialPageRoute<void>(
                              builder: (_) => _SystemInfoPage(
                                apiUrl: widget.apiUrl,
                                apiKey: widget.apiKey,
                              ),
                            ),
                          )
                      : null,
                  icon: const Icon(Icons.info_outline),
                  label: const Text('Informazioni sistema'),
                ),
              ),
              const SizedBox(height: 8),
              const Text(
                'Ripristino backup, rotazione password e chiavi resteranno fuori dall’app mobile e saranno demandati al pannello amministrativo web.',
                style: TextStyle(color: kNsTextSoft, fontSize: 12),
              ),
            ],
          ),
        ],
      ),
    );
  }
}

class _BackupPage extends StatefulWidget {
  const _BackupPage({
    required this.apiUrl,
    required this.apiKey,
  });

  final String apiUrl;
  final String apiKey;

  @override
  State<_BackupPage> createState() => _BackupPageState();
}

class _BackupPageState extends State<_BackupPage> {
  List<Map<String, dynamic>> _backups = <Map<String, dynamic>>[];
  Map<String, dynamic>? _status;
  Timer? _pollTimer;
  bool _loading = true;
  bool _creating = false;
  bool _apiTemporarilyUnavailable = false;
  String? _errorMessage;

  Map<String, String> get _headers => <String, String>{
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  bool get _backupRunning {
    final value = _status?['status']?.toString();
    return value == 'starting' || value == 'running';
  }

  @override
  void initState() {
    super.initState();
    _loadInitialData();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    super.dispose();
  }

  Future<void> _loadInitialData() async {
    setState(() {
      _loading = true;
      _errorMessage = null;
    });

    await Future.wait<void>(<Future<void>>[
      _loadBackups(),
      _loadStatus(),
    ]);

    if (!mounted) return;
    setState(() => _loading = false);
    if (_backupRunning) _startPolling();
  }

  Future<void> _loadBackups() async {
    try {
      final response = await http
          .get(
            Uri.parse('${widget.apiUrl}/api/v1/backups'),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 15));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      final items = decoded['items'] as List<dynamic>? ?? <dynamic>[];
      if (!mounted) return;
      setState(() {
        _backups = items
            .whereType<Map<String, dynamic>>()
            .map((item) => Map<String, dynamic>.from(item))
            .toList();
        _apiTemporarilyUnavailable = false;
      });
    } catch (error) {
      if (!mounted) return;
      if (_backupRunning || _creating) {
        setState(() => _apiTemporarilyUnavailable = true);
        return;
      }
      setState(() => _errorMessage = 'Elenco backup non disponibile: $error');
    }
  }

  Future<void> _loadStatus() async {
    try {
      final response = await http
          .get(
            Uri.parse('${widget.apiUrl}/api/v1/backups/status'),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 15));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      final wasRunning = _backupRunning;
      if (!mounted) return;
      setState(() {
        _status = decoded;
        _creating = false;
        _apiTemporarilyUnavailable = false;
        _errorMessage = null;
      });

      if (_backupRunning) {
        _startPolling();
      } else {
        _pollTimer?.cancel();
        _pollTimer = null;
        if (wasRunning || decoded['status'] == 'completed') {
          await _loadBackups();
        }
      }
    } catch (_) {
      if (!mounted) return;
      if (_backupRunning || _creating) {
        setState(() => _apiTemporarilyUnavailable = true);
        _startPolling();
      }
    }
  }

  void _startPolling() {
    if (_pollTimer?.isActive == true) return;
    _pollTimer = Timer.periodic(const Duration(seconds: 5), (_) {
      _loadStatus();
    });
  }

  Future<void> _createBackup() async {
    if (_backupRunning || _creating) return;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Creare un nuovo backup?'),
        content: const Text(
          'Durante l’operazione alcuni servizi, compresa l’API, saranno '
          'temporaneamente non raggiungibili. Il monitoraggio ripartirà '
          'automaticamente al termine.\n\n'
          'Da questa schermata non è possibile eseguire né cancellare backup. '
          'Il ripristino resta disponibile esclusivamente via SSH sul NAS.',
        ),
        actions: <Widget>[
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('ANNULLA'),
          ),
          FilledButton.icon(
            onPressed: () => Navigator.of(context).pop(true),
            icon: const Icon(Icons.backup_outlined),
            label: const Text('AVVIA BACKUP'),
          ),
        ],
      ),
    );

    if (confirmed != true) return;

    setState(() {
      _creating = true;
      _errorMessage = null;
      _apiTemporarilyUnavailable = false;
    });

    try {
      final response = await http
          .post(
            Uri.parse('${widget.apiUrl}/api/v1/backups'),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 20));

      if (response.statusCode != 202 && response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      final decoded = jsonDecode(response.body) as Map<String, dynamic>;
      if (!mounted) return;
      setState(() {
        _status = decoded;
        _creating = false;
      });
      _startPolling();
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _creating = false;
        _errorMessage = 'Avvio backup non riuscito: $error';
      });
    }
  }

  Future<void> _verifyBackup(Map<String, dynamic> backup) async {
    final id = backup['id']?.toString();
    if (id == null || id.isEmpty) return;

    showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (context) => const AlertDialog(
        content: Row(
          children: <Widget>[
            CircularProgressIndicator(),
            SizedBox(width: 18),
            Expanded(child: Text('Verifica checksum in corso…')),
          ],
        ),
      ),
    );

    try {
      final response = await http
          .get(
            Uri.parse('${widget.apiUrl}/api/v1/backups/$id'),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 60));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      final detail = jsonDecode(response.body) as Map<String, dynamic>;
      if (!mounted) return;
      Navigator.of(context).pop();
      await showDialog<void>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('Verifica backup'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Text(detail['filename']?.toString() ?? id),
              const SizedBox(height: 12),
              Row(
                children: <Widget>[
                  Icon(
                    detail['checksum_valid'] == true
                        ? Icons.verified_outlined
                        : Icons.error_outline,
                    color: detail['checksum_valid'] == true
                        ? kNsAccent
                        : kNsEmergencyAccent,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      detail['checksum_valid'] == true
                          ? 'Checksum SHA-256 valido.'
                          : 'Checksum non valido o non verificabile.',
                    ),
                  ),
                ],
              ),
            ],
          ),
          actions: <Widget>[
            TextButton(
              onPressed: () => Navigator.of(context).pop(),
              child: const Text('CHIUDI'),
            ),
          ],
        ),
      );
    } catch (error) {
      if (!mounted) return;
      Navigator.of(context).pop();
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Verifica non riuscita: $error')),
      );
    }
  }

  String _formatDate(dynamic value) {
    final parsed = DateTime.tryParse(value?.toString() ?? '');
    if (parsed == null) return 'Data non disponibile';
    final local = parsed.toLocal();
    String two(int number) => number.toString().padLeft(2, '0');
    return '${two(local.day)}/${two(local.month)}/${local.year} '
        '${two(local.hour)}:${two(local.minute)}';
  }

  String _formatSize(dynamic value) {
    final bytes = value is num ? value.toDouble() : 0.0;
    if (bytes <= 0) return 'Dimensione non disponibile';
    final megabytes = bytes / (1024 * 1024);
    return '${megabytes.toStringAsFixed(1)} MB';
  }

  Widget _buildStatusCard() {
    final status = _status?['status']?.toString() ?? 'idle';
    final running = _backupRunning || _creating;
    final completed = status == 'completed';
    final failed = status == 'failed';

    final icon = running
        ? Icons.sync
        : completed
            ? Icons.check_circle_outline
            : failed
                ? Icons.error_outline
                : Icons.backup_outlined;
    final color = running
        ? kNsNightAccent
        : completed
            ? kNsAccent
            : failed
                ? kNsEmergencyAccent
                : Colors.white70;
    final title = running
        ? 'Backup in corso'
        : completed
            ? 'Ultimo backup completato'
            : failed
                ? 'Ultimo backup non completato'
                : 'Servizio backup pronto';

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: <Widget>[
            Row(
              children: <Widget>[
                running
                    ? SizedBox(
                        width: 26,
                        height: 26,
                        child: CircularProgressIndicator(
                          strokeWidth: 2.5,
                          color: color,
                        ),
                      )
                    : Icon(icon, color: color, size: 28),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    title,
                    style: const TextStyle(
                      fontSize: 17,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
              ],
            ),
            if (_apiTemporarilyUnavailable) ...<Widget>[
              const SizedBox(height: 14),
              const Text(
                'L’API è temporaneamente non raggiungibile perché il backup '
                'sta copiando i dati in modo consistente. Il controllo '
                'continua automaticamente.',
                style: TextStyle(color: kNsTextSoft),
              ),
            ],
            if (_status?['message'] != null && !_apiTemporarilyUnavailable) ...<Widget>[
              const SizedBox(height: 10),
              Text(
                _status!['message'].toString(),
                style: const TextStyle(color: kNsTextSoft),
              ),
            ],
            if (_status?['started_at'] != null) ...<Widget>[
              const SizedBox(height: 10),
              Text(
                'Avvio: ${_formatDate(_status!['started_at'])}',
                style: const TextStyle(color: Colors.white70),
              ),
            ],
            if (_status?['finished_at'] != null) ...<Widget>[
              const SizedBox(height: 4),
              Text(
                'Fine: ${_formatDate(_status!['finished_at'])}',
                style: const TextStyle(color: Colors.white70),
              ),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Backup sistema'),
        actions: <Widget>[
          IconButton(
            tooltip: 'Aggiorna',
            onPressed: _loading ? null : _loadInitialData,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _loadInitialData,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16),
          children: <Widget>[
            _buildStatusCard(),
            const SizedBox(height: 12),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(18),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: <Widget>[
                    const Text(
                      'Backup controllato del NAS',
                      style: TextStyle(
                        fontSize: 17,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 8),
                    const Text(
                      'Crea un archivio della configurazione e dei dati '
                      'applicativi di Network Sentinel. InfluxDB include '
                      'l’export logico solo quando è stato predisposto '
                      'manualmente sul NAS.',
                      style: TextStyle(color: kNsTextSoft),
                    ),
                    const SizedBox(height: 16),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton.icon(
                        onPressed: _backupRunning || _creating
                            ? null
                            : _createBackup,
                        icon: const Icon(Icons.backup_outlined),
                        label: Text(
                          _backupRunning || _creating
                              ? 'BACKUP IN CORSO'
                              : 'CREA NUOVO BACKUP',
                        ),
                      ),
                    ),
                    const SizedBox(height: 10),
                    const Text(
                      'Ripristino e cancellazione non sono disponibili '
                      'dall’app. Il restore si esegue esclusivamente via SSH.',
                      style: TextStyle(
                        color: Colors.white60,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),
            ),
            if (_errorMessage != null) ...<Widget>[
              const SizedBox(height: 12),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: <Widget>[
                      const Icon(
                        Icons.error_outline,
                        color: kNsEmergencyAccent,
                      ),
                      const SizedBox(width: 12),
                      Expanded(child: Text(_errorMessage!)),
                    ],
                  ),
                ),
              ),
            ],
            const SizedBox(height: 22),
            Row(
              children: <Widget>[
                const Expanded(
                  child: Text(
                    'Archivi disponibili',
                    style: TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                ),
                Text(
                  '${_backups.length}',
                  style: const TextStyle(color: kNsTextSoft),
                ),
              ],
            ),
            const SizedBox(height: 10),
            if (_loading)
              const Padding(
                padding: EdgeInsets.all(24),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_backups.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(18),
                  child: Text('Nessun backup disponibile.'),
                ),
              )
            else
              ..._backups.map(
                (backup) => Card(
                  child: ListTile(
                    onTap: () => _verifyBackup(backup),
                    leading: const Icon(Icons.inventory_2_outlined),
                    title: Text(
                      backup['filename']?.toString() ?? 'Backup',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                    subtitle: Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Text(
                        '${_formatDate(backup['created_at'])}  •  '
                        '${_formatSize(backup['size_bytes'])}\n'
                        '${backup['checksum_file_present'] == true ? 'SHA-256 presente' : 'Checksum assente'}',
                      ),
                    ),
                    isThreeLine: true,
                    trailing: const Icon(Icons.verified_outlined),
                  ),
                ),
              ),
            const SizedBox(height: 24),
          ],
        ),
      ),
    );
  }
}

class _AppSecurityPage extends StatefulWidget {
  const _AppSecurityPage();

  @override
  State<_AppSecurityPage> createState() => _AppSecurityPageState();
}

class _AppSecurityPageState extends State<_AppSecurityPage> {
  static const _enabledKey = 'app_lock_enabled';
  static const _timeoutKey = 'app_lock_timeout_minutes';

  bool loading = true;
  bool enabled = true;
  int timeoutMinutes = 1;
  bool authenticationAvailable = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final preferences = await SharedPreferences.getInstance();
    final auth = LocalAuthentication();

    bool supported = false;
    try {
      supported = await auth.isDeviceSupported();
    } catch (_) {
      supported = false;
    }

    if (!mounted) return;
    setState(() {
      enabled = preferences.getBool(_enabledKey) ?? true;
      timeoutMinutes = preferences.getInt(_timeoutKey) ?? 1;
      authenticationAvailable = supported;
      loading = false;
    });
  }

  Future<void> _save() async {
    final preferences = await SharedPreferences.getInstance();
    await preferences.setBool(_enabledKey, enabled);
    await preferences.setInt(_timeoutKey, timeoutMinutes);

    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Impostazioni sicurezza salvate')),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Sicurezza app')),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
              children: [
                Card(
                  child: Column(
                    children: [
                      SwitchListTile(
                        secondary: const Icon(Icons.fingerprint),
                        title: const Text('Blocco applicazione'),
                        subtitle: Text(
                          authenticationAvailable
                              ? 'Impronta digitale o credenziale '
                                  'del telefono'
                              : 'Autenticazione sicura non disponibile',
                        ),
                        value: enabled,
                        onChanged: authenticationAvailable
                            ? (value) => setState(() => enabled = value)
                            : null,
                      ),
                      const Divider(height: 1),
                      ListTile(
                        leading: const Icon(Icons.timer_outlined),
                        title: const Text('Blocco dopo il background'),
                        subtitle: Text(
                          timeoutMinutes == 0
                              ? 'Immediato'
                              : 'Dopo $timeoutMinutes minuti',
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 16),
                        child: DropdownButtonFormField<int>(
                          initialValue: timeoutMinutes,
                          decoration: const InputDecoration(
                            labelText: 'Tempo di blocco',
                            border: OutlineInputBorder(),
                          ),
                          items: const [
                            DropdownMenuItem(
                              value: 0,
                              child: Text('Immediato'),
                            ),
                            DropdownMenuItem(
                              value: 1,
                              child: Text('1 minuto'),
                            ),
                            DropdownMenuItem(
                              value: 5,
                              child: Text('5 minuti'),
                            ),
                            DropdownMenuItem(
                              value: 15,
                              child: Text('15 minuti'),
                            ),
                            DropdownMenuItem(
                              value: 30,
                              child: Text('30 minuti'),
                            ),
                          ],
                          onChanged: enabled
                              ? (value) {
                                  if (value != null) {
                                    setState(
                                      () => timeoutMinutes = value,
                                    );
                                  }
                                }
                              : null,
                        ),
                      ),
                      const SizedBox(height: 16),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                const Card(
                  child: Padding(
                    padding: EdgeInsets.all(16),
                    child: Text(
                      'Network Sentinel non salva impronte, PIN o '
                      'sequenze. La verifica viene eseguita dal sistema '
                      'di sicurezza Android.',
                    ),
                  ),
                ),
              ],
            ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(16, 8, 16, 12),
        child: FilledButton.icon(
          onPressed: loading ? null : _save,
          icon: const Icon(Icons.save_outlined),
          label: const Padding(
            padding: EdgeInsets.symmetric(vertical: 13),
            child: Text('SALVA IMPOSTAZIONI'),
          ),
        ),
      ),
    );
  }
}

class _NotificationCenterPage extends StatefulWidget {
  const _NotificationCenterPage({
    required this.apiUrl,
    required this.apiKey,
  });

  final String apiUrl;
  final String apiKey;

  @override
  State<_NotificationCenterPage> createState() =>
      _NotificationCenterPageState();
}

class _NotificationCenterPageState
    extends State<_NotificationCenterPage> {
  bool loading = true;
  bool saving = false;
  String? errorMessage;

  Map<String, Map<String, bool>> settings = {
    'telegram': {
      'enabled': true,
      'devices': true,
      'services': true,
      'critical': true,
      'recovery': true,
      'info': true,
    },
    'fcm': {
      'enabled': true,
      'devices': true,
      'services': true,
      'critical': true,
      'recovery': true,
      'info': true,
    },
  };

  Map<String, String> get _headers => {
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
        'Content-Type': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      loading = true;
      errorMessage = null;
    });

    try {
      final response = await http
          .get(
            Uri.parse(
              '${widget.apiUrl}/api/v1/notification-settings',
            ),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 15));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      final decoded =
          jsonDecode(response.body) as Map<String, dynamic>;

      for (final channel in ['telegram', 'fcm']) {
        final source = decoded[channel] as Map<String, dynamic>? ?? {};
        for (final key in settings[channel]!.keys.toList()) {
          settings[channel]![key] = source[key] != false;
        }
      }

      if (!mounted) return;
      setState(() => loading = false);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        loading = false;
        errorMessage = error.toString();
      });
    }
  }

  Future<void> _save() async {
    setState(() {
      saving = true;
      errorMessage = null;
    });

    try {
      final response = await http
          .post(
            Uri.parse(
              '${widget.apiUrl}/api/v1/notification-settings',
            ),
            headers: _headers,
            body: jsonEncode(settings),
          )
          .timeout(const Duration(seconds: 15));

      if (response.statusCode != 200) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      if (!mounted) return;
      setState(() => saving = false);
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Impostazioni notifiche salvate'),
        ),
      );
    } catch (error) {
      if (!mounted) return;
      setState(() {
        saving = false;
        errorMessage = error.toString();
      });
    }
  }

  void _setChannel(String channel, bool value) {
    setState(() {
      settings[channel]!['enabled'] = value;
    });
  }

  void _setCategory(
    String channel,
    String category,
    bool value,
  ) {
    setState(() {
      settings[channel]![category] = value;
    });
  }

  Future<bool> _confirmCriticalDisable(
    String channel,
    bool value,
  ) async {
    if (value) return true;

    return await showDialog<bool>(
          context: context,
          builder: (context) => AlertDialog(
            title: const Text('Disabilitare gli eventi critici?'),
            content: Text(
              'Gli allarmi critici non verranno più inviati tramite '
              '${channel == 'telegram' ? 'Telegram' : 'l’app Android'}. '
              'Gli eventi continueranno comunque a essere registrati.',
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(context, false),
                child: const Text('ANNULLA'),
              ),
              FilledButton(
                onPressed: () => Navigator.pop(context, true),
                child: const Text('DISABILITA'),
              ),
            ],
          ),
        ) ??
        false;
  }

  Widget _channelCard({
    required String channel,
    required String title,
    required IconData icon,
  }) {
    final values = settings[channel]!;
    final enabled = values['enabled']!;

    return Card(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(8, 6, 8, 10),
        child: Column(
          children: [
            SwitchListTile(
              secondary: Icon(icon),
              title: Text(
                title,
                style: const TextStyle(fontWeight: FontWeight.w700),
              ),
              subtitle: Text(
                enabled
                    ? 'Canale operativo'
                    : 'Canale completamente disabilitato',
              ),
              value: enabled,
              onChanged: (value) => _setChannel(channel, value),
            ),
            const Divider(),
            _notificationSwitch(
              channel: channel,
              category: 'devices',
              title: 'Dispositivi',
              subtitle: 'Online e offline dei singoli apparati',
              enabled: enabled,
            ),
            _notificationSwitch(
              channel: channel,
              category: 'services',
              title: 'Servizi',
              subtitle: 'Anomalie dei servizi di Network Sentinel',
              enabled: enabled,
            ),
            _notificationSwitch(
              channel: channel,
              category: 'critical',
              title: 'Eventi critici',
              subtitle: 'Interruzioni e incidenti importanti',
              enabled: enabled,
              critical: true,
            ),
            _notificationSwitch(
              channel: channel,
              category: 'recovery',
              title: 'Ripristini e report',
              subtitle: 'Chiusura incidenti e report di ripristino',
              enabled: enabled,
            ),
            _notificationSwitch(
              channel: channel,
              category: 'info',
              title: 'Informazioni',
              subtitle: 'Eventi informativi e attività ordinarie',
              enabled: enabled,
            ),
          ],
        ),
      ),
    );
  }

  Widget _notificationSwitch({
    required String channel,
    required String category,
    required String title,
    required String subtitle,
    required bool enabled,
    bool critical = false,
  }) {
    return SwitchListTile(
      title: Text(title),
      subtitle: Text(subtitle),
      value: settings[channel]![category]!,
      onChanged: enabled
          ? (value) async {
              if (critical &&
                  !await _confirmCriticalDisable(channel, value)) {
                return;
              }
              _setCategory(channel, category, value);
            }
          : null,
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Centro notifiche'),
        actions: [
          IconButton(
            tooltip: 'Aggiorna',
            onPressed: loading ? null : _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 110),
              children: [
                Text(
                  'Canali e categorie',
                  style: Theme.of(context)
                      .textTheme
                      .headlineSmall
                      ?.copyWith(fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 6),
                const Text(
                  'Le modifiche vengono applicate al sistema sul NAS. '
                  'Gli eventi restano sempre registrati nel database.',
                ),
                if (errorMessage != null) ...[
                  const SizedBox(height: 12),
                  Card(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: Text(errorMessage!),
                    ),
                  ),
                ],
                const SizedBox(height: 12),
                _channelCard(
                  channel: 'telegram',
                  title: 'Telegram',
                  icon: Icons.send_outlined,
                ),
                const SizedBox(height: 10),
                _channelCard(
                  channel: 'fcm',
                  title: 'Notifiche app Android',
                  icon: Icons.notifications_active_outlined,
                ),
              ],
            ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(16, 8, 16, 12),
        child: FilledButton.icon(
          onPressed: saving || loading ? null : _save,
          icon: saving
              ? const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              : const Icon(Icons.save_outlined),
          label: const Padding(
            padding: EdgeInsets.symmetric(vertical: 13),
            child: Text('SALVA IMPOSTAZIONI'),
          ),
        ),
      ),
    );
  }
}



class _SystemInfoPage extends StatefulWidget {
  const _SystemInfoPage({
    required this.apiUrl,
    required this.apiKey,
  });

  final String apiUrl;
  final String apiKey;

  @override
  State<_SystemInfoPage> createState() => _SystemInfoPageState();
}

class _SystemInfoPageState extends State<_SystemInfoPage> {
  bool loading = true;
  String? errorMessage;
  Map<String, dynamic> health = {};
  Map<String, dynamic> hostStatus = {};
  Map<String, dynamic> topology = {};
  Map<String, dynamic> attention = {};
  Map<String, dynamic> coreReadiness = {};
  List<Map<String, dynamic>> devices = [];

  Map<String, String> get _headers => <String, String>{
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (!mounted) return;
    setState(() {
      loading = true;
      errorMessage = null;
    });
    try {
      final responses = await Future.wait([
        http.get(Uri.parse('${widget.apiUrl}/health')).timeout(const Duration(seconds: 12)),
        http.get(Uri.parse('${widget.apiUrl}/api/v1/sentinel-host-status'), headers: _headers).timeout(const Duration(seconds: 15)),
        http.get(Uri.parse('${widget.apiUrl}/api/v1/network-topology'), headers: _headers).timeout(const Duration(seconds: 15)),
        http.get(Uri.parse('${widget.apiUrl}/api/v1/event-log/attention-summary?reader_id=owner'), headers: _headers).timeout(const Duration(seconds: 15)),
        http.get(Uri.parse('${widget.apiUrl}/api/v1/devices'), headers: _headers).timeout(const Duration(seconds: 15)),
        http.get(Uri.parse('${widget.apiUrl}/api/v1/core-readiness'), headers: _headers).timeout(const Duration(seconds: 15)),
      ]);
      for (final response in responses) {
        if (response.statusCode != 200) {
          throw Exception('HTTP ${response.statusCode}: ${response.body}');
        }
      }
      final decodedDevices = jsonDecode(responses[4].body) as List<dynamic>;
      if (!mounted) return;
      setState(() {
        health = Map<String, dynamic>.from(jsonDecode(responses[0].body) as Map);
        hostStatus = Map<String, dynamic>.from(jsonDecode(responses[1].body) as Map);
        topology = Map<String, dynamic>.from(jsonDecode(responses[2].body) as Map);
        attention = Map<String, dynamic>.from(jsonDecode(responses[3].body) as Map);
        devices = decodedDevices.whereType<Map<String, dynamic>>().toList(growable: false);
        coreReadiness = Map<String, dynamic>.from(jsonDecode(responses[5].body) as Map);
        loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        loading = false;
        errorMessage = error.toString();
      });
    }
  }

  bool get _topologyComplete {
    final nodes = (topology['nodes'] as List?)
            ?.whereType<Map>()
            .map((item) => Map<String, dynamic>.from(item))
            .toList(growable: false) ??
        const <Map<String, dynamic>>[];
    final links = (topology['links'] as List?)
            ?.whereType<Map>()
            .map((item) => Map<String, dynamic>.from(item))
            .toList(growable: false) ??
        const <Map<String, dynamic>>[];
    final roots = nodes
        .where((node) => node['type']?.toString() == 'sentinel_host')
        .toList(growable: false);
    if (roots.length != 1) return false;
    final rootId = roots.first['id']?.toString();
    final hostLinked = links.any(
      (link) =>
          link['enabled'] != false &&
          link['from_node']?.toString() == rootId &&
          link['to_port'] != null,
    );
    final uncovered = devices.where((device) {
      if (device['registered'] != true) return false;
      if (device['is_sentinel_host'] == true) return false;
      return (device['attachment_type']?.toString() ?? 'none') == 'none';
    }).length;
    return hostLinked && uncovered == 0;
  }

  String _stateLabel(dynamic state) {
    switch (state?.toString().toLowerCase()) {
      case 'up':
        return 'Operativo';
      case 'warning':
        return 'Attenzione';
      case 'critical':
      case 'down':
        return 'Critico';
      default:
        return 'Non verificabile';
    }
  }

  Color _stateColor(BuildContext context, dynamic state) {
    switch (state?.toString().toLowerCase()) {
      case 'up':
        return kNsAccent;
      case 'warning':
        return kNsWarningAccent;
      case 'critical':
      case 'down':
        return kNsCriticalAccent;
      default:
        return Theme.of(context).colorScheme.onSurfaceVariant;
    }
  }

  Widget _row(String label, String value, {Color? valueColor}) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            flex: 5,
            child: Text(label, style: const TextStyle(fontWeight: FontWeight.w600)),
          ),
          const SizedBox(width: 12),
          Expanded(
            flex: 6,
            child: Text(value, style: TextStyle(color: valueColor), textAlign: TextAlign.right),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final runtime = hostStatus['runtime'] is Map
        ? Map<String, dynamic>.from(hostStatus['runtime'] as Map)
        : <String, dynamic>{};
    final watchdog = hostStatus['external_watchdog'] is Map
        ? Map<String, dynamic>.from(hostStatus['external_watchdog'] as Map)
        : <String, dynamic>{};
    final runtimeState = runtime['state']?.toString() ?? 'unknown';
    final watchdogState = watchdog['state']?.toString() ?? 'unknown';
    final activeCritical = attention['active_critical_total'] is num
        ? (attention['active_critical_total'] as num).toInt()
        : 0;

    return Scaffold(
      appBar: AppBar(
        title: const Text('Informazioni sistema'),
        actions: [
          IconButton(
            tooltip: 'Aggiorna',
            onPressed: loading ? null : _load,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 110),
                children: [
                  if (errorMessage != null)
                    _SectionCard(
                      child: Text('Dati non disponibili: $errorMessage'),
                    ),
                  _SectionCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.verified_outlined),
                            const SizedBox(width: 10),
                            Text('Versioni', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                          ],
                        ),
                        const SizedBox(height: 10),
                        _row('App Android', kSentinelAppVersion),
                        _row('Sentinel API', health['version']?.toString() ?? 'Non disponibile'),
                        _row(
                          'Event Monitor',
                          ((coreReadiness['versions'] as Map?)?['event_monitor']?.toString().trim().isNotEmpty ?? false)
                              ? (coreReadiness['versions'] as Map)['event_monitor'].toString()
                              : (runtimeState == 'up' ? 'Operativo · versione non esposta' : _stateLabel(runtimeState)),
                          valueColor: _stateColor(context, runtimeState),
                        ),
                        _row(
                          'Collector FRITZ!Box',
                          ((coreReadiness['versions'] as Map?)?['collector']?.toString().trim().isNotEmpty ?? false)
                              ? (coreReadiness['versions'] as Map)['collector'].toString()
                              : 'Versione non esposta',
                        ),
                        const SizedBox(height: 8),
                        const Text(
                          'Le versioni vengono mostrate solo quando arrivano da una sorgente autorevole del componente.',
                          style: TextStyle(color: kNsTextSoft, fontSize: 12),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  _SectionCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.shield_outlined),
                            const SizedBox(width: 10),
                            Text('Stato core', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                          ],
                        ),
                        const SizedBox(height: 10),
                        _row('Piattaforma Sentinel', _stateLabel(runtimeState), valueColor: _stateColor(context, runtimeState)),
                        _row('Topologia', _topologyComplete ? 'Completa' : 'Da completare', valueColor: _topologyComplete ? kNsAccent : kNsWarningAccent),
                        _row('Watchdog esterno', watchdog['configured'] == true ? _stateLabel(watchdogState) : 'Non configurato', valueColor: _stateColor(context, watchdogState)),
                        _row('Criticità attive', '$activeCritical', valueColor: activeCritical > 0 ? kNsCriticalAccent : kNsAccent),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  _SectionCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.fact_check_outlined),
                            const SizedBox(width: 10),
                            Text('Prontezza core', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                          ],
                        ),
                        const SizedBox(height: 10),
                        _row(
                          'Configurazione core',
                          coreReadiness['configuration_ready'] == true ? 'Completa' : 'Da verificare',
                          valueColor: coreReadiness['configuration_ready'] == true ? kNsAccent : kNsWarningAccent,
                        ),
                        _row(
                          'Candidato al freeze',
                          coreReadiness['freeze_candidate'] == true ? 'Sì' : 'No',
                          valueColor: coreReadiness['freeze_candidate'] == true ? kNsAccent : kNsWarningAccent,
                        ),
                        _row(
                          'Autorità notifiche',
                          ((coreReadiness['notification_pipeline'] as Map?)?['authority']?.toString() == 'event_monitor')
                              ? 'Event Monitor'
                              : 'Non verificabile',
                        ),
                        _row(
                          'Telegram',
                          ((coreReadiness['notification_pipeline'] as Map?)?['telegram_configured'] == true)
                              ? 'Configurato'
                              : 'Non configurato',
                        ),
                        _row(
                          'Push Android',
                          ((coreReadiness['notification_pipeline'] as Map?)?['android_credentials_configured'] == true)
                              ? '${(coreReadiness['notification_pipeline'] as Map?)?['android_registered_devices'] ?? 0} destinatari'
                              : 'Non configurato',
                        ),
                        const SizedBox(height: 8),
                        const Text(
                          'Questo riepilogo è amministrativo: non genera warning o criticità e non sostituisce l’Event Monitor.',
                          style: TextStyle(color: kNsTextSoft, fontSize: 12),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  _SectionCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.account_tree_outlined),
                            const SizedBox(width: 10),
                            Text('Architettura operativa', style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                          ],
                        ),
                        const SizedBox(height: 10),
                        const Text(
                          'Le sorgenti producono stati tecnici. L’Event Monitor decide correlazione, severity e lifecycle. L’API espone e persiste. L’app visualizza e consente le azioni previste.',
                        ),
                        const SizedBox(height: 10),
                        const Text(
                          'Healthchecks.io resta un controllo esterno indipendente e non crea un secondo motore di allarme interno.',
                          style: TextStyle(color: kNsTextSoft),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
    );
  }
}

class _EventNavIcon extends StatelessWidget {
  const _EventNavIcon({required this.icon, required this.count});

  final IconData icon;
  final int count;

  @override
  Widget build(BuildContext context) {
    return Stack(
      clipBehavior: Clip.none,
      children: [
        Icon(icon),
        if (count > 0)
          Positioned(
            right: -10,
            top: -7,
            child: Container(
              constraints: const BoxConstraints(minWidth: 18, minHeight: 18),
              padding: const EdgeInsets.symmetric(horizontal: 5),
              decoration: BoxDecoration(
                color: Theme.of(context).colorScheme.error,
                borderRadius: BorderRadius.circular(10),
              ),
              alignment: Alignment.center,
              child: Text(
                count > 99 ? '99+' : '$count',
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 10,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ),
      ],
    );
  }
}


class _EventsReportsPage extends StatefulWidget {
  const _EventsReportsPage({
    required this.apiUrl,
    required this.apiKey,
    required this.onUnreadChanged,
    required this.onAttentionSummaryChanged,
  });

  final String apiUrl;
  final String apiKey;
  final ValueChanged<int> onUnreadChanged;
  final ValueChanged<Map<String, dynamic>> onAttentionSummaryChanged;

  @override
  State<_EventsReportsPage> createState() => _EventsReportsPageState();
}

class _EventsReportsPageState extends State<_EventsReportsPage> {
  List<Map<String, dynamic>> events = [];
  Map<String, dynamic> summary = {};

  bool loading = true;
  String? errorMessage;
  int selectedHours = 24;
  String selectedSeverity = 'TUTTI';
  bool showTechnicalEvents = false;
  bool showUnreadOnly = false;
  Map<String, dynamic> unreadSummary = {};
  static const String readerId = 'owner';

  Map<String, String> get _headers => <String, String>{
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  @override
  void initState() {
    super.initState();
    _loadEvents();
  }

  Future<void> _loadEvents() async {
    if (!mounted) return;

    setState(() {
      loading = true;
      errorMessage = null;
    });

    try {
      final severityQuery = selectedSeverity == 'TUTTI'
          ? ''
          : '&severity=${Uri.encodeQueryComponent(selectedSeverity)}';

      final unreadQuery = showUnreadOnly ? '&unread_only=true' : '';
      final responses = await Future.wait([
        http
            .get(
              Uri.parse(
                '${widget.apiUrl}/api/v1/event-log'
                '?limit=250&hours=$selectedHours$severityQuery'
                '&reader_id=$readerId$unreadQuery',
              ),
              headers: _headers,
            )
            .timeout(const Duration(seconds: 15)),
        http
            .get(
              Uri.parse(
                '${widget.apiUrl}/api/v1/event-log/summary'
                '?hours=$selectedHours',
              ),
              headers: _headers,
            )
            .timeout(const Duration(seconds: 15)),
        http
            .get(
              Uri.parse(
                '${widget.apiUrl}/api/v1/event-log/attention-summary'
                '?reader_id=$readerId',
              ),
              headers: _headers,
            )
            .timeout(const Duration(seconds: 15)),
      ]);

      if (responses[0].statusCode != 200) {
        throw Exception(
          'Eventi: HTTP ${responses[0].statusCode} - ${responses[0].body}',
        );
      }

      if (responses[1].statusCode != 200) {
        throw Exception(
          'Riepilogo: HTTP ${responses[1].statusCode} - ${responses[1].body}',
        );
      }

      if (responses[2].statusCode != 200) {
        throw Exception(
          'Non letti: HTTP ${responses[2].statusCode} - ${responses[2].body}',
        );
      }

      final decodedEvents = jsonDecode(responses[0].body) as List<dynamic>;
      final decodedSummary =
          jsonDecode(responses[1].body) as Map<String, dynamic>;
      final decodedUnread =
          jsonDecode(responses[2].body) as Map<String, dynamic>;

      if (!mounted) return;

      final allEvents = decodedEvents
          .whereType<Map<String, dynamic>>()
          .toList(growable: false);

      final visibleEvents = showTechnicalEvents
          ? allEvents
          : allEvents
              .where((event) => !_isHiddenTechnicalEvent(event))
              .toList(growable: false);

      setState(() {
        events = visibleEvents;
        summary = decodedSummary;
        unreadSummary = decodedUnread;
        loading = false;
      });
      final unreadTotal = decodedUnread['total'] is num
          ? (decodedUnread['total'] as num).toInt()
          : 0;
      widget.onUnreadChanged(unreadTotal);
      widget.onAttentionSummaryChanged(decodedUnread);
    } catch (error) {
      if (!mounted) return;

      setState(() {
        loading = false;
        errorMessage = error.toString();
      });
    }
  }

  String _formatDateTime(dynamic value) {
    if (value == null || value.toString().isEmpty) return '-';

    try {
      final parsed = DateTime.parse(value.toString()).toLocal();
      final day = parsed.day.toString().padLeft(2, '0');
      final month = parsed.month.toString().padLeft(2, '0');
      final hour = parsed.hour.toString().padLeft(2, '0');
      final minute = parsed.minute.toString().padLeft(2, '0');
      final second = parsed.second.toString().padLeft(2, '0');

      return '$day/$month/${parsed.year} $hour:$minute:$second';
    } catch (_) {
      return value.toString();
    }
  }

  String _formatDuration(dynamic value) {
    final seconds = value is num
        ? value.toInt()
        : int.tryParse(value?.toString() ?? '') ?? 0;

    if (seconds <= 0) return '-';

    final days = seconds ~/ 86400;
    final hours = (seconds % 86400) ~/ 3600;
    final minutes = (seconds % 3600) ~/ 60;
    final remainingSeconds = seconds % 60;

    final parts = <String>[];
    if (days > 0) parts.add('${days}g');
    if (hours > 0) parts.add('${hours}h');
    if (minutes > 0) parts.add('${minutes}m');
    if (remainingSeconds > 0 || parts.isEmpty) {
      parts.add('${remainingSeconds}s');
    }
    return parts.join(' ');
  }

  String _friendlySeverity(dynamic value) {
    return switch (value?.toString().toUpperCase()) {
      'CRITICO' => 'Critico',
      'ATTENZIONE' => 'Attenzione',
      'RIPRISTINO' => 'Ripristino',
      'INFO' => 'Informazione',
      final String other when other.isNotEmpty => other,
      _ => 'Evento',
    };
  }

  String _eventStatusLabel(Map<String, dynamic> event) {
    final severity = event['severity']?.toString().toUpperCase() ?? '';
    final lifecycle = event['lifecycle_status']?.toString().toLowerCase() ?? '';
    final acknowledged = event['acknowledged'] == true;
    if (severity == 'RIPRISTINO' || lifecycle == 'resolved') return 'Risolto';
    if (severity == 'CRITICO' && lifecycle == 'open') {
      return acknowledged ? 'Critico riconosciuto' : 'Critico attivo';
    }
    if (severity == 'ATTENZIONE' && lifecycle == 'open') return 'Attenzione attiva';
    if (severity == 'INFO') return 'Informazione';
    return _friendlySeverity(severity);
  }

  IconData _severityIcon(dynamic value) {
    return switch (value?.toString().toUpperCase()) {
      'CRITICO' => Icons.error_outline,
      'ATTENZIONE' => Icons.warning_amber_rounded,
      'RIPRISTINO' => Icons.check_circle_outline,
      _ => Icons.info_outline,
    };
  }

  Color _severityColor(BuildContext context, dynamic value) {
    return switch (value?.toString().toUpperCase()) {
      'CRITICO' => Theme.of(context).colorScheme.error,
      'ATTENZIONE' => Colors.orangeAccent,
      'RIPRISTINO' => Colors.greenAccent,
      _ => Theme.of(context).colorScheme.primary,
    };
  }

  String _friendlyEventType(dynamic value) {
    return switch (value?.toString()) {
      'system.monitoring_interrupted' || 'system.monitoring_interruption' =>
        'Interruzione generale del monitoraggio',
      'system.monitoring_restored' =>
        'Sistema di monitoraggio ripristinato',
      'device.state_changed' => 'Cambio stato dispositivo',
      'service.state_changed' => 'Cambio stato servizio',
      'notifier.started' => 'Servizio notifiche avviato',
      'event_monitor.started' => 'Monitor eventi avviato',
      'user_action.register_push_device' =>
        'Registrazione dispositivo per notifiche',
      'user_action.notification_settings_changed' =>
        'Impostazioni notifiche aggiornate',
      'user_action.wake_device' => 'Comando di accensione dispositivo',
      'user_action.internet_access_changed' =>
        'Modifica accesso Internet dispositivo',
      'user_action.emergency_mode_enabled' =>
        'Modalità emergenza attivata',
      'user_action.emergency_mode_disabled' =>
        'Modalità emergenza disattivata',
      final String other when other.isNotEmpty =>
        _humanizeTechnicalValue(other),
      _ => 'Evento Network Sentinel',
    };
  }

  String _eventTitle(Map<String, dynamic> event) {
    final title = event['title']?.toString().trim() ?? '';
    if (title.isNotEmpty) return title;

    final entityName = event['entity_name']?.toString().trim() ?? '';
    if (entityName.isNotEmpty) return entityName;
    return _friendlyEventType(event['event_type']);
  }

  String _eventMessage(Map<String, dynamic> event) {
    final message = event['message']?.toString().trim() ?? '';
    if (message.isNotEmpty) return message;

    final previous = event['previous_state']?.toString().trim() ?? '';
    final current = event['new_state']?.toString().trim() ?? '';
    final type = _friendlyEventType(event['event_type']);

    if (previous.isNotEmpty && current.isNotEmpty) {
      return '$type · ${_friendlyState(previous)} → ${_friendlyState(current)}';
    }
    if (current.isNotEmpty) {
      return '$type · stato attuale ${_friendlyState(current)}';
    }
    return type;
  }

  String _eventCategory(Map<String, dynamic> event) {
    return _friendlyEventCategory(event['category']);
  }

  int _severityCount(String severity) {
    final counts = summary['by_severity'];
    if (counts is! Map) return 0;
    final value = counts[severity];
    return value is num ? value.toInt() : 0;
  }

  int _unreadSeverityCount(String severity) {
    final counts = unreadSummary['by_severity'];
    if (counts is! Map) return 0;
    final value = counts[severity];
    return value is num ? value.toInt() : 0;
  }

  Future<void> _markEventRead(int eventId) async {
    final response = await http
        .post(
          Uri.parse('${widget.apiUrl}/api/v1/event-log/$eventId/read'),
          headers: <String, String>{
            ..._headers,
            'Content-Type': 'application/json',
          },
          body: jsonEncode(<String, dynamic>{'reader_id': readerId}),
        )
        .timeout(const Duration(seconds: 10));
    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw Exception('HTTP ${response.statusCode}: ${response.body}');
    }
  }

  Future<void> _markAllRead() async {
    try {
      final response = await http
          .post(
            Uri.parse('${widget.apiUrl}/api/v1/event-log/read-all'),
            headers: <String, String>{
              ..._headers,
              'Content-Type': 'application/json',
            },
            body: jsonEncode(<String, dynamic>{'reader_id': readerId}),
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }
      await _loadEvents();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Tutti gli eventi sono stati segnati come letti.')),
      );
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Operazione non riuscita: $error')),
      );
    }
  }

  Future<void> _openEventDetail(Map<String, dynamic> event) async {
    final eventId = event['id'];
    Map<String, dynamic> fullEvent = event;

    if (eventId != null) {
      try {
        final response = await http
            .get(
              Uri.parse(
                '${widget.apiUrl}/api/v1/event-log/$eventId'
                '?reader_id=$readerId',
              ),
              headers: _headers,
            )
            .timeout(const Duration(seconds: 10));

        if (response.statusCode == 200) {
          fullEvent =
              jsonDecode(response.body) as Map<String, dynamic>;
        }
      } catch (_) {
        // Il riepilogo già caricato resta sufficiente per aprire il dettaglio.
      }
    }

    if (eventId is num && event['is_read'] != true) {
      try {
        await _markEventRead(eventId.toInt());
        event['is_read'] = true;
        final currentUnread = unreadSummary['total'] is num
            ? (unreadSummary['total'] as num).toInt()
            : 0;
        final nextUnread = currentUnread > 0 ? currentUnread - 1 : 0;
        if (mounted) {
          setState(() {
            unreadSummary = <String, dynamic>{
              ...unreadSummary,
              'total': nextUnread,
            };
          });
          widget.onUnreadChanged(nextUnread);
        }
      } catch (_) {
        // Il dettaglio resta consultabile anche se il flag di lettura fallisce.
      }
    }

    if (!mounted) return;

    await Navigator.of(context).push<void>(
      MaterialPageRoute<void>(
        builder: (context) => _EventDetailPage(
          event: fullEvent,
          apiUrl: widget.apiUrl,
          apiKey: widget.apiKey,
          readerId: readerId,
        ),
      ),
    );
    await _loadEvents();
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _loadEvents,
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          Text(
            'Eventi e report',
            style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                  fontWeight: FontWeight.w700,
                ),
          ),
          const SizedBox(height: 4),
          Text(
            'Cronologia centralizzata di eventi, incidenti e ripristini.',
            style: Theme.of(context).textTheme.bodyMedium,
          ),
          const SizedBox(height: 16),
          _EventSummaryGrid(
            total: summary['total'] is num
                ? (summary['total'] as num).toInt()
                : 0,
            critical: _severityCount('CRITICO'),
            warnings: _severityCount('ATTENZIONE'),
            recoveries: _severityCount('RIPRISTINO'),
          ),
          const SizedBox(height: 16),
          _SectionCard(
            highlight: _attentionLevelFromSummary(unreadSummary) != 'none',
            borderColor: _attentionLevelFromSummary(unreadSummary) != 'none'
                ? _attentionAccent(_attentionLevelFromSummary(unreadSummary))
                    .withValues(alpha: 0.34)
                : null,
            glowColor: _attentionLevelFromSummary(unreadSummary) != 'none'
                ? _attentionAccent(_attentionLevelFromSummary(unreadSummary))
                : null,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(
                      Icons.mark_email_unread_outlined,
                      color: Theme.of(context).colorScheme.primary,
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        'Eventi non letti',
                        style: Theme.of(context).textTheme.titleMedium?.copyWith(
                              fontWeight: FontWeight.w700,
                            ),
                      ),
                    ),
                    Text(
                      '${unreadSummary['total'] is num ? (unreadSummary['total'] as num).toInt() : 0}',
                      style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                            fontWeight: FontWeight.w800,
                            color: Theme.of(context).colorScheme.primary,
                          ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    _AttentionStatusChip(
                      label: _attentionLabel(_attentionLevelFromSummary(unreadSummary)),
                      accent: _attentionLevelFromSummary(unreadSummary) == 'none'
                          ? Theme.of(context).colorScheme.primary
                          : _attentionAccent(_attentionLevelFromSummary(unreadSummary)),
                      icon: _attentionLevelFromSummary(unreadSummary) == 'critical'
                          ? Icons.crisis_alert_outlined
                          : _attentionLevelFromSummary(unreadSummary) == 'warning'
                              ? Icons.warning_amber_rounded
                              : Icons.check_circle_outline,
                    ),
                    _AttentionStatusChip(
                      label: '${_unreadSeverityCount('CRITICO')} critici',
                      accent: Theme.of(context).colorScheme.error,
                      icon: Icons.error_outline,
                    ),
                    if ((unreadSummary['active_critical_unacknowledged_total'] as num?)
                            ?.toInt() != null &&
                        (unreadSummary['active_critical_unacknowledged_total'] as num)
                                .toInt() >
                            0)
                      _AttentionStatusChip(
                        label:
                            '${(unreadSummary['active_critical_unacknowledged_total'] as num).toInt()} critici da riconoscere',
                        accent: Theme.of(context).colorScheme.error,
                        icon: Icons.notification_important_outlined,
                      ),
                    if ((unreadSummary['active_critical_acknowledged_total'] as num?)
                            ?.toInt() != null &&
                        (unreadSummary['active_critical_acknowledged_total'] as num)
                                .toInt() >
                            0)
                      _AttentionStatusChip(
                        label:
                            '${(unreadSummary['active_critical_acknowledged_total'] as num).toInt()} critici riconosciuti',
                        accent: Theme.of(context).colorScheme.primary,
                        icon: Icons.verified_outlined,
                      ),
                    _AttentionStatusChip(
                      label: '${_unreadSeverityCount('ATTENZIONE')} attenzione',
                      accent: kNsWarningAccent,
                      icon: Icons.warning_amber_rounded,
                    ),
                    _AttentionStatusChip(
                      label: '${_unreadSeverityCount('RIPRISTINO')} ripristini',
                      accent: Colors.greenAccent,
                      icon: Icons.check_circle_outline,
                    ),
                  ],
                ),
                if ((unreadSummary['hidden_unread_excluded'] as num?)?.toInt() != null &&
                    (unreadSummary['hidden_unread_excluded'] as num).toInt() > 0) ...[
                  const SizedBox(height: 10),
                  Text(
                    '${(unreadSummary['hidden_unread_excluded'] as num).toInt()} eventi informativi interni sono esclusi dal conteggio dei non letti.',
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(
                          color: kNsTextSoft,
                        ),
                  ),
                ],
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    OutlinedButton.icon(
                      onPressed: () {
                        setState(() => showUnreadOnly = true);
                        _loadEvents();
                      },
                      icon: const Icon(Icons.filter_alt_outlined),
                      label: const Text('MOSTRA NON LETTI'),
                    ),
                    FilledButton.tonalIcon(
                      onPressed: (unreadSummary['total'] is num &&
                              (unreadSummary['total'] as num).toInt() > 0)
                          ? _markAllRead
                          : null,
                      icon: const Icon(Icons.done_all),
                      label: const Text('SEGNA TUTTI COME LETTI'),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          _SectionCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Filtri',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    ChoiceChip(
                      label: const Text('24 ore'),
                      selected: selectedHours == 24,
                      onSelected: (_) {
                        setState(() => selectedHours = 24);
                        _loadEvents();
                      },
                    ),
                    ChoiceChip(
                      label: const Text('7 giorni'),
                      selected: selectedHours == 168,
                      onSelected: (_) {
                        setState(() => selectedHours = 168);
                        _loadEvents();
                      },
                    ),
                    ChoiceChip(
                      label: const Text('30 giorni'),
                      selected: selectedHours == 720,
                      onSelected: (_) {
                        setState(() => selectedHours = 720);
                        _loadEvents();
                      },
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Solo eventi non letti'),
                  subtitle: const Text('Gli eventi letti restano nella cronologia'),
                  value: showUnreadOnly,
                  onChanged: (value) {
                    setState(() => showUnreadOnly = value);
                    _loadEvents();
                  },
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: const Text('Mostra eventi tecnici'),
                  subtitle: const Text(
                    'Avvii, batch e registrazioni interne. Le conseguenze correlate restano nella diagnostica dell’incidente.',
                  ),
                  value: showTechnicalEvents,
                  onChanged: (value) {
                    setState(() => showTechnicalEvents = value);
                    _loadEvents();
                  },
                ),
                const SizedBox(height: 8),
                DropdownButtonFormField<String>(
                  initialValue: selectedSeverity,
                  decoration: const InputDecoration(
                    labelText: 'Livello',
                    border: OutlineInputBorder(),
                  ),
                  items: const [
                    DropdownMenuItem(
                      value: 'TUTTI',
                      child: Text('Tutti i livelli'),
                    ),
                    DropdownMenuItem(
                      value: 'CRITICO',
                      child: Text('Critico'),
                    ),
                    DropdownMenuItem(
                      value: 'ATTENZIONE',
                      child: Text('Attenzione'),
                    ),
                    DropdownMenuItem(
                      value: 'RIPRISTINO',
                      child: Text('Ripristino'),
                    ),
                    DropdownMenuItem(
                      value: 'INFO',
                      child: Text('Informazione'),
                    ),
                  ],
                  onChanged: (value) {
                    if (value == null) return;
                    setState(() => selectedSeverity = value);
                    _loadEvents();
                  },
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          if (loading)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 48),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (errorMessage != null)
            _SectionCard(
              child: Column(
                children: [
                  const Icon(Icons.cloud_off_outlined, size: 44),
                  const SizedBox(height: 12),
                  Text(
                    'Impossibile caricare il registro eventi',
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 8),
                  Text(
                    errorMessage!,
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: _loadEvents,
                    icon: const Icon(Icons.refresh),
                    label: const Text('RIPROVA'),
                  ),
                ],
              ),
            )
          else if (events.isEmpty)
            const _SectionCard(
              child: Padding(
                padding: EdgeInsets.symmetric(vertical: 22),
                child: Column(
                  children: [
                    Icon(Icons.inbox_outlined, size: 42),
                    SizedBox(height: 10),
                    Text('Nessun evento per i filtri selezionati.'),
                  ],
                ),
              ),
            )
          else
            ...events.map(
              (event) => Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Card(
                  child: InkWell(
                    borderRadius: BorderRadius.circular(12),
                    onTap: () => _openEventDetail(event),
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Container(
                            width: 46,
                            height: 46,
                            decoration: BoxDecoration(
                              color: _severityColor(
                                context,
                                event['severity'],
                              ).withValues(alpha: 0.14),
                              shape: BoxShape.circle,
                              border: Border.all(
                                color: _severityColor(
                                  context,
                                  event['severity'],
                                ).withValues(alpha: 0.24),
                              ),
                            ),
                            child: Icon(
                              _severityIcon(event['severity']),
                              color: _severityColor(
                                context,
                                event['severity'],
                              ),
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Wrap(
                                  crossAxisAlignment: WrapCrossAlignment.center,
                                  spacing: 8,
                                  runSpacing: 6,
                                  children: [
                                    if (event['is_read'] != true)
                                      Container(
                                        width: 8,
                                        height: 8,
                                        decoration: BoxDecoration(
                                          color: Theme.of(context).colorScheme.primary,
                                          shape: BoxShape.circle,
                                        ),
                                      ),
                                    _EventTag(
                                      label: _eventStatusLabel(event),
                                      color: _severityColor(context, event['severity']),
                                    ),
                                    _EventTag(
                                      label: _eventCategory(event),
                                      color: Colors.white70,
                                    ),
                                    if ((event['attention_level']?.toString() ?? '').isNotEmpty &&
                                        _normalizeAttentionLevel(event['attention_level']) != 'none')
                                      _EventTag(
                                        label: _attentionLabel(event['attention_level']),
                                        color: _attentionAccent(
                                          _normalizeAttentionLevel(event['attention_level']),
                                        ),
                                      ),
                                  ],
                                ),
                                const SizedBox(height: 8),
                                Text(
                                  _eventTitle(event),
                                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                        fontWeight: FontWeight.w700,
                                      ),
                                ),
                                const SizedBox(height: 6),
                                Text(
                                  _eventMessage(event),
                                  maxLines: 3,
                                  overflow: TextOverflow.ellipsis,
                                  style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                                        color: Colors.white.withValues(alpha: 0.88),
                                        height: 1.3,
                                      ),
                                ),
                                const SizedBox(height: 10),
                                Wrap(
                                  spacing: 12,
                                  runSpacing: 6,
                                  children: [
                                    _EventMetadata(
                                      icon: Icons.schedule,
                                      value: _formatDateTime(
                                        event['occurred_at'],
                                      ),
                                    ),
                                    if (event['entity_name']?.toString().trim().isNotEmpty ?? false)
                                      _EventMetadata(
                                        icon: Icons.memory_outlined,
                                        value: event['entity_name'].toString(),
                                      ),
                                    if ((event['duration_seconds'] as num?)?.toInt() != null)
                                      _EventMetadata(
                                        icon: Icons.timer_outlined,
                                        value: _formatDuration(
                                          event['duration_seconds'],
                                        ),
                                      ),
                                    if ((event['notification_policy']?.toString() ?? '') ==
                                        'suppressed_by_recovery')
                                      const _EventMetadata(
                                        icon: Icons.notifications_off_outlined,
                                        value: 'Notifica singola soppressa',
                                      ),
                                  ],
                                ),
                              ],
                            ),
                          ),
                          const SizedBox(width: 4),
                          const Icon(Icons.chevron_right),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _AttentionStatusChip extends StatelessWidget {
  const _AttentionStatusChip({
    required this.label,
    required this.accent,
    required this.icon,
  });

  final String label;
  final Color accent;
  final IconData icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
      decoration: BoxDecoration(
        color: accent.withValues(alpha: 0.14),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: accent.withValues(alpha: 0.30)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 15, color: accent),
          const SizedBox(width: 6),
          Text(
            label,
            style: TextStyle(
              color: accent,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

class _OverviewAttentionBanner extends StatelessWidget {
  const _OverviewAttentionBanner({
    required this.attentionLevel,
    required this.unreadCount,
    required this.hiddenExcluded,
  });

  final String attentionLevel;
  final int unreadCount;
  final int hiddenExcluded;

  @override
  Widget build(BuildContext context) {
    final accent = _attentionAccent(attentionLevel);
    final label = attentionLevel == 'critical'
        ? 'Controllo immediato consigliato'
        : 'Apri il registro eventi per i dettagli';

    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: accent.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: accent.withValues(alpha: 0.26)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            unreadCount == 1
                ? '1 evento richiede attenzione'
                : '$unreadCount eventi richiedono attenzione',
            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                  fontWeight: FontWeight.w700,
                  color: accent,
                ),
          ),
          const SizedBox(height: 4),
          Text(label),
          if (hiddenExcluded > 0) ...[
            const SizedBox(height: 6),
            Text(
              '$hiddenExcluded eventi informativi interni sono nascosti e non influiscono sul contatore.',
              style: Theme.of(context).textTheme.bodySmall?.copyWith(
                    color: kNsTextSoft,
                  ),
            ),
          ],
        ],
      ),
    );
  }
}

class _EventTag extends StatelessWidget {
  const _EventTag({
    required this.label,
    required this.color,
  });

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withValues(alpha: 0.22)),
      ),
      child: Text(
        label,
        style: TextStyle(
          color: color,
          fontSize: 12,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }
}

class _EventSummaryGrid extends StatelessWidget {
  const _EventSummaryGrid({
    required this.total,
    required this.critical,
    required this.warnings,
    required this.recoveries,
  });

  final int total;
  final int critical;
  final int warnings;
  final int recoveries;

  @override
  Widget build(BuildContext context) {
    final cards = <({String label, int value, IconData icon})>[
      (label: 'Totali', value: total, icon: Icons.receipt_long_outlined),
      (label: 'Critici', value: critical, icon: Icons.error_outline),
      (
        label: 'Attenzione',
        value: warnings,
        icon: Icons.warning_amber_rounded,
      ),
      (
        label: 'Ripristini',
        value: recoveries,
        icon: Icons.check_circle_outline,
      ),
    ];

    return GridView.builder(
      itemCount: cards.length,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
        crossAxisCount: 2,
        crossAxisSpacing: 10,
        mainAxisSpacing: 10,
        childAspectRatio: 1.9,
      ),
      itemBuilder: (context, index) {
        final item = cards[index];
        return Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              children: [
                Icon(item.icon, size: 30),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        item.value.toString(),
                        style:
                            Theme.of(context).textTheme.headlineSmall?.copyWith(
                                  fontWeight: FontWeight.w800,
                                ),
                      ),
                      Text(item.label),
                    ],
                  ),
                ),
              ],
            ),
          ),
        );
      },
    );
  }
}

class _EventMetadata extends StatelessWidget {
  const _EventMetadata({
    required this.icon,
    required this.value,
  });

  final IconData icon;
  final String value;

  @override
  Widget build(BuildContext context) {
    return ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 250),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 15),
          const SizedBox(width: 4),
          Flexible(
            child: Text(
              value,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        ],
      ),
    );
  }
}

class _EventDetailPage extends StatefulWidget {
  const _EventDetailPage({
    required this.event,
    required this.apiUrl,
    required this.apiKey,
    required this.readerId,
  });

  final Map<String, dynamic> event;
  final String apiUrl;
  final String apiKey;
  final String readerId;

  @override
  State<_EventDetailPage> createState() => _EventDetailPageState();
}

class _EventDetailPageState extends State<_EventDetailPage> {
  late Map<String, dynamic> event;
  Map<String, dynamic> incidentContext = <String, dynamic>{};
  bool acknowledging = false;
  bool incidentLoading = false;

  @override
  void initState() {
    super.initState();
    event = Map<String, dynamic>.from(widget.event);
    if (!_isTechnicalAuditEvent) {
      _loadIncidentContext();
    }
  }

  Map<String, String> get _headers => <String, String>{
        'X-API-Key': widget.apiKey,
        'Accept': 'application/json',
      };

  String _formatDateTime(dynamic value) {
    if (value == null || value.toString().isEmpty) return '-';

    try {
      final parsed = DateTime.parse(value.toString()).toLocal();
      final day = parsed.day.toString().padLeft(2, '0');
      final month = parsed.month.toString().padLeft(2, '0');
      final hour = parsed.hour.toString().padLeft(2, '0');
      final minute = parsed.minute.toString().padLeft(2, '0');
      final second = parsed.second.toString().padLeft(2, '0');
      return '$day/$month/${parsed.year} $hour:$minute:$second';
    } catch (_) {
      return value.toString();
    }
  }

  String _formatDuration(dynamic value) {
    final seconds = value is num
        ? value.toInt()
        : int.tryParse(value?.toString() ?? '') ?? 0;
    if (seconds <= 0) return '-';

    final hours = seconds ~/ 3600;
    final minutes = (seconds % 3600) ~/ 60;
    final remainingSeconds = seconds % 60;

    final parts = <String>[];
    if (hours > 0) parts.add('${hours}h');
    if (minutes > 0) parts.add('${minutes}m');
    if (remainingSeconds > 0 || parts.isEmpty) {
      parts.add('${remainingSeconds}s');
    }
    return parts.join(' ');
  }

  String _value(dynamic value) {
    if (value == null) return '-';
    if (value is bool) return value ? 'Sì' : 'No';
    if (value is List) {
      return value.isEmpty ? '-' : value.join(', ');
    }
    if (value is Map) {
      if (value.isEmpty) return '-';
      return const JsonEncoder.withIndent('  ').convert(value);
    }
    final text = value.toString();
    return text.isEmpty ? '-' : text;
  }

  String _friendlyEventType(dynamic value) {
    return switch (value?.toString()) {
      'system.monitoring_interrupted' || 'system.monitoring_interruption' =>
        'Interruzione generale del monitoraggio',
      'system.monitoring_restored' =>
        'Sistema di monitoraggio ripristinato',
      'device.state_changed' => 'Cambio stato dispositivo',
      'service.state_changed' => 'Cambio stato servizio',
      'notifier.started' => 'Servizio notifiche avviato',
      'event_monitor.started' => 'Monitor eventi avviato',
      'user_action.register_push_device' =>
        'Registrazione dispositivo per notifiche',
      'user_action.notification_settings_changed' =>
        'Impostazioni notifiche aggiornate',
      'user_action.wake_device' => 'Comando di accensione dispositivo',
      'user_action.internet_access_changed' =>
        'Modifica accesso Internet dispositivo',
      'user_action.emergency_mode_enabled' =>
        'Modalità emergenza attivata',
      'user_action.emergency_mode_disabled' =>
        'Modalità emergenza disattivata',
      final String other when other.isNotEmpty =>
        _humanizeTechnicalValue(other),
      _ => 'Evento Network Sentinel',
    };
  }

  String _friendlyChannelStatus(dynamic value) {
    return switch (value?.toString()) {
      'sent' => 'Inviata',
      'not_requested' => 'Non richiesta',
      'suppressed_recovery' => 'Soppressa durante il ripristino',
      'failed' => 'Invio non riuscito',
      'disabled' => 'Disabilitata nelle impostazioni',
      'no_recipients' => 'Nessun destinatario registrato',
      final String other when other.isNotEmpty => other,
      _ => '-',
    };
  }

  List<String> _requestedNotificationChannels() {
    final raw = event['channels_requested'];
    if (raw is! List) return const <String>[];
    return raw
        .map((item) => item.toString().trim().toLowerCase())
        .where((item) => item.isNotEmpty)
        .toList(growable: false);
  }

  bool get _isTechnicalAuditEvent {
    // Contratto UI: gli eventi "silent" sono registrazioni tecniche/audit,
    // non incidenti. Non viene inferita alcuna semantica dai dettagli raw.
    return event['notification_policy']?.toString() == 'silent';
  }

  String _friendlyNotificationPolicy(dynamic value) {
    return switch (value?.toString()) {
      'centralized' => 'Notifica centralizzata',
      'correlated_child' => 'Conseguenza dell’incidente principale',
      'state_no_impact' => 'Informativo · nessun impatto generale',
      'silent' => 'Solo registrazione',
      'recovery_report' => 'Ripristino centralizzato',
      'correlation_candidate' => 'Correlazione tecnica',
      'simple' => 'Gestione standard',
      final String other when other.isNotEmpty => _humanizeTechnicalValue(other),
      _ => '-',
    };
  }

  Future<void> _loadIncidentContext({bool silent = false}) async {
    final eventId = event['id'];
    if (eventId is! num || incidentLoading) return;
    if (!silent && mounted) setState(() => incidentLoading = true);
    try {
      final response = await http
          .get(
            Uri.parse(
              '${widget.apiUrl}/api/v1/event-log/${eventId.toInt()}/incident-context'
              '?reader_id=${Uri.encodeQueryComponent(widget.readerId)}',
            ),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode == 200) {
        final payload = jsonDecode(response.body) as Map<String, dynamic>;
        if (!mounted) return;
        setState(() {
          incidentContext = payload;
          incidentLoading = false;
        });
        return;
      }
    } catch (_) {
      // Il dettaglio evento resta utilizzabile anche se il contesto causale
      // non è disponibile. Nessuna relazione viene inferita localmente.
    }
    if (mounted && !silent) setState(() => incidentLoading = false);
  }

  String _incidentTitle(Map<String, dynamic> item) {
    final ui = item['ui'];
    if (ui is Map && ui['title']?.toString().trim().isNotEmpty == true) {
      return ui['title'].toString().trim();
    }
    final name = item['entity_name']?.toString().trim() ?? '';
    return name.isNotEmpty ? name : _friendlyEventType(item['event_type']);
  }

  Widget _topologyPathWidget(dynamic rawPath) {
    if (rawPath is! List || rawPath.isEmpty) return const SizedBox.shrink();
    final items = rawPath.whereType<Map>().toList(growable: false);
    if (items.isEmpty) return const SizedBox.shrink();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SizedBox(height: 10),
        Text(
          'Percorso di osservazione',
          style: Theme.of(context).textTheme.labelLarge?.copyWith(
                fontWeight: FontWeight.w700,
              ),
        ),
        const SizedBox(height: 7),
        Wrap(
          spacing: 6,
          runSpacing: 6,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            for (var index = 0; index < items.length; index++) ...[
              if (index > 0)
                Icon(
                  Icons.chevron_right,
                  size: 16,
                  color: Theme.of(context).colorScheme.primary,
                ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 6),
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.primary.withValues(alpha: 0.10),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(
                    color: Theme.of(context).colorScheme.primary.withValues(alpha: 0.22),
                  ),
                ),
                child: Text(
                  items[index]['label']?.toString() ?? '-',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
              ),
            ],
          ],
        ),
      ],
    );
  }

  Widget _incidentCausalityCard() {
    final causeRaw = incidentContext['cause'];
    if (causeRaw is! Map) return const SizedBox.shrink();
    final cause = Map<String, dynamic>.from(causeRaw);
    final consequencesRaw = incidentContext['consequences'];
    final consequences = consequencesRaw is List
        ? consequencesRaw.whereType<Map>().map((item) => Map<String, dynamic>.from(item)).toList()
        : <Map<String, dynamic>>[];
    final isRoot = incidentContext['is_root_event'] == true;
    final path = cause['topology_path'];
    final hasPath = path is List && path.length > 1;
    if (isRoot && consequences.isEmpty && !hasPath) return const SizedBox.shrink();

    return _SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.account_tree_outlined, color: Theme.of(context).colorScheme.primary),
              const SizedBox(width: 9),
              Expanded(
                child: Text(
                  'Diagnostica causale',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Text(
            isRoot ? 'Causa principale' : 'Causa a monte',
            style: Theme.of(context).textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 4),
          Text(
            _incidentTitle(cause),
            style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 3),
          Text(
            cause['lifecycle_status']?.toString() == 'open'
                ? 'Condizione ancora attiva'
                : 'Condizione risolta',
          ),
          _topologyPathWidget(path),
          if (consequences.isNotEmpty) ...[
            const SizedBox(height: 16),
            Text(
              'Conseguenze a valle (${consequences.length})',
              style: Theme.of(context).textTheme.labelLarge?.copyWith(fontWeight: FontWeight.w700),
            ),
            const SizedBox(height: 7),
            for (final consequence in consequences)
              InkWell(
                borderRadius: BorderRadius.circular(12),
                onTap: () async {
                  await Navigator.of(context).push<void>(
                    MaterialPageRoute<void>(
                      builder: (context) => _EventDetailPage(
                        event: consequence,
                        apiUrl: widget.apiUrl,
                        apiKey: widget.apiKey,
                        readerId: widget.readerId,
                      ),
                    ),
                  );
                  _loadIncidentContext(silent: true);
                },
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 7),
                  child: Row(
                    children: [
                      Icon(
                        consequence['lifecycle_status']?.toString() == 'open'
                            ? Icons.subdirectory_arrow_right
                            : Icons.check_circle_outline,
                        size: 20,
                        color: consequence['lifecycle_status']?.toString() == 'open'
                            ? kNsWarningAccent
                            : Theme.of(context).colorScheme.primary,
                      ),
                      const SizedBox(width: 9),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              _incidentTitle(consequence),
                              style: const TextStyle(fontWeight: FontWeight.w600),
                            ),
                            Text(
                              consequence['lifecycle_status']?.toString() == 'open'
                                  ? 'Conseguenza attiva'
                                  : 'Conseguenza risolta',
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      ),
                      const Icon(Icons.chevron_right, size: 20),
                    ],
                  ),
                ),
              ),
          ],
        ],
      ),
    );
  }

  Widget _incidentLifecycleCard() {
    final timelineRaw = incidentContext['timeline'];
    if (timelineRaw is! List || timelineRaw.isEmpty) return const SizedBox.shrink();
    final timeline = timelineRaw.whereType<Map>().toList(growable: false);
    if (timeline.isEmpty) return const SizedBox.shrink();
    final recognition = incidentContext['recognition_seconds'];
    final duration = incidentContext['duration_seconds'];

    IconData iconFor(String kind) => switch (kind) {
          'acknowledged' => Icons.verified_outlined,
          'resolved' || 'consequence_restored' => Icons.check_circle_outline,
          'consequence' => Icons.subdirectory_arrow_right,
          _ => Icons.play_circle_outline,
        };

    return _SectionCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.timeline_outlined, color: Theme.of(context).colorScheme.primary),
              const SizedBox(width: 9),
              Expanded(
                child: Text(
                  'Lifecycle incidente',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
          if (duration != null || recognition != null) ...[
            const SizedBox(height: 10),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                if (duration != null)
                  _EventTag(label: 'Durata ${_formatDuration(duration)}', color: Theme.of(context).colorScheme.primary),
                if (recognition != null)
                  _EventTag(label: 'Riconosciuto in ${_formatDuration(recognition)}', color: Theme.of(context).colorScheme.primary),
              ],
            ),
          ],
          const SizedBox(height: 12),
          for (final item in timeline)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    iconFor(item['kind']?.toString() ?? ''),
                    size: 19,
                    color: Theme.of(context).colorScheme.primary,
                  ),
                  const SizedBox(width: 9),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(item['label']?.toString() ?? 'Evento'),
                        const SizedBox(height: 2),
                        Text(
                          _formatDateTime(item['at']),
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  String _eventLifecycleDisplay() {
    final severity = event['severity']?.toString().toUpperCase() ?? '';
    final lifecycle = event['lifecycle_status']?.toString().toLowerCase() ?? '';
    if (severity == 'RIPRISTINO' || lifecycle == 'resolved') return 'Risolto';
    if (lifecycle == 'open') {
      if (severity == 'CRITICO') return event['acknowledged'] == true ? 'Attivo · riconosciuto' : 'Attivo · da riconoscere';
      return 'Attivo';
    }
    if (lifecycle == 'instant') return 'Registrato';
    return _friendlyState(event['lifecycle_status']);
  }

  String _notificationPolicyExplanation(dynamic value) {
    return switch (value?.toString()) {
      'centralized' =>
        'La decisione di notifica è gestita dal Sentinel Event Monitor. '
        'L’esito Telegram/Android non è attribuito a questo singolo evento '
        'quando l’invio viene consolidato dal motore centrale.',
      'correlated_child' =>
        'Evento registrato come conseguenza di una causa già individuata: '
        'non genera una notifica autonoma.',
      'state_no_impact' =>
        'Evento senza impatto sullo stato generale. Le eventuali notifiche '
        'seguono la policy configurata per il dispositivo.',
      'silent' =>
        'Evento registrato a fini tecnici o di audit senza una notifica autonoma.',
      'recovery_report' =>
        'Ripristino gestito centralmente con tracciamento dei canali richiesti.',
      'correlation_candidate' =>
        'Evento tecnico mantenuto in attesa della correlazione con una causa a monte.',
      _ => 'Politica di gestione associata a questo evento.',
    };
  }

  Future<void> _acknowledgeCritical() async {
    final eventId = event['id'];
    if (eventId is! num || acknowledging) return;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Riconosci criticità'),
        content: const Text(
          'Il riconoscimento conferma che hai preso visione della criticità. '
          'Non disattiva il monitoraggio, non chiude l’incidente e non modifica '
          'le notifiche: la condizione resterà critica fino al ripristino reale.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('ANNULLA'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('RICONOSCI'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    setState(() => acknowledging = true);
    try {
      final response = await http
          .post(
            Uri.parse(
              '${widget.apiUrl}/api/v1/event-log/${eventId.toInt()}/acknowledge',
            ),
            headers: <String, String>{
              ..._headers,
              'Content-Type': 'application/json',
            },
            body: jsonEncode(<String, dynamic>{
              'reader_id': widget.readerId,
            }),
          )
          .timeout(const Duration(seconds: 10));
      if (response.statusCode < 200 || response.statusCode >= 300) {
        throw Exception('HTTP ${response.statusCode}: ${response.body}');
      }

      final detailResponse = await http
          .get(
            Uri.parse(
              '${widget.apiUrl}/api/v1/event-log/${eventId.toInt()}'
              '?reader_id=${Uri.encodeQueryComponent(widget.readerId)}',
            ),
            headers: _headers,
          )
          .timeout(const Duration(seconds: 10));
      if (detailResponse.statusCode == 200) {
        event = jsonDecode(detailResponse.body) as Map<String, dynamic>;
      } else {
        final payload = jsonDecode(response.body) as Map<String, dynamic>;
        event = <String, dynamic>{
          ...event,
          'acknowledged': true,
          'acknowledged_at': payload['acknowledged_at'],
        };
      }
      if (!mounted) return;
      setState(() => acknowledging = false);
      if (!_isTechnicalAuditEvent) {
        await _loadIncidentContext(silent: true);
      }
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Criticità riconosciuta. Il monitoraggio resta attivo fino al ripristino.',
          ),
        ),
      );
    } catch (error) {
      if (!mounted) return;
      setState(() => acknowledging = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Riconoscimento non riuscito: $error')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final details = event['details'] is Map<String, dynamic>
        ? event['details'] as Map<String, dynamic>
        : <String, dynamic>{};

    final entityName = event['entity_name']?.toString().trim() ?? '';
    final title = (event['title']?.toString().trim().isNotEmpty ?? false)
        ? event['title'].toString().trim()
        : entityName.isNotEmpty
            ? entityName
            : _friendlyEventType(event['event_type']);
    final message = event['message']?.toString().trim() ?? '';
    final isCritical = event['severity']?.toString().toUpperCase() == 'CRITICO';
    final isOpen = event['lifecycle_status']?.toString() == 'open';
    final acknowledged = event['acknowledged'] == true;
    final requestedChannels = _requestedNotificationChannels();
    final telegramRequested = requestedChannels.contains('telegram');
    final fcmRequested = requestedChannels.contains('fcm');
    final notificationPolicy = event['notification_policy'];

    return Scaffold(
        appBar: AppBar(
          title: const Text('Dettaglio evento'),
        ),
        body: ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
          children: [
            _SectionCard(
              highlight: isCritical && isOpen,
              borderColor: isCritical && isOpen
                  ? kNsCriticalAccent.withValues(alpha: 0.34)
                  : null,
              glowColor: isCritical && isOpen ? kNsCriticalAccent : null,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                          fontWeight: FontWeight.w700,
                        ),
                  ),
                  const SizedBox(height: 8),
                  Text(_friendlyEventType(event['event_type'])),
                  if (message.isNotEmpty) ...[
                    const SizedBox(height: 8),
                    Text(message),
                  ],
                  const SizedBox(height: 16),
                  _DetailRow(
                    'Categoria',
                    _friendlyEventCategory(event['category']),
                  ),
                  _DetailRow(
                    'Livello',
                    _friendlyState(event['severity']),
                  ),
                  _DetailRow(
                    'Data e ora',
                    _formatDateTime(event['occurred_at']),
                  ),
                  _DetailRow(
                    'Origine',
                    _value(event['source']),
                  ),
                  _DetailRow(
                    'Stato',
                    _eventLifecycleDisplay(),
                  ),
                  if (event['previous_state'] != null)
                    _DetailRow(
                      'Precedente',
                      _friendlyState(event['previous_state']),
                    ),
                  if (event['new_state'] != null)
                    _DetailRow(
                      'Nuovo stato',
                      _friendlyState(event['new_state']),
                    ),
                  if (event['started_at'] != null)
                    _DetailRow(
                      'Inizio',
                      _formatDateTime(event['started_at']),
                    ),
                  if (event['ended_at'] != null)
                    _DetailRow(
                      'Fine',
                      _formatDateTime(event['ended_at']),
                    ),
                  if (event['duration_seconds'] != null)
                    _DetailRow(
                      'Durata',
                      _formatDuration(event['duration_seconds']),
                    ),
                ],
              ),
            ),
            if (incidentLoading) ...[
              const SizedBox(height: 12),
              const LinearProgressIndicator(),
            ],
            if (!_isTechnicalAuditEvent && incidentContext.isNotEmpty) ...[
              const SizedBox(height: 12),
              _incidentCausalityCard(),
              const SizedBox(height: 12),
              _incidentLifecycleCard(),
            ],
            if (isCritical) ...[
              const SizedBox(height: 12),
              _SectionCard(
                highlight: isOpen,
                borderColor: isOpen
                    ? kNsCriticalAccent.withValues(alpha: 0.30)
                    : null,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Icon(
                          acknowledged
                              ? Icons.verified_outlined
                              : Icons.notification_important_outlined,
                          color: acknowledged
                              ? Theme.of(context).colorScheme.primary
                              : kNsCriticalAccent,
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            acknowledged
                                ? 'Criticità riconosciuta'
                                : 'Criticità da riconoscere',
                            style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                  fontWeight: FontWeight.w700,
                                ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Text(
                      acknowledged
                          ? 'Hai preso visione dell’evento. La condizione resta attiva e critica finché il sistema non rileva il ripristino reale.'
                          : isOpen
                              ? 'Il riconoscimento registra la presa visione senza chiudere l’incidente e senza modificare monitoraggio o notifiche.'
                              : 'L’incidente è già terminato e non richiede riconoscimento.',
                    ),
                    if (acknowledged && event['acknowledged_at'] != null) ...[
                      const SizedBox(height: 10),
                      _DetailRow(
                        'Riconosciuto il',
                        _formatDateTime(event['acknowledged_at']),
                      ),
                    ],
                    if (isOpen && !acknowledged) ...[
                      const SizedBox(height: 14),
                      SizedBox(
                        width: double.infinity,
                        child: FilledButton.icon(
                          onPressed: acknowledging ? null : _acknowledgeCritical,
                          icon: acknowledging
                              ? const SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              : const Icon(Icons.verified_outlined),
                          label: const Text('RICONOSCI EVENTO CRITICO'),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ],
            if (notificationPolicy?.toString() != 'correlation_candidate') ...[
              const SizedBox(height: 12),
              _SectionCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Gestione',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                            fontWeight: FontWeight.w700,
                          ),
                    ),
                    const SizedBox(height: 8),
                    _DetailRow(
                      'Modalità',
                      _friendlyNotificationPolicy(notificationPolicy),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      _notificationPolicyExplanation(notificationPolicy),
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                  ],
                ),
              ),
            ],
            if (requestedChannels.isNotEmpty) ...[
              const SizedBox(height: 12),
              _SectionCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Consegna notifiche',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                            fontWeight: FontWeight.w700,
                          ),
                    ),
                    const SizedBox(height: 8),
                    if (telegramRequested)
                      _DetailRow(
                        'Telegram',
                        _friendlyChannelStatus(event['telegram_status']),
                      ),
                    if (fcmRequested)
                      _DetailRow(
                        'App Android',
                        _friendlyChannelStatus(event['fcm_status']),
                      ),
                  ],
                ),
              ),
            ],
            if (details.isNotEmpty) ...[
              const SizedBox(height: 12),
              _SectionCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Dettagli tecnici',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                            fontWeight: FontWeight.w700,
                          ),
                    ),
                    const SizedBox(height: 10),
                    SelectableText(
                      const JsonEncoder.withIndent(' ').convert(details),
                      style: const TextStyle(
                        fontFamily: 'monospace',
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ],
        ),
    );
  }
}

class _NetworkOverviewCounters extends StatelessWidget {
  const _NetworkOverviewCounters({required this.current});

  final Map<String, dynamic> current;

  String _uptime(dynamic value) {
    final seconds = value is num ? value.toInt() : 0;
    if (seconds <= 0) return '-';

    final days = seconds ~/ 86400;
    final hours = (seconds % 86400) ~/ 3600;
    final minutes = (seconds % 3600) ~/ 60;

    if (days > 0) return '${days}g ${hours}h';
    if (hours > 0) return '${hours}h ${minutes}m';
    return '${minutes}m';
  }

  String _mbps(dynamic value) {
    if (value is! num) return '-';
    return '${value.toDouble().toStringAsFixed(1)} Mbps';
  }

  @override
  Widget build(BuildContext context) {
    final internet =
        (current['internet_connected'] as num? ?? 0) != 0;
    final dsl = (current['dsl_link_up'] as num? ?? 0) != 0;

    return GridView.count(
      crossAxisCount: 2,
      crossAxisSpacing: 10,
      mainAxisSpacing: 10,
      childAspectRatio: 1.55,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      children: [
        _NetworkMetricCard(
          label: 'Internet',
          value: internet ? 'Connesso' : 'Offline',
          icon: internet ? Icons.public : Icons.public_off,
        ),
        _NetworkMetricCard(
          label: 'DSL',
          value: dsl ? 'UP' : 'DOWN',
          icon: Icons.cable,
        ),
        _NetworkMetricCard(
          label: 'Uptime Internet',
          value: _uptime(current['uptime_seconds']),
          icon: Icons.schedule,
        ),
        _NetworkMetricCard(
          label: 'Uptime FRITZ!Box',
          value: _uptime(current['fritz_uptime_seconds']),
          icon: Icons.router,
        ),
        _NetworkMetricCard(
          label: 'Portante Download',
          value: _mbps(current['dsl_downstream_mbps']),
          icon: Icons.download,
        ),
        _NetworkMetricCard(
          label: 'Portante Upload',
          value: _mbps(current['dsl_upstream_mbps']),
          icon: Icons.upload,
        ),
      ],
    );
  }
}

class _MonitoringCard extends StatelessWidget {
  const _MonitoringCard({
    required this.title,
    required this.subtitle,
    required this.icon,
    required this.onTap,
  });

  final String title;
  final String subtitle;
  final IconData icon;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 8),
        leading: Icon(icon, size: 34),
        title: Text(title),
        subtitle: Text(
          subtitle,
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
        ),
        trailing: const Icon(Icons.open_in_new),
        onTap: onTap,
      ),
    );
  }
}

class _SectionCard extends StatelessWidget {
  const _SectionCard({
    required this.child,
    this.padding = const EdgeInsets.all(18),
    this.highlight = false,
    this.colors,
    this.borderColor,
    this.glowColor,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final bool highlight;
  final List<Color>? colors;
  final Color? borderColor;
  final Color? glowColor;

  @override
  Widget build(BuildContext context) {
    final effectiveGlow = glowColor;
    final theme = Theme.of(context);
    final surface = theme.cardTheme.color ?? theme.colorScheme.surface;
    final surfaceAlt = Color.lerp(
          surface,
          theme.colorScheme.primary,
          0.08,
        ) ??
        surface;

    return Container(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(26),
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: colors ?? <Color>[surface, surfaceAlt],
        ),
        border: Border.all(
          color: borderColor ??
              (highlight
                  ? Theme.of(context).colorScheme.primary.withValues(alpha: 0.35)
                  : Colors.white.withValues(alpha: 0.045)),
          width: highlight ? 1.2 : 1,
        ),
        boxShadow: [
          if (effectiveGlow != null)
            BoxShadow(
              color: effectiveGlow.withValues(alpha: 0.18),
              blurRadius: 26,
              spreadRadius: 1,
              offset: const Offset(0, 12),
            ),
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.18),
            blurRadius: 18,
            offset: const Offset(0, 10),
          ),
        ],
      ),
      child: Padding(
        padding: padding,
        child: child,
      ),
    );
  }
}

class _DeviceOperationalIndicator extends StatelessWidget {
  const _DeviceOperationalIndicator({
    required this.registered,
    required this.online,
    required this.size,
  });

  final bool registered;
  final bool online;
  final double size;

  @override
  Widget build(BuildContext context) {
    if (registered) {
      return _StatusIndicator(active: online, size: size);
    }

    const color = Colors.blueGrey;
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.15),
        shape: BoxShape.circle,
        border: Border.all(color: color, width: 2),
      ),
      child: Icon(
        Icons.more_horiz,
        size: size * 0.58,
        color: color,
      ),
    );
  }
}

class _StatusIndicator extends StatelessWidget {
  const _StatusIndicator({
    required this.active,
    required this.size,
  });

  final bool active;
  final double size;

  @override
  Widget build(BuildContext context) {
    final color = active
        ? Theme.of(context).colorScheme.primary
        : Colors.redAccent;

    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.15),
        shape: BoxShape.circle,
        border: Border.all(color: color, width: 2),
      ),
      child: Icon(
        active ? Icons.check : Icons.close,
        size: size * 0.58,
        color: color,
      ),
    );
  }
}

class _DetailRow extends StatelessWidget {
  const _DetailRow(this.label, this.value);

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 7),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 115,
            child: Text(
              label,
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
          ),
          Expanded(child: Text(value)),
        ],
      ),
    );
  }
}

class _SummaryItem {
  const _SummaryItem({
    required this.label,
    required this.value,
    required this.icon,
    required this.filter,
    this.note,
    this.accentColor,
    this.alert = false,
  });

  final String label;
  final String value;
  final IconData icon;
  final _DeviceFilter filter;
  final String? note;
  final Color? accentColor;
  final bool alert;
}

String _friendlyImpact(String value) {
  switch (value) {
    case 'info': return 'Solo informazione';
    case 'warning': return 'Warning';
    case 'critical': return 'Critical';
    default: return 'Nessun impatto';
  }
}

String _friendlyAttachment(Map<String, dynamic> device) {
  final type = device['attachment_type']?.toString() ?? 'none';
  if (type == 'sentinel_host') return 'Host Network Sentinel · radice osservazione';
  if (type == 'infrastructure') {
    final represented = device['parent_node_name']?.toString() ?? device['represented_node_id']?.toString() ?? 'nodo';
    return 'Nodo infrastrutturale · $represented';
  }
  final node = device['parent_node_name']?.toString() ?? device['parent_node_id']?.toString();
  final port = (device['parent_port'] as num?)?.toInt();
  if (type == 'wired') return 'Cablato diretto · ${node ?? 'apparato'}${port != null ? ' · porta $port' : ''}';
  if (type == 'passive') return 'Cablato tramite switch unmanaged · ${node ?? 'segmento passivo'}';
  if (type == 'wifi') return 'Wi-Fi · ${node ?? 'router/AP'}';
  return 'Nessuna dipendenza specifica';
}

String _friendlyReachabilityStatus(String value) {
  return switch (value) {
    'ONLINE' => 'Online verificato',
    'OFFLINE' => 'Offline',
    'UNREACHABLE' => 'Non raggiungibile',
    'POWER_SAVING' => 'In attesa / risparmio energetico',
    'DISCORDANT' => 'Stato discordante',
    _ => 'Verifica in corso',
  };
}

String _friendlyInterface(String? value) {
  switch (value) {
    case '802.11':
      return 'Wi-Fi';
    case 'Ethernet':
      return 'Ethernet';
    case null:
    case '':
    case 'unknown':
      return 'Interfaccia non rilevata';
    default:
      return value;
  }
}
