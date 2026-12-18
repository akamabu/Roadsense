import RoadSenseKit
import SwiftUI

struct FreeDriveView: View {
    @ObservedObject var driver: LocationDriver
    @State private var showScorecard = false

    private var backgroundColor: Color {
        switch driver.alertLevel {
        case 3: return Color(red: 0.45, green: 0.0, blue: 0.0)
        case 2: return Color(red: 0.22, green: 0.14, blue: 0.0)
        default: return Color(red: 0.05, green: 0.07, blue: 0.09)
        }
    }

    var body: some View {
        ScrollView {
            VStack(spacing: 14) {
                Text(driver.statusText)
                    .font(.footnote)
                    .foregroundColor(.blue)
                    .multilineTextAlignment(.center)

                HStack(spacing: 28) {
                    VStack {
                        Text("\(driver.speedKmh)")
                            .font(.system(size: 64, weight: .bold, design: .rounded))
                            .foregroundColor(.white)
                        Text("km/h")
                            .font(.subheadline)
                            .foregroundColor(.gray)
                    }

                    QcvnSignBadge(limitKmh: driver.speedLimitKmh, alertLevel: driver.alertLevel)
                }

                if let advisory = driver.coastDown {
                    CoastDownArcGauge(advisory: advisory)
                }

                if let zone = driver.averageSpeedZone {
                    HStack {
                        Label("TB đoạn: \(zone.currentAvgKmh)/\(zone.limitKmh) km/h", systemImage: "camera.metering.spot")
                            .font(.caption.weight(.semibold))
                            .foregroundColor(zone.isOverLimit ? .red : .mint)
                        Spacer()
                        Text("Gợi ý \(zone.recommendedKmh) km/h • còn \(zone.remainingM)m")
                            .font(.caption2)
                            .foregroundColor(.secondary)
                    }
                    .padding(8)
                    .background(Color.white.opacity(0.08))
                    .cornerRadius(8)
                }

                HStack(spacing: 8) {
                    if driver.onElevatedWay {
                        Label("Cầu vượt L+\(driver.roadLayer)", systemImage: "road.lanes")
                            .font(.caption)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 5)
                            .background(Color.teal.opacity(0.35))
                            .cornerRadius(8)
                            .foregroundColor(.white)
                    }
                    if let safeDist = driver.safeDistanceM {
                        Label("Cự ly >= \(safeDist)m", systemImage: "car.2")
                            .font(.caption)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 5)
                            .background(Color.indigo.opacity(0.35))
                            .cornerRadius(8)
                            .foregroundColor(.white)
                    }
                    if driver.inUrban {
                        Label("Khu ĐT", systemImage: "building.2")
                            .font(.caption)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 5)
                            .background(Color.blue.opacity(0.3))
                            .cornerRadius(8)
                            .foregroundColor(.white)
                    }
                    if driver.noOvertaking {
                        Label("Cấm vượt", systemImage: "exclamationmark.triangle")
                            .font(.caption)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 5)
                            .background(Color.orange.opacity(0.35))
                            .cornerRadius(8)
                            .foregroundColor(.white)
                    }
                }

                HStack {
                    Picker("Nhóm xe", selection: Binding(
                        get: { driver.selectedVehicle },
                        set: { driver.setVehicle($0) }
                    )) {
                        Text("Ô tô con / <= 3,5T").tag("car_light")
                        Text("> 28 chỗ / > 3,5T").tag("heavy")
                        Text("Buýt / Đầu kéo").tag("bus_tractor_special")
                        Text("Kéo rơ-moóc").tag("trailer_tank_mixer")
                    }
                    .pickerStyle(.menu)

                    Spacer()

                    Picker("Làn", selection: Binding(
                        get: { driver.currentLane ?? 0 },
                        set: { driver.setLane($0 == 0 ? nil : $0) }
                    )) {
                        Text("Làn tự động").tag(0)
                        Text("Làn 1").tag(1)
                        Text("Làn 2").tag(2)
                        Text("Làn 3").tag(3)
                    }
                    .pickerStyle(.menu)
                }

                HStack(spacing: 12) {
                    Toggle("Đường ướt", isOn: Binding(
                        get: { driver.wetRoad },
                        set: { driver.setWetRoad($0) }
                    ))
                    Toggle("Hắt kính", isOn: $driver.mirrorHud)
                    Toggle("Chỉ Watch", isOn: $driver.quietWatchOnly)
                }
                .font(.caption2)
                .foregroundColor(.white)

                HStack(spacing: 10) {
                    Button(action: {
                        driver.recordQuickPin(kind: "speed_camera", note: "Gắn nhanh iOS")
                    }) {
                        Label("Quick Pin (\(driver.quickPinCount))", systemImage: "mappin.and.ellipse")
                            .font(.subheadline.weight(.semibold))
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 10)
                            .background(Color.orange.opacity(0.85))
                            .foregroundColor(.white)
                            .cornerRadius(10)
                    }

                    Button(action: {
                        if driver.lastScorecard == nil {
                            driver.finishAndBuildScorecard()
                        }
                        showScorecard = true
                    }) {
                        Label("Tổng kết", systemImage: "rosette")
                            .font(.subheadline.weight(.semibold))
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 10)
                            .background(Color.blue.opacity(0.8))
                            .foregroundColor(.white)
                            .cornerRadius(10)
                    }
                }

                Button(action: {
                    if driver.isDriving {
                        driver.stopFreeDrive()
                        showScorecard = driver.lastScorecard != nil
                    } else {
                        driver.startFreeDrive()
                    }
                }) {
                    Text(driver.isDriving ? "Dừng lái tự do" : "Bắt đầu lái tự do")
                        .font(.headline)
                        .frame(maxWidth: .infinity)
                        .padding()
                        .background(driver.isDriving ? Color.red : Color.green)
                        .foregroundColor(.white)
                        .cornerRadius(12)
                }

                VStack(spacing: 4) {
                    Text("© OpenStreetMap contributors (ODbL 1.0)")
                        .font(.caption2)
                        .foregroundColor(.gray)
                    Text("Chỉ hỗ trợ lái xe. Luôn tuân thủ biển báo thực tế.")
                        .font(.caption2)
                        .foregroundColor(.secondary)
                }
                .padding(.top, 8)
            }
            .padding()
        }
        .scaleEffect(x: driver.mirrorHud ? -1 : 1, y: 1)
        .background(backgroundColor.ignoresSafeArea())
        .sheet(isPresented: $showScorecard) {
            TripScorecardSheet(scorecard: driver.lastScorecard, anonymizedGpx: driver.anonymizedGpx)
        }
    }
}

