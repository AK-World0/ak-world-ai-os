package com.akworld.companion.runtime

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

enum class CompanionConnectionStatus {
    OFFLINE,
    CONNECTING,
    ONLINE,
    ERROR,
}

object CompanionState {
    private val _status = MutableStateFlow(CompanionConnectionStatus.OFFLINE)
    val status: StateFlow<CompanionConnectionStatus> = _status.asStateFlow()

    private val _error = MutableStateFlow<String?>(null)
    val error: StateFlow<String?> = _error.asStateFlow()

    fun update(status: CompanionConnectionStatus, error: String? = null) {
        _status.value = status
        _error.value = error
    }
}
