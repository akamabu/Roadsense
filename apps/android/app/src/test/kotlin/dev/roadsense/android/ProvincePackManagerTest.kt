package dev.roadsense.android

import dev.roadsense.android.data.ProvincePackManager
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class ProvincePackManagerTest {

    @get:Rule
    val tempFolder = TemporaryFolder()

    @Test
    fun `verifyPack validates intact pack files and rejects corrupted checksum`() {
        val packDir = tempFolder.newFolder("vn-sg-ho-chi-minh")
        val roadsFile = File(packDir, "roads.geojson.gz").apply {
            writeText("roads-sample-bytes", Charsets.UTF_8)
        }
        val signsFile = File(packDir, "signs.geojson.gz").apply {
            writeText("signs-sample-bytes", Charsets.UTF_8)
        }
        val attrFile = File(packDir, "ATTRIBUTION.txt").apply {
            writeText("© OpenStreetMap contributors (ODbL 1.0)\n", Charsets.UTF_8)
        }

        val manifestJson = """
            {
              "pack_version": "1.0.0",
              "schema_version": "1.0.0",
              "province_iso": "VN-SG",
              "province_name": "TP. Hồ Chí Minh",
              "province_slug": "ho-chi-minh",
              "osm_timestamp": "2026-12-17T21:20:51Z",
              "border_buffer_m": 500,
              "sign_count": 1,
              "road_count": 1,
              "license": "ODbL-1.0",
              "attribution": "© OpenStreetMap contributors",
              "files": [
                {
                  "name": "signs.geojson.gz",
                  "bytes": ${signsFile.length()},
                  "raw_bytes": 18,
                  "sha256": "${ProvincePackManager.computeSha256(signsFile)}"
                },
                {
                  "name": "roads.geojson.gz",
                  "bytes": ${roadsFile.length()},
                  "raw_bytes": 18,
                  "sha256": "${ProvincePackManager.computeSha256(roadsFile)}"
                },
                {
                  "name": "ATTRIBUTION.txt",
                  "bytes": ${attrFile.length()},
                  "sha256": "${ProvincePackManager.computeSha256(attrFile)}"
                }
              ]
            }
        """.trimIndent()
        File(packDir, "manifest.json").writeText(manifestJson, Charsets.UTF_8)

        val verified = ProvincePackManager.verifyPack(packDir)
        assertEquals("VN-SG", verified.manifest.provinceIso)
        assertTrue(verified.attributionText.contains("OpenStreetMap"))

        // Corrupt signs file while keeping same length to verify SHA-256 rejection
        signsFile.writeText("SIGNS-sample-bytes", Charsets.UTF_8)
        try {
            ProvincePackManager.verifyPack(packDir)
            fail("Expected checksum mismatch failure")
        } catch (err: IllegalStateException) {
            assertTrue(err.message!!.contains("SHA-256"))
        }
    }
}
