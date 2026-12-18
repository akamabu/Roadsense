package dev.roadsense.wear.huawei

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

private class FakeWearEngineTransport(
    var connectedDevice: ConnectedWearDevice? = ConnectedWearDevice("huawei-watch-1", "HUAWEI WATCH GT 4", true),
    var watchAppReachable: Boolean = true,
    var p2pSucceeds: Boolean = true,
    var notifySucceeds: Boolean = true
) : WearEngineTransport {
    var pingCalls = 0
    val sentP2p = mutableListOf<ByteArray>()
    val sentNotifications = mutableListOf<Pair<String, String>>()

    override fun findConnectedDevice(): ConnectedWearDevice? = connectedDevice

    override fun pingWatchApp(
        deviceId: String,
        watchBundleName: String,
        callback: (appReachable: Boolean) -> Unit
    ) {
        pingCalls += 1
        callback(watchAppReachable)
    }

    override fun sendP2pBytes(
        deviceId: String,
        watchBundleName: String,
        watchCertFingerprintSha256: String,
        bytes: ByteArray,
        callback: (ok: Boolean, error: String?) -> Unit
    ) {
        sentP2p += bytes
        callback(p2pSucceeds, if (p2pSucceeds) null else "P2P channel failed")
    }

    override fun sendTemplateNotification(
        deviceId: String,
        watchBundleName: String,
        title: String,
        text: String,
        callback: (ok: Boolean, error: String?) -> Unit
    ) {
        sentNotifications += title to text
        callback(notifySucceeds, if (notifySucceeds) null else "NOTIFY rejected")
    }
}

class HuaweiWearEngineAdapterTest {

    private fun adapter(transport: FakeWearEngineTransport): HuaweiWearEngineAdapter {
        return HuaweiWearEngineAdapter(
            transport = transport,
            policy = BridgePolicy(
                watchCertFingerprintSha256 = "00:11:22:33",
                pingCacheMs = 4_000L,
                fallbackNotifyCooldownMs = 8_000L
            )
        )
    }

    @Test
    fun `prefers P2P and caches ping when watch app stays open`() {
        val transport = FakeWearEngineTransport(watchAppReachable = true)
        val bridge = adapter(transport)
        val outcomes = mutableListOf<DeliveryOutcome>()

        val p1 = WatchPayload(spd = 60, lim = 60, lvl = 1)
        bridge.pushState(p1, nowMs = 1_000L) { outcomes += it }
        bridge.pushState(p1.copy(spd = 65, lvl = 3), nowMs = 2_500L) { outcomes += it }
        bridge.pushState(p1.copy(spd = 58, lvl = 0), nowMs = 5_500L) { outcomes += it }

        assertEquals(3, outcomes.size)
        assertTrue(outcomes.all { it.channel == DeliveryChannel.P2P && it.success && it.withinTargetBudget })
        assertEquals(2, transport.pingCalls) // first at 1000ms, cached at 2500ms, refreshed at 5500ms
        assertEquals(3, transport.sentP2p.size)
        assertEquals(0, transport.sentNotifications.size)
    }

    @Test
    fun `falls back to NOTIFY when watch app closes for lvl 2 plus and skips lower lvl`() {
        val transport = FakeWearEngineTransport(watchAppReachable = false)
        val bridge = adapter(transport)
        val outcomes = mutableListOf<DeliveryOutcome>()

        bridge.pushState(WatchPayload(spd = 50, lim = 60, lvl = 1), nowMs = 1_000L) { outcomes += it }
        assertEquals(DeliveryChannel.SKIPPED, outcomes.last().channel)
        assertTrue(outcomes.last().success)
        assertEquals(0, transport.sentNotifications.size)

        bridge.pushState(WatchPayload(spd = 58, lim = 60, nxt = WatchNextAlert("cam", 300), lvl = 2), nowMs = 2_000L) { outcomes += it }
        assertEquals(DeliveryChannel.NOTIFY_FALLBACK, outcomes.last().channel)
        assertEquals(1, transport.sentNotifications.size)

        // Within 8s cooldown and same lvl=2 -> skipped
        bridge.pushState(WatchPayload(spd = 59, lim = 60, nxt = WatchNextAlert("cam", 250), lvl = 2), nowMs = 5_000L) { outcomes += it }
        assertEquals(DeliveryChannel.SKIPPED, outcomes.last().channel)
        assertEquals(1, transport.sentNotifications.size)

        // Level escalates 2 -> 3 (overspeed): bypasses cooldown immediately
        bridge.pushState(WatchPayload(spd = 67, lim = 60, lvl = 3), nowMs = 5_500L) { outcomes += it }
        assertEquals(DeliveryChannel.NOTIFY_FALLBACK, outcomes.last().channel)
        assertEquals(2, transport.sentNotifications.size)
        assertEquals("VƯỢT TỐC ĐỘ", transport.sentNotifications.last().first)

        // After 8s cooldown elapsed -> sends again
        bridge.pushState(WatchPayload(spd = 66, lim = 60, lvl = 3), nowMs = 14_000L) { outcomes += it }
        assertEquals(DeliveryChannel.NOTIFY_FALLBACK, outcomes.last().channel)
        assertEquals(3, transport.sentNotifications.size)
    }

    @Test
    fun `skips cleanly when watch is disconnected`() {
        val transport = FakeWearEngineTransport(connectedDevice = null)
        val bridge = adapter(transport)
        var outcome: DeliveryOutcome? = null

        bridge.pushState(WatchPayload(spd = 40, lim = 50, lvl = 0), nowMs = 1_000L) { outcome = it }

        assertEquals(DeliveryChannel.SKIPPED, outcome?.channel)
        assertFalse(outcome?.success ?: true)
    }
}
