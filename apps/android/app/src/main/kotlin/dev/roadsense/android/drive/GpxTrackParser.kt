package dev.roadsense.android.drive

import org.w3c.dom.Element
import java.io.ByteArrayInputStream
import java.io.File
import java.io.InputStream
import java.time.Instant
import javax.xml.parsers.DocumentBuilderFactory
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

data class GpxPoint(
    val timestampMs: Long,
    val lat: Double,
    val lon: Double,
    val speedKmh: Double,
    val headingDeg: Double,
    val accuracyM: Double
)

/**
 * Đọc vết `.gpx` để chạy lại kịch bản offline trên Android app hoặc kiểm thử JNI.
 */
object GpxTrackParser {

    fun parse(file: File): List<GpxPoint> = file.inputStream().use { parse(it) }

    fun parseString(xml: String): List<GpxPoint> =
        ByteArrayInputStream(xml.toByteArray(Charsets.UTF_8)).use { parse(it) }

    fun parse(stream: InputStream): List<GpxPoint> {
        val factory = DocumentBuilderFactory.newInstance().apply {
            isNamespaceAware = false
            setFeature("http://apache.org/xml/features/disallow-doctype-decl", true)
        }
        val doc = factory.newDocumentBuilder().parse(stream)
        val trkpts = doc.getElementsByTagName("trkpt")

        val rawPoints = mutableListOf<RawPoint>()
        for (i in 0 until trkpts.length) {
            val el = trkpts.item(i) as? Element ?: continue
            val lat = el.getAttribute("lat").toDoubleOrNull() ?: continue
            val lon = el.getAttribute("lon").toDoubleOrNull() ?: continue
            val timeText = childText(el, "time")
            val tsMs = if (!timeText.isNullOrBlank()) {
                runCatching { Instant.parse(timeText.trim()).toEpochMilli() }.getOrElse { i * 1_000L }
            } else {
                i * 1_000L
            }
            val speedMps = childText(el, "speed")?.toDoubleOrNull()
            val hdop = childText(el, "hdop")?.toDoubleOrNull()
            rawPoints += RawPoint(tsMs, lat, lon, speedMps, hdop)
        }

        val out = ArrayList<GpxPoint>(rawPoints.size)
        for (i in rawPoints.indices) {
            val cur = rawPoints[i]
            val prev = if (i > 0) rawPoints[i - 1] else null
            val next = if (i + 1 < rawPoints.size) rawPoints[i + 1] else null

            val heading = when {
                prev != null && haversineMeters(prev.lat, prev.lon, cur.lat, cur.lon) > 0.5 ->
                    bearingDeg(prev.lat, prev.lon, cur.lat, cur.lon)
                next != null && haversineMeters(cur.lat, cur.lon, next.lat, next.lon) > 0.5 ->
                    bearingDeg(cur.lat, cur.lon, next.lat, next.lon)
                out.isNotEmpty() -> out.last().headingDeg
                else -> 0.0
            }

            val speedKmh = if (cur.speedMps != null) {
                cur.speedMps * 3.6
            } else if (prev != null && cur.timestampMs > prev.timestampMs) {
                val dist = haversineMeters(prev.lat, prev.lon, cur.lat, cur.lon)
                val dtS = (cur.timestampMs - prev.timestampMs) / 1000.0
                (dist / dtS) * 3.6
            } else {
                0.0
            }

            val accM = cur.hdop?.let { (it * 5.0).coerceAtLeast(3.0) } ?: 5.0
            out += GpxPoint(
                timestampMs = cur.timestampMs,
                lat = cur.lat,
                lon = cur.lon,
                speedKmh = speedKmh,
                headingDeg = heading,
                accuracyM = accM
            )
        }
        return out
    }

    private data class RawPoint(
        val timestampMs: Long,
        val lat: Double,
        val lon: Double,
        val speedMps: Double?,
        val hdop: Double?
    )

    private fun childText(parent: Element, tagName: String): String? {
        val list = parent.getElementsByTagName(tagName)
        if (list.length == 0) return null
        return list.item(0)?.textContent
    }

    private fun bearingDeg(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val phi1 = Math.toRadians(lat1)
        val phi2 = Math.toRadians(lat2)
        val dLon = Math.toRadians(lon2 - lon1)
        val y = sin(dLon) * cos(phi2)
        val x = cos(phi1) * sin(phi2) - sin(phi1) * cos(phi2) * cos(dLon)
        return (Math.toDegrees(atan2(y, x)) + 360.0) % 360.0
    }

    private fun haversineMeters(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
        val r = 6_371_000.0
        val dLat = Math.toRadians(lat2 - lat1)
        val dLon = Math.toRadians(lon2 - lon1)
        val a = sin(dLat / 2) * sin(dLat / 2) +
            cos(Math.toRadians(lat1)) * cos(Math.toRadians(lat2)) * sin(dLon / 2) * sin(dLon / 2)
        return 2 * r * atan2(sqrt(a), sqrt(1 - a))
    }
}
