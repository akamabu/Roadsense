package dev.roadsense.android

import android.content.res.Configuration
import dev.roadsense.android.core.RoadSenseNativeBridge
import dev.roadsense.android.data.AutoProvinceSwitcher
import dev.roadsense.android.data.InstalledProvinceBBox
import dev.roadsense.android.data.MapStyleValidator
import dev.roadsense.android.data.ProvincePackRepository
import dev.roadsense.android.data.QuickPinDraft
import dev.roadsense.android.data.QuickPinModerationUploader
import dev.roadsense.android.drive.FreeDriveController
import dev.roadsense.android.drive.FreeDriveHudSnapshot
import dev.roadsense.android.drive.GpxTrackParser
import dev.roadsense.android.ui.CarHudPresenter
import dev.roadsense.android.ui.FloatingBubbleFormatter
import dev.roadsense.wear.huawei.WatchPayload
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.BufferedInputStream
import java.io.ByteArrayOutputStream
import java.io.Closeable
import java.io.File
import java.net.InetAddress
import java.net.ServerSocket
import java.net.SocketException
import java.nio.file.Files
import java.security.MessageDigest
import java.util.concurrent.Executors
import java.util.zip.GZIPOutputStream

class RealWorldFeaturesTest {

    private class MiniHttpServer(
        private val handler: (method: String, path: String, body: String) -> Pair<Int, ByteArray>
    ) : Closeable {
        private val server = ServerSocket(0, 16, InetAddress.getByName("127.0.0.1"))
        private val pool = Executors.newCachedThreadPool()
        val port: Int get() = server.localPort

        init {
            pool.execute {
                while (!server.isClosed) {
                    val sock = try {
                        server.accept()
                    } catch (_: SocketException) {
                        break
                    }
                    pool.execute handler@{
                        sock.use { client ->
                            val input = BufferedInputStream(client.getInputStream())
                            val headerBuf = ByteArrayOutputStream()
                            var cur: Int
                            var headerEnd = false
                            while (input.read().also { cur = it } != -1) {
                                headerBuf.write(cur)
                                val bytes = headerBuf.toByteArray()
                                val n = bytes.size
                                if (n >= 4 &&
                                    bytes[n - 4] == '\r'.code.toByte() &&
                                    bytes[n - 3] == '\n'.code.toByte() &&
                                    bytes[n - 2] == '\r'.code.toByte() &&
                                    bytes[n - 1] == '\n'.code.toByte()
                                ) {
                                    headerEnd = true
                                    break
                                }
                            }
                            if (!headerEnd && headerBuf.size() == 0) return@handler
                            val headerText = headerBuf.toString(Charsets.UTF_8.name())
                            val lines = headerText.split("\r\n")
                            val requestParts = lines.firstOrNull()?.split(" ") ?: emptyList()
                            val method = requestParts.getOrNull(0) ?: "GET"
                            val path = requestParts.getOrNull(1)?.substringBefore('?') ?: "/"
                            val contentLen = lines
                                .firstOrNull { it.startsWith("Content-Length:", ignoreCase = true) }
                                ?.substringAfter(':')
                                ?.trim()
                                ?.toIntOrNull() ?: 0
                            val bodyBytes = ByteArray(contentLen)
                            var read = 0
                            while (read < contentLen) {
                                val r = input.read(bodyBytes, read, contentLen - read)
                                if (r <= 0) break
                                read += r
                            }
                            val body = String(bodyBytes, 0, read, Charsets.UTF_8)
                            val (status, respBytes) = handler(method, path, body)
                            val statusText = when (status) {
                                200 -> "OK"
                                201 -> "Created"
                                404 -> "Not Found"
                                else -> "Error"
                            }
                            val out = client.getOutputStream()
                            val headers = (
                                "HTTP/1.1 $status $statusText\r\n" +
                                    "Content-Length: ${respBytes.size}\r\n" +
                                    "Connection: close\r\n\r\n"
                                ).toByteArray(Charsets.UTF_8)
                            out.write(headers)
                            out.write(respBytes)
                            out.flush()
                        }
                    }
                }
            }
        }

        override fun close() {
            runCatching { server.close() }
            pool.shutdownNow()
        }
    }

