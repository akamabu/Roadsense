import RoadSenseKit
import SwiftUI

/// Huy hiệu biển báo tốc độ tối đa theo quy chuẩn QCVN 41:2024/BGTVT (P.127).
struct QcvnSignBadge: View {
    let limitKmh: Int?
    let alertLevel: Int
    var size: CGFloat = 108

    var body: some View {
        ZStack {
            Circle()
                .fill(Color.white)
                .overlay(
                    Circle().stroke(Color(red: 0.85, green: 0.12, blue: 0.15), lineWidth: max(5, size * 0.08))
                )
                .shadow(color: alertLevel >= 3 ? Color.red.opacity(0.75) : .clear, radius: 14)
                .frame(width: size, height: size)

            Text(limitKmh.map(String.init) ?? "--")
                .font(.system(size: size * 0.34, weight: .black, design: .rounded))
                .foregroundColor(.black)
                .minimumScaleFactor(0.6)
        }
        .accessibilityLabel("Giới hạn tốc độ \(limitKmh.map(String.init) ?? "chưa xác định") km/h")
    }
}

/// Thanh tiến trình nhả ga êm (Coast-Down Advisory) khi sắp vào đoạn tốc độ thấp hơn.
struct CoastDownArcGauge: View {
    let advisory: NativeCoastDownAdvisory

    private var tintColor: Color {
        switch advisory.urgency {
        case "brake_now": return .red
        case "coast": return .orange
        default: return .yellow
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Label(
                    advisory.isSpeedCliff ? "Giảm tốc gấp -> \(advisory.targetKmh) km/h" : "Nhả ga về \(advisory.targetKmh) km/h",
                    systemImage: advisory.urgency == "brake_now" ? "exclamationmark.octagon.fill" : "gauge.with.dots.needle.33percent"
                )
                .font(.caption.weight(.semibold))
                .foregroundColor(tintColor)

                Spacer()
                Text("còn \(advisory.distanceM) m")
                    .font(.caption.monospacedDigit())
                    .foregroundColor(.white)
            }

            ProgressView(value: Double(min(max(advisory.progressPct, 0), 100)), total: 100.0)
                .tint(tintColor)

            Text(advisory.hintVi)
                .font(.caption2)
                .foregroundColor(.secondary)
                .lineLimit(2)
        }
        .padding(10)
        .background(Color.black.opacity(0.45))
        .cornerRadius(10)
        .overlay(
            RoundedRectangle(cornerRadius: 10)
                .stroke(tintColor.opacity(0.5), lineWidth: 1)
        )
    }
}
