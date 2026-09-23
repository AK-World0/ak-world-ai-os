package com.akworld.companion

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.collectAsState
import androidx.lifecycle.lifecycleScope
import com.akworld.companion.network.PairingApi
import com.akworld.companion.push.PushApi
import com.akworld.companion.runtime.CompanionConnectionStatus
import com.akworld.companion.runtime.CompanionService
import com.akworld.companion.runtime.CompanionState
import com.akworld.companion.security.SecureIdentityStore
import com.akworld.companion.security.StoredIdentity
import com.akworld.companion.ui.CompanionScreen
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : ComponentActivity() {
    private lateinit var store: SecureIdentityStore
    private lateinit var pairingApi: PairingApi

    private var identity by mutableStateOf<StoredIdentity?>(null)
    private var pairingToken by mutableStateOf("")
    private var pairingBusy by mutableStateOf(false)

    private val notificationPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { _ ->
            if (store.readIdentity().paired) {
                CompanionService.start(this)
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        store = SecureIdentityStore(this)
        pairingApi = PairingApi(store)
        identity = store.readIdentity()

        setContent {
            val status by CompanionState.status.collectAsState()
            val error by CompanionState.error.collectAsState()
            val currentIdentity = identity ?: store.readIdentity()

            CompanionScreen(
                identity = currentIdentity,
                pairingToken = pairingToken,
                pairingBusy = pairingBusy,
                status = status,
                error = error,
                onPairingTokenChange = { pairingToken = it },
                onPair = { pairDevice() },
                onStart = { startCompanionWithPermission() },
                onStop = { CompanionService.stop(this) },
                onClearLocalPairing = {
                    CompanionService.stop(this)
                    store.clearLocalPairing()
                    identity = store.readIdentity()
                    CompanionState.update(CompanionConnectionStatus.OFFLINE)
                },
            )
        }

        if (identity?.paired == true) {
            PushApi.registerCurrentToken(this)
            startCompanionWithPermission()
        }
    }

    private fun pairDevice() {
        if (pairingBusy) return
        pairingBusy = true
        CompanionState.update(CompanionConnectionStatus.CONNECTING)

        lifecycleScope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    pairingApi.claim(pairingToken)
                }
                val current = store.readIdentity()
                store.savePairing(
                    deviceId = result.deviceId,
                    tenantId = result.tenantId,
                    secretPrefix = result.secretPrefix,
                    deviceSecret = result.deviceSecret,
                    apiBaseUrl = current.apiBaseUrl,
                )
                pairingToken = ""
                identity = store.readIdentity()
                PushApi.registerCurrentToken(this@MainActivity)
                startCompanionWithPermission()
            } catch (error: Exception) {
                CompanionState.update(
                    CompanionConnectionStatus.ERROR,
                    error.message ?: "Pairing failed.",
                )
            } finally {
                pairingBusy = false
            }
        }
    }

    private fun startCompanionWithPermission() {
        if (Build.VERSION.SDK_INT >= 33 &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) !=
            android.content.pm.PackageManager.PERMISSION_GRANTED
        ) {
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
            return
        }
        CompanionService.start(this)
    }
}
