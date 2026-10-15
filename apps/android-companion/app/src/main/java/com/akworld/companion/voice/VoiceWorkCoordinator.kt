package com.akworld.companion.voice

import java.text.Normalizer
import java.util.UUID

data class VoicePlanRequest(val objective: String, val reviews: List<String>, val key: String)
data class VoicePlanPreview(val agents: List<String>, val verified: Boolean)
data class VoicePlanReceipt(val id: String, val status: String, val verified: Boolean, val summary: String = "")
data class WorkVoiceReply(val text: String, val stopVoice: Boolean = false)
data class WorkStopTicket(val session: String, val epoch: Long)
class VoiceWorkHttpError(val status: Int, message: String) : IllegalStateException(message)
interface VoiceWorkTransport {
    fun preview(request: VoicePlanRequest): VoicePlanPreview
    fun start(session: String)
    fun renew(session: String)
    fun stop(session: String)
    fun submit(request: VoicePlanRequest, session: String): VoicePlanReceipt
    fun read(id: String): VoicePlanReceipt
}

/** Pure owner-session state machine. Transport calls never hold the Stop lock. */
class VoiceWorkCoordinator(private val api: VoiceWorkTransport, private val now: () -> Long = System::currentTimeMillis) {
    private val lock = Any()
    private var epoch = 0L
    private var paused = false
    private data class Proposal(val request: VoicePlanRequest, val until: Long)
    private data class Session(val id: String, var started: Boolean = false)
    private var proposal: Proposal? = null
    private var session: Session? = null
    private val tracked = linkedSetOf<String>()
    private val terminal = linkedSetOf<String>()
    @Volatile var status: String = "No voice work requested."
        private set
    fun resume() = synchronized(lock) {
        if (paused) {
            epoch++; paused = false
            val warning = if (status.contains("unconfirmed") || status.contains("pending")) status else "Earlier work will not resume automatically."
            status = "Ready for a new owner request. $warning"
        }
    }
    private fun current(generation: Long) = synchronized(lock) { epoch == generation && !paused }
    fun revoke(): WorkStopTicket? = synchronized(lock) {
        if (paused && session == null) return@synchronized null
        epoch++; paused = true; proposal = null; tracked.clear(); terminal.clear()
        val id = session?.id; session = null
        status = if (id == null) "Local voice work stopped." else "Local voice work stopped; backend Stop confirmation pending."
        id?.let { WorkStopTicket(it, epoch) }
    }
    fun confirmStop(ticket: WorkStopTicket) {
        val message = try {
            api.stop(ticket.session)
            "Backend work session revoked. An in-flight provider call may finish; no new phase is authorized."
        } catch (_: Exception) {
            "Local work stopped. Backend Stop is unconfirmed; new phases expire when the 45-second lease ends."
        }
        synchronized(lock) { if (epoch == ticket.epoch) status = message }
    }
    fun heartbeat() {
        val active = synchronized(lock) { session?.takeIf { it.started && !paused } } ?: return
        try { api.renew(active.id) }
        catch (error: Exception) {
            synchronized(lock) {
                if (session === active) {
                    if (error is VoiceWorkHttpError && error.status in listOf(401, 403, 409)) {
                        epoch++; session = null; proposal = null
                        status = "Work session expired or permission was revoked. Previous work will not resume automatically."
                    } else status = "Work lease renewal is unconfirmed; new phases expire without contact."
                }
            }
        }
    }
    fun poll(): String? {
        val generation: Long; val ids: List<String>
        synchronized(lock) { if (paused) return null; generation = epoch; ids = tracked.toList() }
        if (ids.isEmpty()) return null
        val records = try {
            ids.map { id -> api.read(id).also { require(it.verified && it.id == id && it.status in PLAN_STATUSES) { "Unverified plan result" } } }
        } catch (error: Exception) {
            synchronized(lock) { if (epoch == generation && !paused) status = "Saved work status is currently unconfirmed. Refresh before assuming completion." }
            throw error
        }
        synchronized(lock) {
            if (epoch != generation || paused) return null
            terminal.clear(); terminal.addAll(records.filter { it.status in setOf("completed", "failed", "cancelled") }.map { it.id })
            status = records.joinToString("\n") { "Plan ${it.id.take(8)}: ${it.status}." + if (it.status == "completed" && it.summary.isNotBlank()) " ${it.summary.take(1000)}" else "" }
            return status
        }
    }
    fun handle(text: String, wakeNames: List<String> = emptyList()): WorkVoiceReply? {
        val words = commandWords(text, wakeNames)
        if (words in setOf("stop work", "stop all work", "emergency stop", "ruk jao", "kaam roko", "رک جاؤ", "کام روکو", "रुक जाओ")) {
            val ticket = revoke(); if (ticket != null) confirmStop(ticket)
            return WorkVoiceReply(status, stopVoice = true)
        }
        if (words in setOf("plan status", "work status", "kaam ki status", "plan ki status", "کام کی حالت")) {
            return WorkVoiceReply(poll() ?: "Is voice session mein koi tracked plan nahi. Saved plans Work panel mein dekhein.")
        }
        val generation = synchronized(lock) { if (paused) return WorkVoiceReply("Voice work paused hai. Resume voice dabayein."); epoch }
        val decision = when (words) {
            "haan", "han", "haan confirm karo", "yes", "confirm", "confirm karo", "ji haan", "run it", "ہاں", "جی ہاں", "हाँ", "हां" -> true
            "cancel", "cancel karo", "nahi", "nahin", "no", "نہیں", "منسوخ", "नहीं" -> false
            else -> null
        }
        val pending = synchronized(lock) { proposal }
        if (pending != null && decision != null) {
            if (!decision || now() > pending.until) {
                synchronized(lock) { if (epoch == generation) proposal = null }
                return WorkVoiceReply("Is proposal par nayi request nahi bheji. Pehle response lost hua ho to saved Work status check karein.")
            }
            try {
                val active = synchronized(lock) {
                    if (epoch != generation || paused) return null
                    session ?: Session(UUID.randomUUID().toString()).also { session = it }
                }
                if (!active.started) {
                    api.start(active.id)
                    synchronized(lock) { if (epoch != generation || session !== active || paused) return null; active.started = true }
                }
                if (!current(generation)) return null
                val receipt = api.submit(pending.request, active.id)
                require(receipt.verified && receipt.id.isNotBlank() && receipt.status in PLAN_STATUSES) { "Unverified work receipt" }
                synchronized(lock) {
                    if (epoch != generation || paused) return null
                    proposal = null
                    if (tracked.size < 8) tracked.add(receipt.id)
                    status = "Requested plan: ${receipt.status}. Queue receipt is not completion."
                }
                return WorkVoiceReply("Plan ka verified status ${receipt.status} hai. Queue hona completion nahi; work status bol kar actual result pooch sakte hain.")
            } catch (error: Exception) {
                if (!current(generation)) return null
                if (error is VoiceWorkHttpError && error.status in listOf(401, 403, 409)) synchronized(lock) { session = null }
                return WorkVoiceReply("Plan save/queue hone ki tasdeeq nahi hui. Dobara confirm par wahi request key rahegi; saved status bhi check kar sakte hain.")
            }
        }
        synchronized(lock) { if (epoch == generation) proposal = null }
        val reviews = reviewProfiles(words)
        if (reviews.isEmpty()) return null
        synchronized(lock) {
            if (tracked.size >= 8) {
                val finished = tracked.firstOrNull { it in terminal }
                if (finished == null) return WorkVoiceReply("Aath plans abhi track ho rahe hain. Pehle work status check karein; koi naya plan dispatch nahi kiya.")
                tracked.remove(finished); terminal.remove(finished)
            }
        }
        val request = VoicePlanRequest(text.trim().take(2000), reviews, UUID.randomUUID().toString())
        return try {
            val preview = api.preview(request)
            require(preview.verified && preview.agents.isNotEmpty()) { "Verified specialist preview unavailable" }
            synchronized(lock) {
                if (epoch != generation || paused) return null
                proposal = Proposal(request, now() + 60000)
            }
            WorkVoiceReply("Is internal review ke liye ${preview.agents.joinToString(", ")} ka plan hai. Existing permissions aur budget apply honge. Haan confirm ya cancel kahein.")
        } catch (_: Exception) {
            if (!current(generation)) null else WorkVoiceReply("Enabled specialist plan verify nahi hua. Work panel mein availability dekhein; koi task execute assume nahi kiya.")
        }
    }
    companion object {
        val PLAN_STATUSES = setOf("queued", "running", "partial", "cancelling", "completed", "failed", "cancelled")
        fun commandWords(text: String, wakeNames: List<String>): String {
            var words = normalize(text).removePrefix("hey ")
            for (name in wakeNames.map(::normalize).filter { it.length >= 2 }) if (words.startsWith("$name ")) { words = words.removePrefix("$name "); break }
            return words
        }
        fun normalize(value: String) = Normalizer.normalize(value, Normalizer.Form.NFKC).lowercase(java.util.Locale.ROOT)
            .replace(Regex("[^\\p{L}\\p{M}\\p{N}\\s]"), " ").replace(Regex("\\s+"), " ").trim()
        fun reviewProfiles(words: String): List<String> {
            if (!Regex("review|report|check|jaiza|جائزہ|رپورٹ|रिपोर्ट|जाँच").containsMatchIn(words)) return emptyList()
            return listOf(
                "operations" to "project|operation|delay|پروجیکٹ|منصوب|آپریشن|परियोजना|प्रोजेक्ट",
                "sales_crm" to "sales|crm|فروخت|سیلز|बिक्री|सेल्स",
                "lead_research" to "lead|research evidence|لیڈ|लीड",
                "email_calendar" to "inbox|calendar|meeting|ان باکس|کیلنڈر|میٹنگ|इनबॉक्स|कैलेंडर|मीटिंग",
                "daily_reporting" to "daily|company|business|rozana|کمپنی|روزانہ|کاروبار|कंपनी|रोजाना",
            ).filter { Regex(it.second).containsMatchIn(words) }.map { it.first }
        }
    }
}
