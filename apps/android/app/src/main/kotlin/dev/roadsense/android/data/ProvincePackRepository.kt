package dev.roadsense.android.data

import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

data class BundledProvinceMeta(
    val iso: String,
    val name: String,
    val nameEn: String,
    val slug: String,
    val relationId: Long
)

data class InstalledProvinceInfo(
    val folderName: String,
    val packDir: File,
    val manifest: ProvincePackManifest,
    val bbox: List<Double>
)

/**
 * Kho quản lý danh sách 34 tỉnh/thành (theo ISO3166-2 sau 01/07/2025),
 * tải `catalog.json` từ GitHub Releases (`packs-latest`) hoặc URL tùy chọn,
 * tải từng gói tỉnh và xác thực toàn bộ SHA-256 trước khi cài đặt.
 */
object ProvincePackRepository {

    const val DEFAULT_CATALOG_URL =
        "https://github.com/akamabu/Roadsense/releases/download/packs-latest/catalog.json"

    fun parseBundledProvincesJson(rawJson: String): List<BundledProvinceMeta> {
        val arr = JSONObject(rawJson).getJSONArray("provinces")
        return buildList(arr.length()) {
            for (i in 0 until arr.length()) {
                val p = arr.getJSONObject(i)
                add(
                    BundledProvinceMeta(
                        iso = p.getString("iso"),
                        name = p.getString("name"),
                        nameEn = p.optString("name_en", p.getString("name")),
                        slug = p.getString("slug"),
                        relationId = p.getLong("relation_id")
                    )
                )
            }
        }
    }

    fun listInstalledPacks(packsRoot: File): List<InstalledProvinceInfo> {
        if (!packsRoot.isDirectory) return emptyList()
        return packsRoot.listFiles()
            ?.filter { it.isDirectory && !it.name.startsWith(".tmp-") && File(it, "manifest.json").isFile }
            ?.sortedBy { it.name }
            ?.mapNotNull { dir ->
                runCatching {
                    val mFile = File(dir, "manifest.json")
                    val manifest = ProvincePackManager.parseManifest(mFile)
                    val root = JSONObject(mFile.readText(Charsets.UTF_8))
                    val bboxArr = root.optJSONArray("bbox")
                    val bbox = buildList {
                        if (bboxArr != null) {
                            for (i in 0 until bboxArr.length()) {
                                add(bboxArr.getDouble(i))
                            }
                        }
                    }
                    InstalledProvinceInfo(dir.name, dir, manifest, bbox)
                }.getOrNull()
            }
            ?: emptyList()
    }

    fun fetchRemoteCatalog(catalogUrl: String = DEFAULT_CATALOG_URL, timeoutMs: Int = 10_000): ProvinceCatalog {
        val json = httpGetText(catalogUrl, timeoutMs)
        return ProvinceCatalogClient.parseCatalog(json)
    }

    fun installProvinceFromCatalog(
        packsRoot: File,
        entry: CatalogProvinceEntry,
        catalogBaseUrl: String,
        timeoutMs: Int = 15_000
    ): VerifiedProvincePack {
        packsRoot.mkdirs()
        val packFolder = File(entry.manifestRelPath).parent ?: "${entry.iso.lowercase()}-${entry.slug}"
        val cleanBase = catalogBaseUrl.trimEnd('/')
        val remotePackBase = "$cleanBase/$packFolder"

        val tmpDir = File(packsRoot, ".tmp-${packFolder}-${System.currentTimeMillis()}")
        tmpDir.mkdirs()
        try {
            val manifestBytes = httpGetBytes("$remotePackBase/manifest.json", timeoutMs)
            val manifestFile = File(tmpDir, "manifest.json")
            manifestFile.writeBytes(manifestBytes)

            val actualManifestSha = ProvincePackManager.computeSha256(manifestFile)
            check(actualManifestSha.equals(entry.manifestSha256, ignoreCase = true)) {
                "Sai SHA-256 manifest cho ${entry.iso}: kỳ vọng ${entry.manifestSha256}, thực tế $actualManifestSha"
            }

            val parsedManifest = ProvincePackManager.parseManifest(manifestFile)
            for (fileEntry in parsedManifest.files) {
                val content = httpGetBytes("$remotePackBase/${fileEntry.name}", timeoutMs)
                File(tmpDir, fileEntry.name).writeBytes(content)
            }
            // Kiểm tra kích thước + SHA-256 + ATTRIBUTION.txt bằng ProvincePackManager
            ProvincePackManager.verifyPack(tmpDir)

            val targetDir = File(packsRoot, packFolder)
            if (targetDir.exists()) {
                targetDir.deleteRecursively()
            }
            check(tmpDir.renameTo(targetDir)) {
                "Không thể di chuyển gói tỉnh đã kiểm chứng tới ${targetDir.absolutePath}"
            }
            return ProvincePackManager.verifyPack(targetDir)
        } finally {
            if (tmpDir.exists()) {
                tmpDir.deleteRecursively()
            }
        }
    }

    fun removeInstalledPack(packDir: File): Boolean {
        if (!packDir.exists()) return false
        return packDir.deleteRecursively()
    }

    private fun httpGetText(urlStr: String, timeoutMs: Int): String =
        httpGetBytes(urlStr, timeoutMs).toString(Charsets.UTF_8)

    private fun httpGetBytes(urlStr: String, timeoutMs: Int): ByteArray {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            requestMethod = "GET"
            connectTimeout = timeoutMs
            readTimeout = timeoutMs
            setRequestProperty("Accept", "application/json, application/octet-stream")
        }
        return try {
            val code = conn.responseCode
            check(code in 200..299) { "HTTP $code khi tải $urlStr" }
            conn.inputStream.use { it.readBytes() }
        } finally {
            conn.disconnect()
        }
    }
}