    private fun testdataDir(): File {
        val prop = System.getProperty("roadsense.testdata.dir")
        val dir = if (!prop.isNullOrBlank()) File(prop) else File("../../testdata")
        check(dir.isDirectory) { "Không tìm thấy testdata tại ${dir.absolutePath}" }
        return dir
    }

    private fun gzipBytes(text: String): ByteArray {
        val out = ByteArrayOutputStream()
        GZIPOutputStream(out).use { it.write(text.toByteArray(Charsets.UTF_8)) }
        return out.toByteArray()
    }

    private fun sha256Hex(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    @Test
    fun `live JNI handles Ring Road 3 elevated anti-jump, per-lane speed, scorecard and anonymized GPX`() {
        val dir = File(testdataDir(), "08-elevated-ringroad-vanhdai3")
        val points = GpxTrackParser.parse(File(dir, "track.gpx"))
        assertTrue(points.size >= 20)

        RoadSenseNativeBridge.openFromFiles(
            roadsPath = File(dir, "roads.geojson").absolutePath,
            signsPath = File(dir, "signs.geojson").absolutePath,
            vehicleClass = "car_light",
            initialUrban = false
        ).use { engine ->
            val ctrl = FreeDriveController(engine)
            ctrl.changeLane(1)
            val snap1 = ctrl.onLocationFix(
                points[5].timestampMs,
                points[5].lat,
                points[5].lon,
                points[5].speedKmh,
                points[5].headingDeg,
                points[5].accuracyM
            )
            assertEquals(801L, snap1.matchedWay)
            assertEquals(1, snap1.roadLayer)
            assertTrue(snap1.onElevatedWay)
            assertEquals(80, snap1.speedLimitKmh)

            // Làn 3 trên Vành đai 3 có maxspeed_lanes[2] = 60 km/h
            ctrl.changeLane(3)
            for (pt in points.drop(6)) {
                val snap = ctrl.onLocationFix(
                    pt.timestampMs,
                    pt.lat,
                    pt.lon,
                    pt.speedKmh,
                    pt.headingDeg,
                    pt.accuracyM
                )
                assertEquals(801L, snap.matchedWay)
                assertEquals(60, snap.speedLimitKmh)
            }

            val scorecard = ctrl.tripScorecard()
            assertNotNull(scorecard)
            assertTrue(scorecard!!.totalDistanceM > 500)
            assertTrue(scorecard.overspeedEvents >= 1)
            assertTrue(scorecard.safetyScore in 0..100)

            val anonGpx = ctrl.exportAnonymizedGpx(300.0)
            assertTrue(anonGpx.contains("<gpx version=\"1.1\""))
            assertFalse(anonGpx.contains("21.00050"))
            assertFalse(anonGpx.contains("21.01050"))
        }
    }

    @Test
    fun `ProvincePackRepository downloads pack over HTTP and rejects tampered SHA-256`() {
        val tmpRoot = Files.createTempDirectory("rs-repo-test").toFile()
        val packDir = File(tmpRoot, "packs")
        val attrText = "© OpenStreetMap contributors (ODbL 1.0)\n"
        val signsGz = gzipBytes("""{"type":"FeatureCollection","features":[]}""")
        val roadsGz = gzipBytes("""{"type":"FeatureCollection","features":[]}""")
        val attrBytes = attrText.toByteArray(Charsets.UTF_8)

        val manifestJson = JSONObject().apply {
            put("pack_version", "1.0.0")
            put("schema_version", "1.0.0")
            put("province_iso", "VN-HN")
            put("province_name", "Thành phố Hà Nội")
            put("province_slug", "thanh-pho-ha-noi")
            put("osm_timestamp", "2026-12-18T00:00:00Z")
            put("border_buffer_m", 500)
            put("bbox", listOf(105.28, 20.56, 106.02, 21.39))
            put("sign_count", 0)
            put("road_count", 0)
            put("license", "ODbL-1.0")
            put("attribution", "© OpenStreetMap contributors")
            put(
                "files",
                listOf(
                    mapOf("name" to "signs.geojson.gz", "bytes" to signsGz.size, "sha256" to sha256Hex(signsGz)),
                    mapOf("name" to "roads.geojson.gz", "bytes" to roadsGz.size, "sha256" to sha256Hex(roadsGz)),
                    mapOf("name" to "ATTRIBUTION.txt", "bytes" to attrBytes.size, "sha256" to sha256Hex(attrBytes))
                )
            )
        }.toString()
        val manifestBytes = manifestJson.toByteArray(Charsets.UTF_8)

        val catalogJson = JSONObject().apply {
            put("catalog_version", "1.0.0")
            put("generated_at", "2026-12-18T00:00:00Z")
            put("osm_timestamp", "2026-12-18T00:00:00Z")
            put("border_buffer_m", 500)
            put("license", "ODbL-1.0")
            put("attribution", "© OpenStreetMap contributors")
            put(
                "provinces",
                listOf(
                    mapOf(
                        "iso" to "VN-HN",
                        "name" to "Thành phố Hà Nội",
                        "slug" to "thanh-pho-ha-noi",
                        "sign_count" to 0,
                        "road_count" to 0,
                        "total_bytes" to (signsGz.size + roadsGz.size + attrBytes.size),
                        "manifest_path" to "vn-hn-thanh-pho-ha-noi/manifest.json",
                        "manifest_sha256" to sha256Hex(manifestBytes)
                    )
                )
            )
        }.toString()

        var tamperSigns = false
        val server = MiniHttpServer { _, path, _ ->
            when (path) {
                "/catalog.json" -> 200 to catalogJson.toByteArray(Charsets.UTF_8)
                "/vn-hn-thanh-pho-ha-noi/manifest.json" -> 200 to manifestBytes
                "/vn-hn-thanh-pho-ha-noi/signs.geojson.gz" ->
                    200 to (if (tamperSigns) "tampered".toByteArray() else signsGz)
                "/vn-hn-thanh-pho-ha-noi/roads.geojson.gz" -> 200 to roadsGz
                "/vn-hn-thanh-pho-ha-noi/ATTRIBUTION.txt" -> 200 to attrBytes
                else -> 404 to ByteArray(0)
            }
        }
        try {
            val baseUrl = "http://127.0.0.1:${server.port}"
            val cat = ProvincePackRepository.fetchRemoteCatalog("$baseUrl/catalog.json")
            assertEquals(1, cat.provinces.size)

            val installed = ProvincePackRepository.installProvinceFromCatalog(
                packsRoot = packDir,
                entry = cat.provinces.first(),
                catalogBaseUrl = baseUrl
            )
            assertEquals("VN-HN", installed.manifest.provinceIso)
            assertEquals(1, ProvincePackRepository.listInstalledPacks(packDir).size)

            tamperSigns = true
            var failedTamper = false
            try {
                ProvincePackRepository.installProvinceFromCatalog(
                    packsRoot = File(tmpRoot, "packs_bad"),
                    entry = cat.provinces.first(),
                    catalogBaseUrl = baseUrl
                )
            } catch (_: IllegalStateException) {
                failedTamper = true
            }
            assertTrue("Tampered SHA-256 must fail verification", failedTamper)
        } finally {
            server.close()
            tmpRoot.deleteRecursively()
        }
    }

    @Test
    fun `AutoProvinceSwitcher applies hysteresis across borders and switches cleanly`() {
        val hnDir = File("/tmp/vn-hn")
        val nbDir = File("/tmp/vn-nb")
        val switcher = AutoProvinceSwitcher(
            initialActiveIso = "VN-HN",
            packs = listOf(
                InstalledProvinceBBox("VN-HN", "Hà Nội", hnDir, 105.5, 20.6, 106.0, 21.3),
                InstalledProvinceBBox("VN-NB", "Ninh Bình", nbDir, 105.6, 20.0, 106.2, 20.6)
            ),
            hysteresisDeg = 0.003
        )

        // Vẫn trong vùng đệm 330m sát biên giới (lat = 20.598) -> chưa chuyển
        assertNull(switcher.evaluate(20.598, 105.8))
        // Đi sâu vào Ninh Bình (lat = 20.55) -> chuyển sang VN-NB
        val sw = switcher.evaluate(20.55, 105.8)
        assertNotNull(sw)
        assertEquals("VN-NB", sw!!.targetIso)
        assertEquals("VN-NB", switcher.activeIso)
    }

    @Test
    fun `QuickPinModerationUploader enforces privacy blur and posts valid JSON to HTTP endpoint`() {
        val received = mutableListOf<String>()
        val server = MiniHttpServer { _, path, body ->
            if (path == "/api/reports") {
                synchronized(received) { received.add(body) }
                201 to """{"id":"rep-100","status":"pending"}""".toByteArray(Charsets.UTF_8)
            } else {
                404 to ByteArray(0)
            }
        }
        try {
            val pin = QuickPinDraft(
                id = "pin-01",
                timestampMs = 1_797_580_800_000L,
                lat = 21.005,
                lon = 105.785,
                bearingDeg = 0,
                speedKmh = 78,
                kind = "speed_camera",
                suggestedValue = 80,
                note = "Vành đai 3 trên cao"
            )
            var rejectedUnblurred = false
            try {
                QuickPinModerationUploader.uploadPins(
                    serverBaseUrl = "http://127.0.0.1:${server.port}",
                    pins = listOf(pin),
                    facesAndPlatesBlurred = false
                )
            } catch (_: IllegalArgumentException) {
                rejectedUnblurred = true
            }
            assertTrue(rejectedUnblurred)

            val summary = QuickPinModerationUploader.uploadPins(
                serverBaseUrl = "http://127.0.0.1:${server.port}",
                pins = listOf(pin),
                facesAndPlatesBlurred = true
            )
            assertEquals(1, summary.uploadedCount)
            assertEquals(0, summary.failedCount)
            assertEquals("rep-100", summary.createdIds.single())
            val obj = JSONObject(received.single())
            assertEquals("speed_camera", obj.getString("kind"))
            assertEquals("user_report", obj.getString("source"))
        } finally {
            server.close()
        }
    }

    @Test
    fun `FloatingBubbleFormatter, CarHudPresenter, MapStyleValidator and bundled provinces validate cleanly`() {
        val snap = FreeDriveHudSnapshot(
            speedKmh = 88,
            speedLimitKmh = 80,
            inUrban = false,
            noOvertaking = false,
            gpsDegraded = false,
            alertLevel = 3,
            primaryUpcoming = null,
            latestEvents = emptyList(),
            watchPayload = WatchPayload(v = 1, spd = 88, lim = 80, lvl = 3),
            watchDelivery = null,
            safeDistanceM = 75,
            wetRoad = true,
            onElevatedWay = true,
            roadLayer = 1
        )
        val bubble = FloatingBubbleFormatter.format(snap)
        assertEquals("88", bubble.speedText)
        assertEquals("80", bubble.limitText)
        assertTrue(bubble.urgent)

        assertTrue(CarHudPresenter.isCarUiMode(Configuration.UI_MODE_TYPE_CAR))
        val carUi = CarHudPresenter.format(snap, carModeActive = true)
        assertTrue(carUi.title.contains("VƯỢT TỐC ĐỘ"))
        assertTrue(carUi.subtitle.contains("Cầu vượt"))

        val styleFile = File("src/main/assets/map-style-vn.json")
        val resolvedStyle = if (styleFile.isFile) styleFile else File("apps/android/app/src/main/assets/map-style-vn.json")
        val validated = MapStyleValidator.validate(resolvedStyle.readText(Charsets.UTF_8))
        assertTrue(validated.attribution.contains("OpenStreetMap"))
        assertEquals(3, validated.sovereigntyLabels.size)

        val provFile = File("src/main/assets/provinces-vn-34.json")
        val resolvedProv = if (provFile.isFile) provFile else File("apps/android/app/src/main/assets/provinces-vn-34.json")
        val provinces = ProvincePackRepository.parseBundledProvincesJson(resolvedProv.readText(Charsets.UTF_8))
        assertEquals(34, provinces.size)
    }
}
