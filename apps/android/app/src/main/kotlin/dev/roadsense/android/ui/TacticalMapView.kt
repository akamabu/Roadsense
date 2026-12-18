package dev.roadsense.android.ui

import android.content.Context
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.util.AttributeSet
import android.view.View
import dev.roadsense.android.drive.FreeDriveHudSnapshot
import org.json.JSONObject
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin

data class TacticalRoadPolyline(
    val osmWay: Long,
    val highway: String,
    val layer: Int,
    val bridge: Boolean,
    val coordsLonLat: List<Pair<Double, Double>>
)

data class TacticalSignDot(
    val id: String,
    val kind: String,
    val lon: Double,
    val lat: Double,
    val value: Double?
)

/**
 * Bản đồ chiến thuật ngoại tuyến (heading-up Canvas):
 * - Vẽ các đoạn đường xung quanh (phân biệt đường tầng trệt vs cầu cạn `layer > 0`),
 * - Hiển thị biển báo, hướng mũi tên xe hiện tại và dòng ghi nguồn ODbL 1.0 bắt buộc.
 */
class TacticalMapView @JvmOverloads constructor(
    context: Context,
    attrs: AttributeSet? = null,
    defStyleAttr: Int = 0
) : View(context, attrs, defStyleAttr) {

    private var roads: List<TacticalRoadPolyline> = emptyList()
    private var signs: List<TacticalSignDot> = emptyList()
    private var carLat: Double = 10.8050
    private var carLon: Double = 106.7000
    private var carHeadingDeg: Double = 0.0
    private var matchedWay: Long? = null
    private var upcomingIds: Set<String> = emptySet()
    private var alertLevel: Int = 0
    private var attribution: String = "© OpenStreetMap contributors (ODbL 1.0)"

    private val bgPaint = Paint().apply { color = Color.parseColor("#0B121B") }
    private val groundRoadPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        color = Color.parseColor("#475569")
    }
    private val elevatedRoadPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        color = Color.parseColor("#38BDF8")
    }
    private val matchedRoadPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        style = Paint.Style.STROKE
        strokeCap = Paint.Cap.ROUND
        color = Color.parseColor("#22C55E")
    }
    private val signPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val carPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
    private val attrPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
        color = Color.parseColor("#94A3B8")
        textSize = 24f
    }
    private val carPath = Path()

    fun setAttributionLabel(label: String) {
        attribution = label
        invalidate()
    }

    fun loadGeoJson(roadsJson: String, signsJson: String) {
        val parsedRoads = mutableListOf<TacticalRoadPolyline>()
        runCatching {
            val arr = JSONObject(roadsJson).getJSONArray("features")
            for (i in 0 until arr.length()) {
                val feat = arr.getJSONObject(i)
                val props = feat.getJSONObject("properties")
                val coordsArr = feat.getJSONObject("geometry").getJSONArray("coordinates")
                val pts = buildList(coordsArr.length()) {
                    for (j in 0 until coordsArr.length()) {
                        val c = coordsArr.getJSONArray(j)
                        add(c.getDouble(0) to c.getDouble(1))
                    }
                }
                parsedRoads += TacticalRoadPolyline(
                    osmWay = props.getLong("osm_way"),
                    highway = props.optString("highway", "secondary"),
                    layer = props.optInt("layer", 0),
                    bridge = props.optBoolean("bridge", false),
                    coordsLonLat = pts
                )
            }
        }
        val parsedSigns = mutableListOf<TacticalSignDot>()
        runCatching {
            val arr = JSONObject(signsJson).getJSONArray("features")
            for (i in 0 until arr.length()) {
                val feat = arr.getJSONObject(i)
                val props = feat.getJSONObject("properties")
                val c = feat.getJSONObject("geometry").getJSONArray("coordinates")
                parsedSigns += TacticalSignDot(
                    id = props.getString("id"),
                    kind = props.getString("kind"),
                    lon = c.getDouble(0),
                    lat = c.getDouble(1),
                    value = if (props.has("value") && !props.isNull("value")) props.getDouble("value") else null
                )
            }
        }
        roads = parsedRoads
        signs = parsedSigns
        parsedRoads.firstOrNull()?.coordsLonLat?.firstOrNull()?.let { (lon0, lat0) ->
            carLon = lon0
            carLat = lat0
        }
        invalidate()
    }

    fun updatePose(lat: Double, lon: Double, headingDeg: Double, snap: FreeDriveHudSnapshot) {
        carLat = lat
        carLon = lon
        carHeadingDeg = headingDeg
        matchedWay = null
        alertLevel = snap.alertLevel
        upcomingIds = snap.primaryUpcoming?.let { setOf(it.id) } ?: emptySet()
        invalidate()
    }

    fun updatePoseWithMatchedWay(lat: Double, lon: Double, headingDeg: Double, wayId: Long?, snap: FreeDriveHudSnapshot) {
        carLat = lat
        carLon = lon
        carHeadingDeg = headingDeg
        matchedWay = wayId
        alertLevel = snap.alertLevel
        upcomingIds = snap.primaryUpcoming?.let { setOf(it.id) } ?: emptySet()
        invalidate()
    }

    override fun onDraw(canvas: Canvas) {
        super.onDraw(canvas)
        val w = width.toFloat()
        val h = height.toFloat()
        if (w <= 4f || h <= 4f) return

        canvas.drawRect(0f, 0f, w, h, bgPaint)
        val cx = w / 2f
        val cy = h * 0.62f
        val pxPerMeter = min(w, h) / 720f // Bán kính quan sát ~720 m dọc màn hình
        val cosLat = max(0.2, cos(Math.toRadians(carLat)))
        val hdgRad = Math.toRadians(carHeadingDeg)
        val sinH = sin(hdgRad)
        val cosH = cos(hdgRad)

        fun project(lon: Double, lat: Double): Pair<Float, Float> {
            val eastM = (lon - carLon) * 111_320.0 * cosLat
            val northM = (lat - carLat) * 110_574.0
            // Heading-up rotation
            val rx = eastM * cosH - northM * sinH
            val ry = eastM * sinH + northM * cosH
            return (cx + (rx * pxPerMeter).toFloat()) to (cy - (ry * pxPerMeter).toFloat())
        }

        // Vẽ tầng trệt trước, cầu vượt (layer > 0 / bridge) vẽ đè lên trên
        val sortedRoads = roads.sortedBy { if (it.layer > 0 || it.bridge) 1 else 0 }
        for (road in sortedRoads) {
            val pts = road.coordsLonLat
            if (pts.size < 2) continue
            val paint = when {
                road.osmWay == matchedWay -> matchedRoadPaint.apply { strokeWidth = 10f }
                road.layer > 0 || road.bridge -> elevatedRoadPaint.apply { strokeWidth = 8f }
                else -> groundRoadPaint.apply { strokeWidth = 6f }
            }
            for (i in 0 until pts.size - 1) {
                val (x0, y0) = project(pts[i].first, pts[i].second)
                val (x1, y1) = project(pts[i + 1].first, pts[i + 1].second)
                if (max(x0, x1) < -40f || min(x0, x1) > w + 40f || max(y0, y1) < -40f || min(y0, y1) > h + 40f) {
                    continue
                }
                canvas.drawLine(x0, y0, x1, y1, paint)
            }
        }

        for (sign in signs) {
            val (sx, sy) = project(sign.lon, sign.lat)
            if (sx < -20f || sx > w + 20f || sy < -20f || sy > h + 20f) continue
            val isUpcoming = upcomingIds.contains(sign.id)
            signPaint.color = when {
                isUpcoming -> Color.parseColor("#FFB300")
                sign.kind == "speed_camera" || sign.kind == "average_speed_camera" -> Color.parseColor("#EF4444")
                else -> Color.parseColor("#E2E8F0")
            }
            canvas.drawCircle(sx, sy, if (isUpcoming) 11f else 7f, signPaint)
        }

        // Mũi tên xe tại tâm bản đồ
        carPaint.color = if (alertLevel >= 3) Color.parseColor("#FF5252") else Color.parseColor("#38BDF8")
        carPath.reset()
        carPath.moveTo(cx, cy - 18f)
        carPath.lineTo(cx + 13f, cy + 12f)
        carPath.lineTo(cx, cy + 5f)
        carPath.lineTo(cx - 13f, cy + 12f)
        carPath.close()
        canvas.drawPath(carPath, carPaint)

        attrPaint.textSize = max(20f, h * 0.055f)
        canvas.drawText(attribution, 14f, h - 14f, attrPaint)
    }
}
