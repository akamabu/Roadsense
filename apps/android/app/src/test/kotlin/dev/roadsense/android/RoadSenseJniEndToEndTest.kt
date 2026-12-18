package dev.roadsense.android

import dev.roadsense.android.core.RoadSenseNativeBridge
import dev.roadsense.android.drive.FreeDriveController
import dev.roadsense.android.drive.GpxTrackParser
import dev.roadsense.android.drive.VoiceAlertSpeaker
import dev.roadsense.wear.huawei.BridgePolicy
import dev.roadsense.wear.huawei.ConnectedWearDevice
import dev.roadsense.wear.huawei.DeliveryChannel
import dev.roadsense.wear.huawei.HuaweiWearEngineAdapter
import dev.roadsense.wear.huawei.WatchPayloadCodec
import dev.roadsense.wear.huawei.WearEngineTransport
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

private class RecordingSpeaker : VoiceAlertSpeaker {
    val spoken = mutableListOf<Pair<String, Boolean>>()
    override fun speak(text: String, urgent: Boolean) {
        spoken += text to urgent
    }

    override fun close() = Unit
}

private class MockWearTransport(var appOpen: Boolean) : WearEngineTransport {
    val p2pPayloads = mutableListOf<String>()
    val fallbackNotes = mutableListOf<Pair<String, String>>()

    override fun findConnectedDevice(): ConnectedWearDevice =
        ConnectedWearDevice("gt4-test", "HUAWEI WATCH GT 4", isConnected = true)

    override fun pingWatchApp(deviceId: String, watchBundleName: String, callback: (Boolean) -> Unit) =
        callback(appOpen)

    override fun sendP2pBytes(
        deviceId: String,
        watchBundleName: String,
        watchCertFingerprintSha256: String,
        bytes: ByteArray,
        callback: (Boolean, String?) -> Unit
    ) {
        p2pPayloads += bytes.toString(Charsets.UTF_8)
        callback(true, null)
    }

    override fun sendTemplateNotification(
        deviceId: String,
        watchBundleName: String,
        title: String,
        text: String,
        callback: (Boolean, String?) -> Unit
    ) {
        fallbackNotes += title to text
        callback(true, null)
    }
}

class RoadSenseJniEndToEndTest {

    private fun testdataDir(): File {
        val prop = System.getProperty("roadsense.testdata.dir")
        val dir = if (!prop.isNullOrBlank()) File(prop) else File("../../testdata")
        check(dir.isDirectory) { "Không tìm thấy thư mục testdata tại ${dir.absolutePath}" }
        return dir
    }

    @Test
    fun `live Rust JNI replays expressway CT01 through controller, TTS, and Huawei Watch P2P + fallback`() {
        RoadSenseNativeBridge.ensureLoaded()
        assertEquals("0.1.0", RoadSenseNativeBridge.nativeVersion())
        assertEquals(60, RoadSenseNativeBridge.nativeDefaultSpeedLimitKmh("car_light", "dual_or_oneway_multilane", true))
        assertEquals(120, RoadSenseNativeBridge.nativeDefaultSpeedLimitKmh("car_light", "motorway", false))

        val ct01 = File(testdataDir(), "01-expressway-ct01")
        val gpxPoints = GpxTrackParser.parse(File(ct01, "track.gpx"))
        assertTrue(gpxPoints.size > 20)

        val wearTransport = MockWearTransport(appOpen = true)
        val wearAdapter = HuaweiWearEngineAdapter(
            transport = wearTransport,
            policy = BridgePolicy(watchCertFingerprintSha256 = "TEST_SHA256")
        )
        val speaker = RecordingSpeaker()

        val observedLimits = mutableSetOf<Int>()
        var sawOverspeed = false

        RoadSenseNativeBridge.openFromFiles(
            roadsPath = File(ct01, "roads.geojson").absolutePath,
            signsPath = File(ct01, "signs.geojson").absolutePath,
            vehicleClass = "car_light",
            initialUrban = false
        ).use { engine ->
            val controller = FreeDriveController(engine, wearAdapter, speaker)
            for ((idx, pt) in gpxPoints.withIndex()) {
                // Giả lập người dùng thoát app đồng hồ về mặt đồng hồ chính ở nửa sau hành trình
                if (idx >= gpxPoints.size / 2) {
                    wearTransport.appOpen = false
                }
                val snap = controller.onLocationFix(
                    timestampMs = pt.timestampMs,
                    lat = pt.lat,
                    lon = pt.lon,
                    speedKmh = pt.speedKmh,
                    headingDeg = pt.headingDeg,
                    accuracyM = pt.accuracyM
                )
                snap.speedLimitKmh?.let { observedLimits += it }
                if (snap.alertLevel == 3) {
                    sawOverspeed = true
                }
                val delivery = snap.watchDelivery!!
                assertTrue("Watch payload must fit < 256 B target, got ${delivery.payloadBytes}", delivery.withinTargetBudget)
                assertTrue(delivery.channel in setOf(DeliveryChannel.P2P, DeliveryChannel.NOTIFY_FALLBACK, DeliveryChannel.SKIPPED))
            }
        }

        assertTrue("Expected both 120 and 100 km/h speed limits, got $observedLimits", observedLimits.containsAll(listOf(120, 100)))
        assertTrue("Expected overspeed alert level 3 on CT.01", sawOverspeed)
        assertTrue("Expected Vietnamese TTS announcements", speaker.spoken.any { it.first.contains("Camera") || it.first.contains("Vượt tốc độ") })
        assertTrue("Expected P2P packets sent when watch app was open", wearTransport.p2pPayloads.isNotEmpty())
        assertTrue("Expected NOTIFY fallback messages after watch app closed", wearTransport.fallbackNotes.isNotEmpty())
        assertTrue(wearTransport.fallbackNotes.all { it.second.length <= WatchPayloadCodec.MAX_NOTIFY_CHARS })
    }

    @Test
    fun `live Rust JNI transitions urban boundary R420 and R421 accurately`() {
        RoadSenseNativeBridge.ensureLoaded()
        val r420Dir = File(testdataDir(), "03-urban-boundary-r420")
        val points = GpxTrackParser.parse(File(r420Dir, "track.gpx"))

        var enteredUrban = false
        var exitedUrbanAfterEntry = false

        RoadSenseNativeBridge.openFromFiles(
            roadsPath = File(r420Dir, "roads.geojson").absolutePath,
            signsPath = File(r420Dir, "signs.geojson").absolutePath,
            vehicleClass = "car_light",
            initialUrban = false
        ).use { engine ->
            val controller = FreeDriveController(engine)
            for (pt in points) {
                val snap = controller.onLocationFix(
                    pt.timestampMs,
                    pt.lat,
                    pt.lon,
                    pt.speedKmh,
                    pt.headingDeg,
                    pt.accuracyM
                )
                if (snap.inUrban && snap.speedLimitKmh == 50) {
                    enteredUrban = true
                }
                if (enteredUrban && !snap.inUrban && snap.speedLimitKmh == 80) {
                    exitedUrbanAfterEntry = true
                }
            }
        }

        assertTrue("Expected entering urban zone (50 km/h)", enteredUrban)
        assertTrue("Expected exiting urban zone (80 km/h)", exitedUrbanAfterEntry)
    }
}
