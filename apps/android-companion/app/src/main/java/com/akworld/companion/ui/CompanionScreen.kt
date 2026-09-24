package com.akworld.companion.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.akworld.companion.runtime.CompanionConnectionStatus
import com.akworld.companion.security.StoredIdentity
import com.akworld.companion.voice.VoiceExperience

private val Deep = Color(0xFF07111F)
private val Card = Color(0xFF0D1C2F)
private val Blue = Color(0xFF34A2FF)
private val Muted = Color(0xFF9BB0C8)
private val Success = Color(0xFF4CD59B)

@Composable
fun CompanionScreen(
    identity: StoredIdentity,
    pairingToken: String,
    pairingBusy: Boolean,
    status: CompanionConnectionStatus,
    error: String?,
    onPairingTokenChange: (String) -> Unit,
    onPair: () -> Unit,
    onStart: () -> Unit,
    onStop: () -> Unit,
    onClearLocalPairing: () -> Unit,
) {
    MaterialTheme {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Deep)
                .padding(24.dp),
        ) {
            Column(
                modifier = Modifier.fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(18.dp),
            ) {
                Text(
                    text = "AK WORLD",
                    color = Blue,
                    style = MaterialTheme.typography.labelLarge,
                    fontWeight = FontWeight.Bold,
                )
                Text(
                    text = "Executive Companion",
                    color = Color.White,
                    style = MaterialTheme.typography.headlineMedium,
                    fontWeight = FontWeight.Bold,
                )
                Text(
                    text = "Secure Android presence for your AK World Cloud Brain.",
                    color = Muted,
                )

                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .background(Card, RoundedCornerShape(20.dp))
                        .padding(20.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    Text("Connection", color = Color.White, fontWeight = FontWeight.SemiBold)
                    Text(
                        text = status.name.lowercase().replaceFirstChar { it.uppercase() },
                        color = if (status == CompanionConnectionStatus.ONLINE) Success else Blue,
                        fontWeight = FontWeight.Bold,
                    )
                    if (!error.isNullOrBlank()) {
                        Text(error, color = Color(0xFFFFB4AB))
                    }
                    if (identity.paired) {
                        Text(
                            "Device ${identity.deviceId?.take(8)}…  •  Secret ${identity.secretPrefix}",
                            color = Muted,
                        )
                    }
                }

                if (!identity.paired) {
                    OutlinedTextField(
                        value = pairingToken,
                        onValueChange = onPairingTokenChange,
                        label = { Text("One-time pairing token") },
                        modifier = Modifier.fillMaxWidth(),
                        visualTransformation = PasswordVisualTransformation(),
                        singleLine = true,
                    )
                    Button(
                        onClick = onPair,
                        enabled = !pairingBusy && pairingToken.isNotBlank(),
                        modifier = Modifier.fillMaxWidth(),
                        colors = ButtonDefaults.buttonColors(containerColor = Blue),
                    ) {
                        Text(if (pairingBusy) "Pairing…" else "Securely pair Android device")
                    }
                } else {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Button(
                            onClick = onStart,
                            modifier = Modifier.weight(1f),
                            colors = ButtonDefaults.buttonColors(containerColor = Blue),
                        ) {
                            Text("Start")
                        }
                        Button(
                            onClick = onStop,
                            modifier = Modifier.weight(1f),
                        ) {
                            Text("Stop")
                        }
                    }
                    TextButton(onClick = onClearLocalPairing) {
                        Text("Clear local credentials")
                    }
                    Text(
                        "Server-side revocation remains owner-governed. Clearing local credentials does not silently revoke the cloud device.",
                        color = Muted,
                        style = MaterialTheme.typography.bodySmall,
                    )
                }

                if (identity.paired) {
                    VoiceExperience(identity = identity)
                }

                Spacer(Modifier.height(4.dp))
                Text(
                    "Android V1: secure pairing, Keystore-protected credential, realtime presence, governed command lease, and allowlisted Settings launch. No raw shell, Accessibility automation, SMS, WhatsApp, or camera control. Microphone is available only for user-started voice turns and is never captured in the background.",
                    color = Muted,
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
    }
}
