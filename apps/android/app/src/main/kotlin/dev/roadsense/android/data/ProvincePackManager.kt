package dev.roadsense.android.data

import org.json.JSONObject
import java.io.File
import java.security.MessageDigest

data class PackFileEntry(
    val name: String,
    val bytes: Long,
    val rawBytes: Long?,
    val sha256: String
)

data class ProvincePackManifest(
    val packVersion: String,
    val schemaVersion: String,
    val provinceIso: String,
    val provinceName: String,
    val provinceSlug: String,
    val osmTimestamp: String,
    val borderBufferM: Int,
    val signCount: Int,
    val roadCount: Int,
    val license: String,
    val attribution: String,
    val files: List<PackFileEntry>
)

data class VerifiedProvincePack(
    val packDir: File,
    val manifest: ProvincePackManifest,
    val roadsFile: File,
    val signsFile: File,
    val attributionText: String
)

/**
 * Đọc `manifest.json`, kiểm tra SHA-256 toàn vẹn của các tệp trong gói tỉnh
 * (`data-pipeline/province-pack`) và xác nhận dòng ghi nguồn ODbL 1.0 `© OpenStreetMap contributors`.
 */
object ProvincePackManager {

    fun parseManifest(manifestFile: File): ProvincePackManifest {
        require(manifestFile.isFile) { "Không tìm thấy manifest.json tại ${manifestFile.absolutePath}" }
        val root = JSONObject(manifestFile.readText(Charsets.UTF_8))
        val filesArr = root.getJSONArray("files")
        val files = buildList(filesArr.length()) {
            for (i in 0 until filesArr.length()) {
                val entry = filesArr.getJSONObject(i)
                add(
                    PackFileEntry(
                        name = entry.getString("name"),
                        bytes = entry.getLong("bytes"),
                        rawBytes = if (entry.has("raw_bytes") && !entry.isNull("raw_bytes")) entry.getLong("raw_bytes") else null,
                        sha256 = entry.getString("sha256")
                    )
                )
            }
        }
        return ProvincePackManifest(
            packVersion = root.getString("pack_version"),
            schemaVersion = root.getString("schema_version"),
            provinceIso = root.getString("province_iso"),
            provinceName = root.getString("province_name"),
            provinceSlug = root.getString("province_slug"),
            osmTimestamp = root.getString("osm_timestamp"),
            borderBufferM = root.getInt("border_buffer_m"),
            signCount = root.getInt("sign_count"),
            roadCount = root.getInt("road_count"),
            license = root.getString("license"),
            attribution = root.getString("attribution"),
            files = files
        )
    }

    fun verifyPack(packDir: File): VerifiedProvincePack {
        val manifestFile = File(packDir, "manifest.json")
        val manifest = parseManifest(manifestFile)

        for (entry in manifest.files) {
            val file = File(packDir, entry.name)
            check(file.isFile) { "Thiếu tệp trong gói tỉnh ${manifest.provinceIso}: ${entry.name}" }
            val actualSize = file.length()
            check(actualSize == entry.bytes) {
                "Sai kích thước ${entry.name}: kỳ vọng ${entry.bytes} B, thực tế $actualSize B"
            }
            val actualSha = computeSha256(file)
            check(actualSha.equals(entry.sha256, ignoreCase = true)) {
                "Sai checksum SHA-256 cho ${entry.name}: kỳ vọng ${entry.sha256}, thực tế $actualSha"
            }
        }

        val roadsFile = listOf("roads.geojson.gz", "roads.geojson")
            .map { File(packDir, it) }
            .firstOrNull { it.isFile }
            ?: error("Thiếu roads.geojson(.gz) trong ${packDir.absolutePath}")

        val signsFile = listOf("signs.geojson.gz", "signs.geojson")
            .map { File(packDir, it) }
            .firstOrNull { it.isFile }
            ?: error("Thiếu signs.geojson(.gz) trong ${packDir.absolutePath}")

        val attrFile = File(packDir, "ATTRIBUTION.txt")
        check(attrFile.isFile) { "Thiếu ATTRIBUTION.txt (bắt buộc theo ODbL 1.0)" }
        val attrText = attrFile.readText(Charsets.UTF_8)
        check(attrText.contains("OpenStreetMap")) { "ATTRIBUTION.txt thiếu ghi nguồn OpenStreetMap" }

        return VerifiedProvincePack(
            packDir = packDir,
            manifest = manifest,
            roadsFile = roadsFile,
            signsFile = signsFile,
            attributionText = attrText
        )
    }

    fun listAvailablePacks(packsRoot: File): List<ProvincePackManifest> {
        if (!packsRoot.isDirectory) return emptyList()
        return packsRoot.listFiles()
            ?.filter { it.isDirectory && File(it, "manifest.json").isFile }
            ?.sortedBy { it.name }
            ?.map { parseManifest(File(it, "manifest.json")) }
            ?: emptyList()
    }

    fun computeSha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buf = ByteArray(8192)
            while (true) {
                val n = input.read(buf)
                if (n <= 0) break
                digest.update(buf, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }
}
