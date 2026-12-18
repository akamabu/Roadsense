import RoadSenseKit
import SwiftUI

struct WatchDashboardView: View {
    @ObservedObject var receiver: WatchSessionReceiver

    private var bgColor: Color {
        guard let lvl = receiver.latestPayload?.lvl else { return .black }
        switch lvl {
        case 3: return Color(red: 0.55, green: 0.0, blue: 0.0)
        case 2: return Color(red: 0.25, green: 0.14, blue: 0.0)
        default: return .black
        }
    }

    var body: some View {
        VStack(spacing: 6) {
            HStack(spacing: 10) {
                VStack {
                    Text(receiver.latestPayload.map { "\($0.spd)" } ?? "--")
                        .font(.system(size: 38, weight: .bold, design: .rounded))
                        .foregroundColor(.white)
                    Text("km/h")
                        .font(.caption2)
                        .foregroundColor(.gray)
                }

                ZStack {
                    Circle()
                        .fill(Color.white)
                        .overlay(Circle().stroke(Color.red, lineWidth: 5))
                        .frame(width: 56, height: 56)
                    Text(receiver.latestPayload?.lim.map(String.init) ?? "--")
                        .font(.title3.bold())
                        .foregroundColor(.black)
                }
            }

            if let nxt = receiver.latestPayload?.nxt {
                Text("\(nxt.k.labelVi) • \(nxt.d) m")
                    .font(.caption)
                    .foregroundColor(.yellow)
                    .lineLimit(1)
            }

            if let p = receiver.latestPayload {
                let badges = [
                    p.urb == true ? "Khu ĐT" : nil,
                    p.ovt == true ? "Cấm vượt" : nil
                ].compactMap { $0 }.joined(separator: " · ")
                if !badges.isEmpty {
                    Text(badges)
                        .font(.caption2)
                        .foregroundColor(.mint)
                }
            }

            Toggle("GPS nền", isOn: Binding(
                get: { receiver.standaloneLocationActive },
                set: { receiver.setStandaloneLocationMode($0) }
            ))
            .font(.caption2)

            Text("© OpenStreetMap")
                .font(.system(size: 9))
                .foregroundColor(.gray)
        }
        .padding(.horizontal, 6)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(bgColor.ignoresSafeArea())
    }
}
