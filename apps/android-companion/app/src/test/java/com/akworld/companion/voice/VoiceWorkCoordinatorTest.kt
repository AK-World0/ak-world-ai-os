package com.akworld.companion.voice

import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.FutureTask

class VoiceWorkCoordinatorTest {
    private open class Transport : VoiceWorkTransport {
        val requests = mutableListOf<VoicePlanRequest>()
        val starts = mutableListOf<String>()
        val stops = mutableListOf<String>()
        var failure = false
        var renewalFailure = false
        var outcome = "queued"
        override fun preview(request: VoicePlanRequest) = VoicePlanPreview(listOf("Operations Manager"), true)
        override fun start(session: String) { starts.add(session) }
        override fun renew(session: String) { if (renewalFailure) throw VoiceWorkHttpError(409, "expired") }
        override fun stop(session: String) { stops.add(session) }
        override fun submit(request: VoicePlanRequest, session: String): VoicePlanReceipt {
            requests.add(request)
            if (failure) { failure = false; throw IllegalStateException("response lost") }
            return VoicePlanReceipt("owned-plan", outcome, true)
        }
        override fun read(id: String) = VoicePlanReceipt(id, outcome, true)
    }
    @Test fun previewConfirmationAndActualStatus() {
        val api = Transport(); val work = VoiceWorkCoordinator(api)
        assertTrue(work.handle("Astra project aur sales report do", listOf("Astra"))!!.text.contains("confirm"))
        assertEquals(0, api.requests.size)
        work.handle("Astra haan", listOf("Astra"))
        assertEquals(listOf("operations", "sales_crm"), api.requests.single().reviews)
        assertTrue(work.poll()!!.contains("queued")); api.outcome = "completed"
        assertTrue(work.handle("work status")!!.text.contains("completed"))
    }
    @Test fun lostResponseKeepsSameRequestAndSession() {
        val api = Transport(); api.failure = true; val work = VoiceWorkCoordinator(api)
        work.handle("project review karo"); work.handle("haan"); work.handle("haan")
        assertEquals(2, api.requests.size); assertEquals(api.requests[0].key, api.requests[1].key)
        assertEquals(1, api.starts.size)
    }
    @Test fun cancelAndUnrelatedYesNeverDispatch() {
        val api = Transport(); val work = VoiceWorkCoordinator(api)
        work.handle("sales report do"); work.handle("cancel")
        work.handle("project review karo"); work.handle("yes open banking app")
        assertEquals(0, api.requests.size); assertEquals(0, api.starts.size)
    }
    @Test fun stopWhilePreviewIsPendingDiscardsLateProposal() {
        val entered = CountDownLatch(1); val release = CountDownLatch(1)
        val api = object : Transport() {
            override fun preview(request: VoicePlanRequest): VoicePlanPreview { entered.countDown(); assertTrue(release.await(2, TimeUnit.SECONDS)); return super.preview(request) }
        }
        val work = VoiceWorkCoordinator(api)
        val future = FutureTask { work.handle("project review karo") }; val thread = Thread(future); thread.start()
        assertTrue(entered.await(2, TimeUnit.SECONDS)); work.revoke(); release.countDown(); thread.join(2500)
        assertFalse(thread.isAlive); assertNull(future.get(2, TimeUnit.SECONDS)); work.handle("haan"); assertEquals(0, api.requests.size)
    }
    @Test fun stopBeforeStartReturnsCannotSubmitLateWork() {
        val entered = CountDownLatch(1); val release = CountDownLatch(1)
        val api = object : Transport() {
            override fun start(session: String) { super.start(session); entered.countDown(); assertTrue(release.await(2, TimeUnit.SECONDS)) }
        }
        val work = VoiceWorkCoordinator(api); work.handle("project review karo")
        val future = FutureTask { work.handle("haan") }; val thread = Thread(future); thread.start()
        assertTrue(entered.await(2, TimeUnit.SECONDS)); val ticket = work.revoke()!!; work.confirmStop(ticket)
        release.countDown(); thread.join(2500)
        assertNull(future.get(2, TimeUnit.SECONDS)); assertEquals(listOf(ticket.session), api.stops); assertEquals(0, api.requests.size)
    }
    @Test fun expiredLeaseDoesNotResumeOldWork() {
        val api = Transport(); val work = VoiceWorkCoordinator(api)
        work.handle("project review karo"); work.handle("haan"); api.renewalFailure = true; work.heartbeat()
        assertEquals(1, api.starts.size); work.handle("haan"); assertEquals(1, api.requests.size)
        work.handle("sales report do"); work.handle("haan"); assertEquals(2, api.starts.size)
        assertNotEquals(api.starts[0], api.starts[1])
    }
    @Test fun expiredConfirmationDoesNotDispatch() {
        var clock = 1000L; val api = Transport(); val work = VoiceWorkCoordinator(api) { clock }
        work.handle("project review karo"); clock += 60001; work.handle("haan")
        assertEquals(0, api.requests.size)
    }
    @Test fun unconfirmedStopStaysVisibleAndCannotBeOverwrittenByRepeatedStop() {
        val api = object : Transport() { override fun stop(session: String) { throw IllegalStateException("offline") } }
        val work = VoiceWorkCoordinator(api); work.handle("project review karo"); work.handle("haan")
        work.confirmStop(work.revoke()!!); assertTrue(work.status.contains("unconfirmed"))
        assertNull(work.revoke()); assertTrue(work.status.contains("unconfirmed"))
    }
    @Test fun unsupportedTopicsAndUnicodeProfilesAreBounded() {
        assertTrue(VoiceWorkCoordinator.reviewProfiles("website traffic report").isEmpty())
        assertEquals(listOf("operations"), VoiceWorkCoordinator.reviewProfiles(VoiceWorkCoordinator.normalize("प्रोजेक्ट रिपोर्ट")))
        assertEquals(listOf("sales_crm"), VoiceWorkCoordinator.reviewProfiles(VoiceWorkCoordinator.normalize("سیلز رپورٹ")))
    }
    @Test fun lateStopConfirmationCannotOverwriteNewSession() {
        val api = Transport(); val work = VoiceWorkCoordinator(api)
        work.handle("project review karo"); work.handle("haan"); val old = work.revoke()!!
        work.resume(); work.handle("sales report do"); work.handle("haan")
        val status = work.status; work.confirmStop(old); assertEquals(status, work.status)
    }
    @Test fun wrongOrMissingPlanEvidenceStaysUnconfirmed() {
        val api = object : Transport() { override fun read(id: String) = VoicePlanReceipt("different-plan", "completed", true) }
        val work = VoiceWorkCoordinator(api); work.handle("project review karo"); work.handle("haan")
        try { work.poll(); fail("Wrong plan must be rejected") } catch (_: IllegalArgumentException) { }
        assertTrue(work.status.contains("unconfirmed")); assertFalse(work.status.contains("confirmed complete"))
    }

    @Test fun trackingLimitNeverDispatchesAnUntrackedNinthPlanAndRetiresTerminalHistory() {
        val api = object : Transport() {
            override fun submit(request: VoicePlanRequest, session: String): VoicePlanReceipt {
                requests.add(request); return VoicePlanReceipt("owned-plan-${requests.size}", "queued", true)
            }
        }
        val work = VoiceWorkCoordinator(api)
        repeat(8) { work.handle("project review karo"); work.handle("haan") }
        assertTrue(work.handle("sales report do")!!.text.contains("Aath")); assertEquals(8, api.requests.size)
        api.outcome = "completed"; work.poll()
        work.handle("sales report do"); work.handle("haan"); assertEquals(9, api.requests.size)
    }

}
