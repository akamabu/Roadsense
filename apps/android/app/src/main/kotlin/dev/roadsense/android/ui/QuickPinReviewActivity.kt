package dev.roadsense.android.ui

import android.graphics.Color
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.ListView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import dev.roadsense.android.R
import dev.roadsense.android.data.QuickPinDraft
import dev.roadsense.android.data.QuickPinModerationUploader
import dev.roadsense.android.data.QuickPinStore
import java.io.File
import java.util.concurrent.Executors

class QuickPinReviewActivity : AppCompatActivity() {

    private lateinit var statusText: TextView
    private lateinit var urlInput: EditText
    private lateinit var privacyCheck: CheckBox
    private lateinit var listView: ListView
    private lateinit var uploadButton: Button
    private lateinit var clearButton: Button

    private lateinit var store: QuickPinStore
    private var pins: List<QuickPinDraft> = emptyList()
    private val ioExecutor = Executors.newSingleThreadExecutor()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_quick_pin_review)

        statusText = findViewById(R.id.pinReviewStatusText)
        urlInput = findViewById(R.id.moderationUrlInput)
        privacyCheck = findViewById(R.id.privacyConfirmCheckbox)
        listView = findViewById(R.id.pinReviewListView)
        uploadButton = findViewById(R.id.uploadPinsButton)
        clearButton = findViewById(R.id.clearPinsButton)

        urlInput.setText(QuickPinModerationUploader.DEFAULT_MODERATION_URL)
        store = QuickPinStore(File(filesDir, "quick_pins.jsonl"))
        refreshList()

        uploadButton.setOnClickListener { uploadAll() }
        clearButton.setOnClickListener {
            store.clear()
            refreshList()
            statusText.text = "Đã xóa danh sách Ghim nháp."
        }
    }

    override fun onDestroy() {
        ioExecutor.shutdownNow()
        super.onDestroy()
    }

    private fun refreshList() {
        pins = store.listPins()
        statusText.text = if (pins.isEmpty()) {
            "Chưa có điểm Ghim nào — bấm 'Ghim 1 chạm' trên HUD khi lái."
        } else {
            "Có ${pins.size} điểm Ghim 1 chạm sẵn sàng kiểm duyệt"
        }
        listView.adapter = object : ArrayAdapter<QuickPinDraft>(
            this,
            android.R.layout.simple_list_item_2,
            android.R.id.text1,
            pins
        ) {
            override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
                val row = super.getView(position, convertView, parent)
                val p = pins[position]
                val t1 = row.findViewById<TextView>(android.R.id.text1)
                val t2 = row.findViewById<TextView>(android.R.id.text2)
                t1.text = "${p.id} • ${p.kind}${p.suggestedValue?.let { " ($it km/h)" } ?: ""}"
                t1.setTextColor(Color.WHITE)
                t2.text = "(${"%.5f".format(p.lat)}, ${"%.5f".format(p.lon)}) • Hướng ${p.bearingDeg}° • ${p.speedKmh} km/h"
                t2.setTextColor(Color.parseColor("#B0BEC5"))
                return row
            }
        }
    }

    private fun uploadAll() {
        if (pins.isEmpty()) {
            statusText.text = "Không có điểm Ghim nào để gửi."
            return
        }
        if (!privacyCheck.isChecked) {
            statusText.text = "Cần tích xác nhận quyền riêng tư (Luật 91/2025/QH15) trước khi gửi."
            return
        }
        val baseUrl = urlInput.text.toString().trim()
        statusText.text = "Đang gửi ${pins.size} điểm lên $baseUrl ..."
        ioExecutor.execute {
            val res = QuickPinModerationUploader.uploadPins(
                serverBaseUrl = baseUrl,
                pins = pins,
                facesAndPlatesBlurred = true
            )
            runOnUiThread {
                statusText.text = if (res.failedCount == 0) {
                    "Đã gửi thành công ${res.uploadedCount} báo cáo vào hàng đợi kiểm duyệt!"
                } else {
                    "Thành công ${res.uploadedCount}, lỗi ${res.failedCount}: ${res.lastError}"
                }
            }
        }
    }
}
