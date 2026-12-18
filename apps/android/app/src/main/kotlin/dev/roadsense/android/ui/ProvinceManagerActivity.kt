package dev.roadsense.android.ui

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.ListView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import dev.roadsense.android.R
import dev.roadsense.android.data.BundledProvinceMeta
import dev.roadsense.android.data.CatalogProvinceEntry
import dev.roadsense.android.data.InstalledProvinceInfo
import dev.roadsense.android.data.ProvinceCatalog
import dev.roadsense.android.data.ProvincePackRepository
import java.io.File
import java.util.concurrent.Executors

class ProvinceManagerActivity : AppCompatActivity() {

    private lateinit var statusText: TextView
    private lateinit var catalogUrlInput: EditText
    private lateinit var fetchCatalogButton: Button
    private lateinit var searchInput: EditText
    private lateinit var listView: ListView

    private val ioExecutor = Executors.newSingleThreadExecutor()
    private var bundledProvinces: List<BundledProvinceMeta> = emptyList()
    private var installedByIso: Map<String, InstalledProvinceInfo> = emptyMap()
    private var remoteCatalog: ProvinceCatalog? = null
    private var remoteByIso: Map<String, CatalogProvinceEntry> = emptyMap()
    private var filteredItems: List<BundledProvinceMeta> = emptyList()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_province_manager)

        statusText = findViewById(R.id.provinceStatusText)
        catalogUrlInput = findViewById(R.id.catalogUrlInput)
        fetchCatalogButton = findViewById(R.id.fetchCatalogButton)
        searchInput = findViewById(R.id.provinceSearchInput)
        listView = findViewById(R.id.provinceListView)

        catalogUrlInput.setText(ProvincePackRepository.DEFAULT_CATALOG_URL)

        val rawJson = assets.open("provinces-vn-34.json").bufferedReader().use { it.readText() }
        bundledProvinces = ProvincePackRepository.parseBundledProvincesJson(rawJson)
        refreshInstalledState()

        fetchCatalogButton.setOnClickListener { fetchCatalog() }
        searchInput.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = applyFilter()
            override fun afterTextChanged(s: Editable?) = Unit
        })

        listView.setOnItemClickListener { _, _, position, _ ->
            val meta = filteredItems[position]
            val installed = installedByIso[meta.iso]
            if (installed != null) {
                val data = Intent().putExtra(EXTRA_SELECTED_PACK_DIR, installed.packDir.absolutePath)
                setResult(Activity.RESULT_OK, data)
                finish()
                return@setOnItemClickListener
            }
            val remoteEntry = remoteByIso[meta.iso]
            if (remoteEntry != null) {
                downloadAndInstall(remoteEntry)
            } else {
                statusText.text = "Chưa có catalog online cho ${meta.name} — nhấn 'Tải catalog' trước."
            }
        }
    }

    override fun onDestroy() {
        ioExecutor.shutdownNow()
        super.onDestroy()
    }

    private fun packsRoot(): File = File(getExternalFilesDir(null), "packs")

    private fun refreshInstalledState() {
        val installed = ProvincePackRepository.listInstalledPacks(packsRoot())
        installedByIso = installed.associateBy { it.manifest.provinceIso }
        statusText.text = "Đã cài ${installed.size}/${bundledProvinces.size} tỉnh • Chạm để chọn hoặc tải"
        applyFilter()
    }

    private fun applyFilter() {
        val q = searchInput.text?.toString()?.trim()?.lowercase().orEmpty()
        filteredItems = if (q.isEmpty()) {
            bundledProvinces
        } else {
            bundledProvinces.filter {
                it.name.lowercase().contains(q) ||
                    it.iso.lowercase().contains(q) ||
                    it.slug.contains(q)
            }
        }
        listView.adapter = object : ArrayAdapter<BundledProvinceMeta>(
            this,
            android.R.layout.simple_list_item_2,
            android.R.id.text1,
            filteredItems
        ) {
            override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
                val row = super.getView(position, convertView, parent)
                val item = filteredItems[position]
                val t1 = row.findViewById<TextView>(android.R.id.text1)
                val t2 = row.findViewById<TextView>(android.R.id.text2)
                t1.text = "${item.name} (${item.iso})"
                t1.setTextColor(android.graphics.Color.WHITE)

                val inst = installedByIso[item.iso]
                val rem = remoteByIso[item.iso]
                t2.text = when {
                    inst != null -> "ĐÃ CÀI (${inst.manifest.signCount} biển, ${inst.manifest.roadCount} đoạn) • Chạm để kích hoạt"
                    rem != null -> "Sẵn sàng tải (${rem.signCount} biển, ${rem.totalBytes / 1024} KB) • Chạm để tải & kiểm tra SHA-256"
                    else -> "Chưa tải • OSM relation ${item.relationId}"
                }
                t2.setTextColor(
                    if (inst != null) android.graphics.Color.parseColor("#81C784")
                    else android.graphics.Color.parseColor("#B0BEC5")
                )
                return row
            }
        }
    }

    private fun fetchCatalog() {
        val url = catalogUrlInput.text.toString().trim()
        statusText.text = "Đang tải catalog từ $url ..."
        ioExecutor.execute {
            runCatching {
                ProvincePackRepository.fetchRemoteCatalog(url)
            }.onSuccess { cat ->
                remoteCatalog = cat
                remoteByIso = cat.provinces.associateBy { it.iso }
                runOnUiThread {
                    statusText.text = "Catalog v${cat.catalogVersion}: có ${cat.provinces.size} gói sẵn sàng (${cat.attribution})"
                    applyFilter()
                }
            }.onFailure { err ->
                runOnUiThread {
                    statusText.text = "Lỗi tải catalog: ${err.message}"
                }
            }
        }
    }

    private fun downloadAndInstall(entry: CatalogProvinceEntry) {
        val catalogUrl = catalogUrlInput.text.toString().trim()
        val baseUrl = catalogUrl.substringBeforeLast('/')
        statusText.text = "Đang tải & xác minh SHA-256 gói ${entry.name}..."
        ioExecutor.execute {
            runCatching {
                ProvincePackRepository.installProvinceFromCatalog(packsRoot(), entry, baseUrl)
            }.onSuccess { verified ->
                runOnUiThread {
                    statusText.text = "Đã cài & xác thực SHA-256: ${verified.manifest.provinceName} (${verified.manifest.signCount} biển)"
                    refreshInstalledState()
                }
            }.onFailure { err ->
                runOnUiThread {
                    statusText.text = "Cài gói ${entry.iso} thất bại: ${err.message}"
                }
            }
        }
    }

    companion object {
        const val EXTRA_SELECTED_PACK_DIR = "selected_pack_dir"
    }
}
