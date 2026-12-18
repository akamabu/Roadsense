package dev.roadsense.android

import dev.roadsense.android.core.RoadSenseNativeBridge
import dev.roadsense.android.data.QuickPinStore
import dev.roadsense.android.drive.FreeDriveController
import dev.roadsense.android.drive.GpxTrackParser
import dev.roadsense.android.drive.VoiceAlertSpeaker
import dev.roadsense.wear.huawei.BridgePolicy
import dev.roadsense.wear.huawei.ConnectedWearDevice
import dev.roadsense.wear.huawei.DeliveryChannel
import dev.roadsense.wear.huawei.HuaweiWearEngineAdapter
import dev.roadsense.wear.huawei.WearEngineTransport
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

private class CountingVoiceSpeaker : VoiceAlertSpeaker {
    val lines = mutableListOf<String>()
    override fun speak(text: String, urgent: Boolean) {
        lines += text
    }

    override fun close() = Unit
}

private class TestWearTransport : WearEngineTransport {
    val sent = mutableListOf<String>()
    override fun findConnectedDevice(): ConnectedWearDevice =
        ConnectedWearDevice("watch-1", "HUAWEI WATCH FIT 3", true)

    override fun pingWatchApp(deviceId: String, watchBundleName: String, callback: (Boolean) -> Unit) =
        callback(true)

    override fun sendP2pBytes(
        deviceId: String,
        watchBundleName: String,
        watchCertFingerprintSha256: String,
        bytes: ByteArray,
        callback: (Boolean, String?) -> Unit
    ) {
        sent += bytes.toString(Charsets.UTF_8)
        callback(true, null)
    }

    override fun sendTemplateNotification(
        deviceId: String,
        watchBundleName: String,
        title: String,
        text: String,
        callback: (Boolean, String?) -> Unit
    ) = callback(true, null)
}

class QuickPinAndCraftsmanshipTest {

    private fun testdataDir(): File {
        val prop = System.getProperty("roadsense.testdata.dir")
        val dir = if (!prop.isNullOrBlank()) File(prop) else File("../../testdata")
        check(dir.isDirectory) { "Không tìm thấy testdata tại ${dir.absolutePath}" }
        return dir
    }

    @Test
    fun `QuickPinStore persists drafts and exports moderation report JSON`() {
        val tmpDir = Files.createTempDirectory("roadsense-quickpin").toFile()
        try {
            val store = QuickPinStore(File(tmpDir, "pins.jsonl"))
            val pin = store.appendPin(
                timestampMs = 1_797_580_810_000L,
                lat = 10.8054,
                lon = 106.7000,
                bearingDeg = 365,
                speedKmh = 98,
                kind = "speed_camera",
                suggestedValue = 100,
                note = "Camera mới lắp"
            )
            assertEquals(5, pin.bearingDeg)
            val list = store.listPins()
            assertEquals(1, list.size)

            val reportObj = JSONObject(
                QuickPinStore.toModerationReportJson(pin, "mapillary:photo-999")
            )
            assertEquals("speed_camera", reportObj.getString("kind"))
            assertEquals(5, reportObj.getInt("bearing"))
            assertEquals(100, reportObj.getInt("value"))
            assertEquals("user_report", reportObj.getString("source"))
        } finally {
            tmpDir.deleteRecursively()
        }
    }

    @Test
    fun `quiet watch-only mode suppresses TTS while still sending watch alerts, plus JNI safe distance & scenarios 06 and 07`() {
        RoadSenseNativeBridge.ensureLoaded()
        assertEquals(-1, RoadSenseNativeBridge.nativeSafeDistanceM(50, false))
        assertEquals(70, RoadSenseNativeBridge.nativeSafeDistanceM(100, false))
        assertEquals(95, RoadSenseNativeBridge.nativeSafeDistanceM(100, true))

        // Kịch bản 06: đo tốc độ trung bình với chế độ Gia đình đang ngủ
        val s06 = File(testdataDir(), "06-average-speed-zone")
        val fixes06 = GpxTrackParser.parse(File(s06, "track.gpx"))
        val speaker06 = CountingVoiceSpeaker()
        val transport06 = TestWearTransport()
        val adapter06 = HuaweiWearEngineAdapter(transport06, BridgePolicy(watchCertFingerprintSha256 = "TEST"))

        var sawAvgZone = false
        RoadSenseNativeBridge.openFromFiles(
            File(s06, "roads.geojson").absolutePath,
            File(s06, "signs.geojson").absolutePath,
            "car_light",
            false
        ).use { engine ->
            val ctrl = FreeDriveController(engine, adapter06, speaker06)
            ctrl.quietWatchOnlyMode = true
            for (pt in fixes06) {
                val snap = ctrl.onLocationFix(pt.timestampMs, pt.lat, pt.lon, pt.speedKmh, pt.headingDeg, pt.accuracyM)
                if (snap.averageSpeedZone != null) {
                    sawAvgZone = true
                }
                assertEquals(DeliveryChannel.P2P, snap.watchDelivery?.channel)
                assertTrue(snap.quietWatchOnlyMode)
            }
        }
        assertTrue(sawAvgZone)
        assertTrue("Quiet mode must suppress all TTS speech", speaker06.lines.isEmpty())
        assertEquals(fixes06.size, transport06.sent.size)

        // Kịch bản 07: lọc theo làn 1 + đường trơn + coalesced TTS
        val s07 = File(testdataDir(), "07-time-lane-speed-cliff")
        val fixes07 = GpxTrackParser.parse(File(s07, "track.gpx"))
        val speaker07 = CountingVoiceSpeaker()
        val sawForbidden = mutableListOf<String>()
        var sawWetSafeDist: Int? = null
        RoadSenseNativeBridge.openFromFiles(
            File(s07, "roads.geojson").absolutePath,
            File(s07, "signs.geojson").absolutePath,
            "car_light",
            false
        ).use { engine ->
            val ctrl = FreeDriveController(engine, null, speaker07)
            assertTrue(ctrl.changeLane(1))
            assertTrue(ctrl.setWetRoad(true))
            for (pt in fixes07) {
                val snap = ctrl.onLocationFix(pt.timestampMs, pt.lat, pt.lon, pt.speedKmh, pt.headingDeg, pt.accuracyM)
                assertTrue(snap.wetRoad)
                if (snap.safeDistanceM != null) {
                    sawWetSafeDist = snap.safeDistanceM
                }
                for (ev in snap.latestEvents) {
                    if (ev.signId != null) {
                        sawForbidden += ev.signId!!
                    }
                }
            }
        }
        assertNotNull(sawWetSafeDist)
        assertEquals(75, sawWetSafeDist)
        assertFalse(sawForbidden.contains("osm:node/701-spd40-l2-only"))
        assertFalse(sawForbidden.contains("osm:node/701-noturn-night"))
        assertTrue(speaker07.lines.isNotEmpty())
    }
}
