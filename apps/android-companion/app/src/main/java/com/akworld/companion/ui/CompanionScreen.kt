package com.akworld.companion.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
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
import com.akworld.companion.ui.RemoteWindowsPanel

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
    onClearLocalPairing: () -> Unit,
) {
    MaterialTheme {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Deep),
        ) {
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp, vertical = 18.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp),
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween,
                ) {
                    Column {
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
                    }
                    Text(
                        text = if (status == CompanionConnectionStatus.ONLINE) "● Online" else "● ${status.name.lowercase()}",
                        color = if (status == CompanionConnectionStatus.ONLINE) Success else Muted,
                        style = MaterialTheme.typography.labelMedium,
                    )
                }

                if (!error.isNullOrBlank()) {
                    Text(error, color = Color(0xFFFFB4AB), style = MaterialTheme.typography.bodySmall)
                }

                if (!identity.paired) {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .background(Card, RoundedCornerShape(20.dp))
                            .padding(18.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp),
                    ) {
                        Text("Secure device pairing", color = Color.White, fontWeight = FontWeight.SemiBold)
                        Text(
                            "Pair once. After that the Companion remains connected automatically.",
                            color = Muted,
                            style = MaterialTheme.typography.bodySmall,
                        )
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
                    }
                } else {
                    CompanionWorkPanel(identity = identity)
                    RemoteWindowsPanel(identity = identity)
                    VoiceExperience(identity = identity)

                    TextButton(
                        onClick = onClearLocalPairing,
                        modifier = Modifier.align(Alignment.CenterHorizontally),
                    ) {
                        Text("Device settings · reset secure pairing", color = Muted)
                    }
                }
            }
        }
    }
}

