package it.fraido.network_sentinel

import android.app.Activity
import android.content.Intent
import android.net.VpnService
import android.provider.OpenableColumns
import com.wireguard.android.backend.GoBackend
import com.wireguard.android.backend.Tunnel
import com.wireguard.config.Config
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel
import java.io.ByteArrayInputStream
import java.nio.charset.StandardCharsets
import java.util.concurrent.Executors

class MainActivity : FlutterFragmentActivity() {
    companion object {
        private const val CHANNEL = "it.fraido.network_sentinel/wireguard"
        private const val VPN_PERMISSION_REQUEST = 8451
        private const val CONFIG_FILE_REQUEST = 8452
    }

    private val executor = Executors.newSingleThreadExecutor()
    private lateinit var backend: GoBackend
    private val tunnel = SentinelTunnel("sentinel-wg")

    private var pendingConfig: Config? = null
    private var pendingResult: MethodChannel.Result? = null
    private var pendingFileResult: MethodChannel.Result? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        backend = GoBackend(applicationContext)

        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            CHANNEL
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                "pickConfigFile" -> {
                    if (pendingFileResult != null) {
                        result.error(
                            "WIREGUARD_FILE_PICKER_BUSY",
                            "È già in corso una selezione file.",
                            null
                        )
                        return@setMethodCallHandler
                    }

                    pendingFileResult = result
                    val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                        addCategory(Intent.CATEGORY_OPENABLE)
                        type = "*/*"
                        putExtra(
                            Intent.EXTRA_MIME_TYPES,
                            arrayOf(
                                "text/plain",
                                "application/octet-stream",
                                "application/x-wireguard-profile"
                            )
                        )
                    }
                    startActivityForResult(intent, CONFIG_FILE_REQUEST)
                }

                "validateConfig" -> {
                    val configText = call.argument<String>("config")
                    if (configText.isNullOrBlank()) {
                        result.error(
                            "WIREGUARD_CONFIG_EMPTY",
                            "Configurazione WireGuard vuota.",
                            null
                        )
                        return@setMethodCallHandler
                    }
                    executor.execute {
                        try {
                            val config = parseConfig(configText)
                            runOnUiThread {
                                result.success(
                                    mapOf(
                                        "valid" to true,
                                        "peer_count" to config.peers.size
                                    )
                                )
                            }
                        } catch (e: Exception) {
                            runOnUiThread {
                                result.error(
                                    "WIREGUARD_CONFIG_INVALID",
                                    "Configurazione WireGuard non valida: ${safeError(e)}",
                                    null
                                )
                            }
                        }
                    }
                }

                "status" -> {
                    executor.execute {
                        try {
                            val state = backend.getState(tunnel)
                            runOnUiThread { result.success(state.name.lowercase()) }
                        } catch (e: Exception) {
                            runOnUiThread {
                                result.error(
                                    "WIREGUARD_STATUS_FAILED",
                                    "Stato WireGuard non disponibile: ${safeError(e)}",
                                    null
                                )
                            }
                        }
                    }
                }

                "connect" -> {
                    val configText = call.argument<String>("config")
                    if (configText.isNullOrBlank()) {
                        result.error(
                            "WIREGUARD_CONFIG_EMPTY",
                            "Configurazione WireGuard non disponibile.",
                            null
                        )
                        return@setMethodCallHandler
                    }

                    executor.execute {
                        try {
                            val config = parseConfig(configText)
                            runOnUiThread {
                                requestVpnPermissionOrConnect(config, result)
                            }
                        } catch (e: Exception) {
                            runOnUiThread {
                                result.error(
                                    "WIREGUARD_CONFIG_INVALID",
                                    "Configurazione WireGuard non valida: ${safeError(e)}",
                                    null
                                )
                            }
                        }
                    }
                }

                "disconnect" -> {
                    executor.execute {
                        try {
                            val state = backend.setState(
                                tunnel,
                                Tunnel.State.DOWN,
                                null
                            )
                            runOnUiThread { result.success(state.name.lowercase()) }
                        } catch (e: Exception) {
                            runOnUiThread {
                                result.error(
                                    "WIREGUARD_DISCONNECT_FAILED",
                                    "Disconnessione WireGuard non riuscita: ${safeError(e)}",
                                    null
                                )
                            }
                        }
                    }
                }

                else -> result.notImplemented()
            }
        }
    }

    private fun requestVpnPermissionOrConnect(
        config: Config,
        result: MethodChannel.Result
    ) {
        val prepareIntent = VpnService.prepare(this)
        if (prepareIntent == null) {
            bringTunnelUp(config, result)
            return
        }

        if (pendingResult != null) {
            result.error(
                "WIREGUARD_BUSY",
                "È già in corso una richiesta di autorizzazione VPN.",
                null
            )
            return
        }

        pendingConfig = config
        pendingResult = result
        startActivityForResult(prepareIntent, VPN_PERMISSION_REQUEST)
    }

    @Deprecated("Android activity result flow")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)

        if (requestCode == CONFIG_FILE_REQUEST) {
            val result = pendingFileResult
            pendingFileResult = null

            if (result == null) return

            if (resultCode != Activity.RESULT_OK || data?.data == null) {
                result.success(null)
                return
            }

            val uri = data.data!!
            executor.execute {
                try {
                    val content = contentResolver.openInputStream(uri)?.use { input ->
                        input.bufferedReader(StandardCharsets.UTF_8).readText()
                    } ?: throw IllegalStateException("File non leggibile.")

                    val name = queryDisplayName(uri) ?: "Profilo WireGuard"

                    runOnUiThread {
                        result.success(
                            mapOf(
                                "name" to name,
                                "content" to content
                            )
                        )
                    }
                } catch (e: Exception) {
                    runOnUiThread {
                        result.error(
                            "WIREGUARD_FILE_READ_FAILED",
                            "Impossibile leggere il file selezionato: ${safeError(e)}",
                            null
                        )
                    }
                }
            }
            return
        }

        if (requestCode != VPN_PERMISSION_REQUEST) return

        val config = pendingConfig
        val result = pendingResult
        pendingConfig = null
        pendingResult = null

        if (result == null) return

        if (resultCode != Activity.RESULT_OK || config == null) {
            result.error(
                "WIREGUARD_PERMISSION_DENIED",
                "Autorizzazione VPN non concessa.",
                null
            )
            return
        }

        bringTunnelUp(config, result)
    }

    private fun queryDisplayName(uri: android.net.Uri): String? {
        contentResolver.query(
            uri,
            arrayOf(OpenableColumns.DISPLAY_NAME),
            null,
            null,
            null
        )?.use { cursor ->
            if (cursor.moveToFirst()) {
                val index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (index >= 0) {
                    return cursor.getString(index)
                }
            }
        }
        return null
    }

    private fun bringTunnelUp(
        config: Config,
        result: MethodChannel.Result
    ) {
        executor.execute {
            try {
                val state = backend.setState(
                    tunnel,
                    Tunnel.State.UP,
                    config
                )
                runOnUiThread { result.success(state.name.lowercase()) }
            } catch (e: Exception) {
                runOnUiThread {
                    result.error(
                        "WIREGUARD_CONNECT_FAILED",
                        "Connessione WireGuard non riuscita: ${safeError(e)}",
                        null
                    )
                }
            }
        }
    }

    private fun parseConfig(configText: String): Config {
        return Config.parse(
            ByteArrayInputStream(
                configText.toByteArray(StandardCharsets.UTF_8)
            )
        )
    }

    private fun safeError(error: Exception): String {
        // Non loggare mai il testo della configurazione o materiale crittografico.
        return error.message ?: error.javaClass.simpleName
    }

    private class SentinelTunnel(
        private val tunnelName: String
    ) : Tunnel {
        @Volatile
        private var state: Tunnel.State = Tunnel.State.DOWN

        override fun getName(): String = tunnelName

        override fun onStateChange(newState: Tunnel.State) {
            state = newState
        }
    }
}
