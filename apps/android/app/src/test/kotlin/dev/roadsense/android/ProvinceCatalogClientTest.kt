package dev.roadsense.android

import dev.roadsense.android.data.ProvinceCatalogClient
import dev.roadsense.android.data.ProvincePackManager
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class ProvinceCatalogClientTest {

    @get:Rule
    val tempFolder = TemporaryFolder()

    @Test
    fun `parseCatalog and verifyInstalledProvince validate manifest sha256 and detect tampering`() {
        val packsRoot = tempFolder.newFolder("packs")
        val packDir = File(packsRoot, "vn-hn-thanh-pho-ha-noi").apply { mkdirs() }
        val signsFile = File(packDir, "signs.geojson.gz").apply { writeText("hn-signs", Charsets.UTF_8) }
        val roadsFile = File(packDir, "roads.geojson.gz").apply { writeText("hn-roads", Charsets.UTF_8) }
        val attrFile = File(packDir, "ATTRIBUTION.txt").apply {
            writeText("© OpenStreetMap contributors (ODbL 1.0)\n", Charsets.UTF_8)
        }

        val manifestFile = File(packDir, "manifest.json").apply {
            writeText(
                """
                {
                  "pack_version": "1.0.0",
                  "schema_version": "1.0.0",
                  "province_iso": "VN-HN",
                  "province_name": "Thành phố Hà Nội",
                  "province_slug": "thanh-pho-ha-noi",
                  "osm_timestamp": "2026-12-17T21:20:51Z",
                  "border_buffer_m": 500,
                  "sign_count": 2,
                  "road_count": 3,
                  "license": "ODbL-1.0",
                  "attribution": "© OpenStreetMap contributors",
                  "files": [
                    {"name": "signs.geojson.gz", "bytes": ${signsFile.length()}, "raw_bytes": 8, "sha256": "${ProvincePackManager.computeSha256(signsFile)}"},
                    {"name": "roads.geojson.gz", "bytes": ${roadsFile.length()}, "raw_bytes": 8, "sha256": "${ProvincePackManager.computeSha256(roadsFile)}"},
                    {"name": "ATTRIBUTION.txt", "bytes": ${attrFile.length()}, "sha256": "${ProvincePackManager.computeSha256(attrFile)}"}
                  ]
                }
                """.trimIndent(),
                Charsets.UTF_8
            )
        }

        val manifestSha = ProvincePackManager.computeSha256(manifestFile)
        val catalogFile = File(packsRoot, "catalog.json").apply {
            writeText(
                """
                {
                  "catalog_version": "1.0.0",
                  "generated_at": "2026-12-18T04:00:00Z",
                  "osm_timestamp": "2026-12-17T21:20:51Z",
                  "border_buffer_m": 500,
                  "license": "ODbL-1.0",
                  "attribution": "© OpenStreetMap contributors",
                  "provinces": [
                    {
                      "iso": "VN-HN",
                      "name": "Thành phố Hà Nội",
                      "slug": "thanh-pho-ha-noi",
                      "sign_count": 2,
                      "road_count": 3,
                      "total_bytes": ${signsFile.length() + roadsFile.length() + attrFile.length()},
                      "manifest_path": "vn-hn-thanh-pho-ha-noi/manifest.json",
                      "manifest_sha256": "$manifestSha"
                    }
                  ]
                }
                """.trimIndent(),
                Charsets.UTF_8
            )
        }

        val catalog = ProvinceCatalogClient.parseCatalogFile(catalogFile)
        assertEquals(1, catalog.provinces.size)
        val verified = ProvinceCatalogClient.verifyInstalledProvince(packsRoot, catalog.provinces[0])
        assertEquals("VN-HN", verified.manifest.provinceIso)

        // Tamper manifest and verify detection
        manifestFile.writeText(manifestFile.readText().replace("2", "9"), Charsets.UTF_8)
        try {
            ProvinceCatalogClient.verifyInstalledProvince(packsRoot, catalog.provinces[0])
            fail("Expected manifest SHA-256 mismatch")
        } catch (e: IllegalStateException) {
            assertTrue(e.message!!.contains("SHA-256"))
        }
    }
}
