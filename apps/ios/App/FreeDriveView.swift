import SwiftUI

struct FreeDriveView: View {
    @ObservedObject var driver: LocationDriver

    private var backgroundColor: Color {
        switch driver.alertLevel {
        case 3: return Color(red: 0.45, green: 0.0, blue: 0.0)
        case 2: return Color(red: 0.22, green: 0.14, blue: 0.0)
        default: return Color(red: 0.05, green: 0.07, blue: 0.09)
        }
    }

    var body: some View {
        VStack(spacing: 18) {
            Text(driver.statusText)
                .font(.footnote)
                .foregroundColor(.blue)
                .multilineTextAlignment(.center)

            HStack(spacing: 28) {
                VStack {
                    Text("\(driver.speedKmh)")
                        .font(.system(size: 68, weight: .bold, design: .rounded))
                        .foregroundColor(.white)
                    Text("km/h")
                        .font(.subheadline)
                        .foregroundColor(.gray)
                }

                ZStack {
                    Circle()
                        .fill(Color.white)
                        .overlay(
                            Circle().stroke(Color.red, lineWidth: 8)
                        )
                        .frame(width: 108, height: 108)
                    Text(driver.speedLimitKmh.map(String.init) ?? "--")
                        .font(.system(size: 36, weight: .bold, design: .rounded))
                        .foregroundColor(.black)
                }
            }

            HStack(spacing: 12) {
                if driver.inUrban {
                    Label("Khu đông dân cư", systemImage: "building.2")
                        .padding(.horizontal, 10)
                        .padding(.vertical, 6)
                        .background(Color.blue.opacity(0.25))
                        .cornerRadius(8)
                        .foregroundColor(.white)
                }
                if driver.noOvertaking {
                    Label("Cấm vượt", systemImage: "exclamationmark.triangle")
                        .padding(.horizontal, 10)
                        .padding(.vertical, 6)
                        .background(Color.orange.opacity(0.3))
                        .cornerRadius(8)
                        .foregroundColor(.white)
                }
            }

            Picker("Nhóm xe TT 38/2024", selection: Binding(
                get: { driver.selectedVehicle },
                set: { driver.setVehicle($0) }
            )) {
                Text("Ô tô con / tải <= 3,5 tấn").tag("car_light")
                Text("Xe > 28 chỗ / tải > 3,5 tấn").tag("heavy")
                Text("Buýt / đầu kéo sơ-mi").tag("bus_tractor_special")
                Text("Kéo rơ-moóc / xi-téc").tag("trailer_tank_mixer")
            }
            .pickerStyle(.menu)

            Button(action: {
                if driver.isDriving {
                    driver.stopFreeDrive()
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

            Spacer()

            VStack(spacing: 4) {
                Text("© OpenStreetMap contributors (ODbL 1.0)")
                    .font(.caption2)
                    .foregroundColor(.gray)
                Text("Chỉ hỗ trợ lái xe. Luôn tuân thủ biển báo thực tế.")
                    .font(.caption2)
                    .foregroundColor(.secondary)
            }
        }
        .padding()
        .background(backgroundColor.ignoresSafeArea())
    }
}