private struct TripScorecardSheet: View {
    let scorecard: NativeTripScorecard?
    let anonymizedGpx: String?

    var body: some View {
        NavigationStack {
            VStack(alignment: .leading, spacing: 12) {
                if let card = scorecard {
                    HStack {
                        Text("Hạng \(card.grade)")
                            .font(.largeTitle.bold())
                            .foregroundColor(.green)
                        Spacer()
                        Text("\(card.safetyScore)/100 điểm")
                            .font(.title2.bold())
                    }
                    Text(card.summaryVi)
                        .font(.subheadline)
                    Divider()
                    Text("Quãng đường: \(card.totalDistanceM) m • Tốc độ TB/Max: \(card.avgSpeedKmh)/\(card.maxSpeedKmh) km/h")
                    Text("Lần vượt tốc độ: \(card.overspeedEvents) (\(card.overspeedDurationS)s) • Nhả ga êm: \(card.smoothCoastDowns)")
                } else {
                    Text("Chưa có dữ liệu hành trình để chấm điểm.")
                        .foregroundColor(.secondary)
                }

                if let gpx = anonymizedGpx {
                    Text("GPX 1.1 ẩn danh (đã cắt 300m đầu/cuối):")
                        .font(.caption.bold())
                    ScrollView {
                        Text(gpx)
                            .font(.system(size: 10, design: .monospaced))
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                    .frame(maxHeight: 180)
                    .padding(8)
                    .background(Color.secondary.opacity(0.1))
                    .cornerRadius(8)
                }
                Spacer()
            }
            .padding()
            .navigationTitle("Tổng kết hành trình")
        }
    }
}
