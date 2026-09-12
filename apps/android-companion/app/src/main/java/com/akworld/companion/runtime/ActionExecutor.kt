package com.akworld.companion.runtime

import android.content.Context
import android.content.Intent
import android.provider.Settings
import org.json.JSONObject

data class ActionExecutionResult(
    val outcome: String,
    val result: JSONObject,
    val verification: JSONObject,
    val errorMessage: String? = null,
)

class ActionExecutor(private val context: Context) {
    fun execute(command: JSONObject): ActionExecutionResult {
        val actionType = command.optString("action_type")
        if (actionType != "app.launch") {
            return failure(
                message = "Action $actionType is not supported by Android Companion V1.",
                method = "unsupported_action",
            )
        }

        val payload = command.optJSONObject("payload") ?: JSONObject()
        val alias = payload.optString("app").trim().lowercase()

        return try {
            when (alias) {
                "settings" -> launchSettings()
                else -> failure(
                    message = "Unsupported Android app alias. V1 supports settings.",
                    method = "unsupported_app_alias",
                )
            }
        } catch (error: Exception) {
            failure(
                message = error.message ?: "Android action failed.",
                method = "runtime_error",
            )
        }
    }

    private fun launchSettings(): ActionExecutionResult {
        val intent = Intent(Settings.ACTION_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        if (intent.resolveActivity(context.packageManager) == null) {
            return failure("Android Settings activity is unavailable.", "intent_unavailable")
        }
        context.startActivity(intent)
        return ActionExecutionResult(
            outcome = "success",
            result = JSONObject().put("app", "Android Settings"),
            verification = JSONObject()
                .put("verified", true)
                .put("method", "intent_dispatched"),
        )
    }

    private fun failure(message: String, method: String): ActionExecutionResult {
        return ActionExecutionResult(
            outcome = "failed",
            result = JSONObject(),
            verification = JSONObject()
                .put("verified", false)
                .put("method", method),
            errorMessage = message.take(1800),
        )
    }
}
