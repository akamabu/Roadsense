package dev.roadsense.android.data

import org.json.JSONObject
import java.io.File

data class CatalogProvinceEntry(
    val iso: String,
    val name: String,
    val slug: String,
    val signCount: Int,
    val roadCount: Int,
    val totalBytes: Long,
    val manifestRelPath: String,
    val manifestSha256: String
)

data class ProvinceCatalog(
    val catalogVersion: String,
    val generatedAt: String,
    val osmTimestamp: String,
    val borderBufferM: Int,
    val license: String,
    val attribution: String,
    val provinces: List<CatalogProvinceEntry>
)

/**
 * Đọc `catalog.json` (sinh bởi `data-pipeline/province-pack/build_catalog.py`),
 * tra cứu 34 tỉnh/thành và xác thực checksum của từng gói tỉnh offline khi nạp vào máy.
 */
object ProvinceCatalogClient {

    fun parseCatalog(rawJson: String): ProvinceCatalog {
        val root = JSONObject(rawJson)
        val arr = root.getJSONArray("provinces")
        val entries = buildList(arr.length()) {
            for (i in 0 until arr.length()) {
                val p = arr.getJSONObject(i)
                add(
                    CatalogProvinceEntry(
                        iso = p.getString("iso"),
                        name = p.getString("name"),
                        slug = p.getString("slug"),
                        signCount = p.getInt("sign_count"),
                        roadCount = p.getInt("road_count"),
                        totalBytes = p.getLong("total_bytes"),
                        manifestRelPath = p.getString("manifest_path"),
                        manifestSha256 = p.getString("manifest_sha256")
                    )
                )
            }
        }
        return ProvinceCatalog(
            catalogVersion = root.getString("catalog_version"),
            generatedAt = root.getString("generated_at"),
            osmTimestamp = root.getString("osm_timestamp"),
            borderBufferM = root.getInt("border_buffer_m"),
            license = root.getString("license"),
            attribution = root.getString("attribution"),
            provinces = entries
        )
    }

    fun parseCatalogFile(file: File): ProvinceCatalog {
        require(file.isFile) { "Không tìm thấy catalog.json tại ${file.absolutePath}" }
        return parseCatalog(file.readText(Charsets.UTF_8))
    }

    fun verifyInstalledProvince(
        packsRoot: File,
        entry: CatalogProvinceEntry
    ): VerifiedProvincePack {
        val manifestFile = File(packsRoot, entry.manifestRelPath)
        check(manifestFile.isFile) { "Thiếu manifest cho ${entry.iso}: ${manifestFile.absolutePath}" }
        val actualManifestSha = ProvincePackManager.computeSha256(manifestFile)
        check(actualManifestSha.equals(entry.manifestSha256, ignoreCase = true)) {
            "Sai SHA-256 manifest cho ${entry.iso}: kỳ vọng ${entry.manifestSha256}, thực tế $actualManifestSha"
        }
        return ProvincePackManager.verifyPack(manifestFile.parentFile!!)
    }
}
