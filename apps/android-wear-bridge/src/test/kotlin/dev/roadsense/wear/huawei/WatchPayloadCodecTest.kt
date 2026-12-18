package dev.roadsense.wear.huawei

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class WatchPayloadCodecTest {

    @Test
    fun `encodeMinifiedJson supports all 11 next alert kinds under 256 bytes`() {
        for (kind in WatchPayloadCodec.ALLOWED_NEXT_KINDS) {
            val payload = WatchPayload(
                v = 1,
                spd = 82,
                lim = 80,
                urb = false,
                ovt = kind == "ovt",
                nxt = WatchNextAlert(k = kind, d = 420, lim = if (kind == "spd") 60 else null),
                lvl = 2
            )
            val bytes = WatchPayloadCodec.encodeMinifiedJson(payload)
            val json = bytes.toString(Charsets.UTF_8)
            assertTrue("Expected compact JSON under 256 B for $kind, got ${bytes.size} B", WatchPayloadCodec.isWithinTargetBudget(bytes))
            assertTrue("Expected strict Wear Engine < 1024 B limit", bytes.size < WatchPayloadCodec.MAX_WEAR_ENGINE_BYTES)
            assertFalse("Minified JSON must not contain spaces", json.contains(": "))
            assertTrue("Expected nxt.k=$kind in $json", json.contains("\"k\":\"$kind\""))
        }
    }

    @Test
    fun `validate rejects invalid protocol version, speed, limit, distance, and sign kind`() {
        val invalidCases = listOf(
            WatchPayload(v = 2, spd = 50, lim = 50, lvl = 0),
            WatchPayload(v = 1, spd = 251, lim = 50, lvl = 0),
            WatchPayload(v = 1, spd = -1, lim = 50, lvl = 0),
            WatchPayload(v = 1, spd = 50, lim = 4, lvl = 0),
            WatchPayload(v = 1, spd = 50, lim = 121, lvl = 0),
            WatchPayload(v = 1, spd = 50, lim = 50, lvl = 4),
            WatchPayload(v = 1, spd = 50, lim = 50, nxt = WatchNextAlert(k = "invalid_kind", d = 100), lvl = 1),
            WatchPayload(v = 1, spd = 50, lim = 50, nxt = WatchNextAlert(k = "cam", d = 5001), lvl = 1),
            WatchPayload(v = 1, spd = 50, lim = 50, nxt = WatchNextAlert(k = "spd", d = 200, lim = 130), lvl = 2)
        )

        for (bad in invalidCases) {
            try {
                WatchPayloadCodec.encodeMinifiedJson(bad)
                fail("Expected IllegalArgumentException for $bad")
            } catch (_: IllegalArgumentException) {
                // expected
            }
        }
    }

    @Test
    fun `formatFallbackNotification formats concise Vietnamese alert within 400 chars`() {
        val payload = WatchPayload(
            v = 1,
            spd = 68,
            lim = 60,
            urb = true,
            ovt = true,
            nxt = WatchNextAlert(k = "cam", d = 350, lim = 60),
            lvl = 3
        )
        val note = WatchPayloadCodec.formatFallbackNotification(payload)
        assertEquals("VƯỢT TỐC ĐỘ", note.title)
        assertTrue(note.text.contains("68/60 km/h"))
        assertTrue(note.text.contains("Camera tốc độ"))
        assertTrue(note.text.contains("Khu đông dân cư"))
        assertTrue(note.text.contains("Đoạn cấm vượt"))
        assertTrue("Notification body must be <= 400 chars", note.text.length <= WatchPayloadCodec.MAX_NOTIFY_CHARS)
    }
}
