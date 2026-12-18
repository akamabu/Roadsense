package dev.roadsense.android.data

import org.json.JSONObject

data class ValidatedMapStyle(
    val name: String,
    val attribution: String,
    val sovereigntyLabels: List<String>
)

/**
 * Xác thực `map-style-vn.json` trước khi dựng bản đồ chiến thuật:
 * bắt buộc có ghi nguồn `© OpenStreetMap contributors` và đầy đủ nhãn chủ quyền
 * Hoàng Sa, Trường Sa, Biển Đông.
 */
object MapStyleValidator {

    fun validate(rawStyleJson: String): ValidatedMapStyle {
        val root = JSONObject(rawStyleJson)
        val name = root.optString("name", "RoadSense Vietnam")
        val metadata = root.optJSONObject("metadata")
        val attr = metadata?.optString("roadsense:attribution", "") ?: ""
        check(attr.contains("OpenStreetMap")) { "Thiếu ghi nguồn OpenStreetMap trong map-style-vn.json" }

        val sources = root.getJSONObject("sources")
        val sov = sources.getJSONObject("vn_sovereignty_places").getJSONObject("data")
        val features = sov.getJSONArray("features")
        val labels = buildList(features.length()) {
            for (i in 0 until features.length()) {
                val props = features.getJSONObject(i).getJSONObject("properties")
                add(props.getString("short_name"))
            }
        }
        check(labels.any { it.contains("Hoàng Sa") }) { "Thiếu nhãn Quần đảo Hoàng Sa" }
        check(labels.any { it.contains("Trường Sa") }) { "Thiếu nhãn Quần đảo Trường Sa" }
        check(labels.any { it.contains("Biển Đông") }) { "Thiếu nhãn Biển Đông" }

        return ValidatedMapStyle(
            name = name,
            attribution = attr,
            sovereigntyLabels = labels
        )
    }
}
