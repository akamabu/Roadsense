# Báo cáo Độ phủ Dữ liệu OSM Việt Nam (Cao tốc & Quốc lộ)

- **Tệp nguồn:** `vietnam-latest.osm.pbf` (320.6 MB, timestamp tệp: `2026-12-27T21:21:36Z`)
- **Bán kính gán nút biển báo/camera cạnh đường:** `25 m` (ngoài các nút nằm trực tiếp trên `way`)
- **Quy ước lọc:** Không gộp các nhánh dẫn (`motorway_link`, `trunk_link`, `primary_link`). Đường đôi một chiều chia 2 cho chiều dài tim đường ước tính (`est_centerline_km`).

## 1. Tổng quan toàn quốc so với mốc thực tế

| Nhóm đường | Số mã tuyến OSM | Tổng dài hình học (km) | Ước tính tim đường (km) | `% maxspeed` | `% lanes` | `% oneway` | `% lanes & oneway` | Nút `traffic_sign` | Nút `speed_camera` | Sửa gần nhất |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Cao tốc (`highway=motorway`) | 23 | 6476.47 | 3238.23 | 96.86% | 97.62% | 99.49% | 97.37% | 598 | 28 | 2026-12-26 |
| Quốc lộ (`trunk`/`primary` có `ref` QL/CT) | 165 | 28089.41 | 24260.54 | 22.38% | 45.59% | 30.34% | 19.31% | 129 | 3 | 2026-12-27 |

**Đối chiếu mốc thực tế tham khảo:**
- **Cao tốc:** Mốc thực tế đầu năm 2026 khoảng **3000 km** ([VietnamPlus](https://www.vietnamplus.vn/tu-ky-tich-3000km-cao-toc-den-be-phong-hien-thuc-hoa-5000km-cao-toc-post1090504.vnp)). Trên OSM ghi nhận **6476.47 km** hình học (ước tính **3238.23 km** tim đường, tương đương **107.9%** mốc thực tế).
- **Quốc lộ:** Mốc quy hoạch mạng lưới quốc gia gồm **172 tuyến**, tổng dài khoảng **29800 km** ([VietNamNet](https://vietnamnet.vn/cong-bo-mang-luoi-duong-bo-quoc-gia-co-9000-km-duong-cao-toc-775085.html)). Trên OSM (`trunk`/`primary` có `ref` QL/CT) ghi nhận **165** mã tuyến, tổng dài hình học **28089.41 km** (**94.3%**) và ước tính tim đường **24260.54 km** (**81.4%**).

## 2. Thống kê toàn quốc nút biển báo & camera trên OSM Việt Nam

| Chỉ số (toàn lãnh thổ Việt Nam trong PBF) | Số lượng |
|---|---:|
| Tổng nút có gắn `traffic_sign*` (không tính `:direction`) | 1290 |
| Nút khớp mã `R.420` (vào khu đông dân cư) | 1 |
| Nút khớp mã `R.421` (ra khu đông dân cư) | 0 |
| Nút có thẻ `traffic_sign=city_limit` (kiểu gắn thẻ thay thế R.420/R.421) | 15 |
| Nút khớp mã `P.125` (cấm vượt) | 0 |
| Nút khớp mã `P.126` (cấm ô tô tải vượt) | 0 |
| Nút khớp mã `P.127*` (tốc độ tối đa theo QCVN 41) | 0 |
| Nút có giá trị `traffic_sign=maxspeed` chung | 568 |
| Nút `highway=speed_camera` | 45 |
| Relation `type=enforcement` | 31 |
| Nút vai trò `device` trong `Relation:enforcement` | 27 |

Phân loại `Relation:enforcement`: `maxspeed`: 29, `(chưa gắn giá trị)`: 2

### Top giá trị thẻ `traffic_sign*` phổ biến nhất toàn quốc

| Giá trị `traffic_sign` | Số lần xuất hiện |
|---|---:|
| `yes` | 654 |
| `maxspeed` | 568 |
| `city_limit` | 15 |
| `hazard` | 4 |
| `stop` | 3 |
| `VN:102` | 3 |
| `P.102: Wrong way` | 3 |
| `W.245a: Slow down` | 3 |
| `distance_marker` | 2 |
| `maxheight` | 2 |
| `overtaking` | 2 |
| `Cấm ô tô rẽ trái từ 6:00AM đến 22:00PM` | 2 |
| `Go straight/ Turn right` | 2 |
| `motorcycle:conditional=no @ (displacement < 70cc)` | 2 |
| `P.110a: No bicycles` | 2 |

## 3. Các tuyến trọng điểm (`CT.01`, `QL.1` / `QL.1A`, `QL.5`, `QL.51`)

| Tuyến | Nhóm | Số way | Dài hình học (km) | Ước tính tim đường (km) | `% maxspeed` | `% lanes` | `% oneway` | `traffic_sign` | `R.420` | `R.421` | `P.125` | `P.127` | `speed_camera` | Sửa gần nhất |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `CT.01` | Cao tốc | 4835 | 4000.78 | 2000.39 | 99.86% | 99.36% | 99.78% | 225 | 0 | 0 | 0 | 0 | 28 | 2026-12-26 |
| `CT.01` | Quốc lộ | 29 | 12.48 | 6.24 | 70.89% | 100.00% | 100.00% | 4 | 0 | 0 | 0 | 0 | 0 | 2026-11-18 |
| `QL.1` | Cao tốc | 204 | 140.99 | 70.49 | 96.42% | 99.97% | 98.74% | 105 | 0 | 0 | 0 | 0 | 0 | 2026-12-16 |
| `QL.1` | Quốc lộ | 5301 | 4459.59 | 2706.53 | 32.00% | 61.19% | 80.85% | 30 | 0 | 0 | 0 | 0 | 0 | 2026-12-27 |
| `QL.5` | Quốc lộ | 554 | 283.49 | 141.75 | 44.18% | 43.91% | 100.00% | 6 | 0 | 0 | 0 | 0 | 0 | 2026-12-27 |
| `QL.51` | Quốc lộ | 362 | 159.66 | 82.29 | 100.00% | 96.59% | 96.92% | 27 | 0 | 0 | 0 | 0 | 0 | 2026-12-19 |

## 4. Top 30 tuyến dài nhất theo phân loại

| Tuyến | Nhóm | Số way | Dài hình học (km) | Ước tính tim đường (km) | `% maxspeed` | `% lanes` | `% oneway` | `traffic_sign` | `R.420` | `R.421` | `P.125` | `P.127` | `speed_camera` | Sửa gần nhất |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `QL.1` | Quốc lộ | 5301 | 4459.59 | 2706.53 | 32.00% | 61.19% | 80.85% | 30 | 0 | 0 | 0 | 0 | 0 | 2026-12-27 |
| `CT.01` | Cao tốc | 4835 | 4000.78 | 2000.39 | 99.86% | 99.36% | 99.78% | 225 | 0 | 0 | 0 | 0 | 28 | 2026-12-26 |
| `QL.14` | Quốc lộ | 865 | 1320.30 | 1149.61 | 18.13% | 83.77% | 40.69% | 2 | 0 | 0 | 0 | 0 | 1 | 2026-12-17 |
| `CT.02` | Cao tốc | 1344 | 1075.95 | 537.98 | 96.56% | 99.98% | 99.44% | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-09 |
| `QL.279` | Quốc lộ | 530 | 959.97 | 940.47 | 1.33% | 8.33% | 4.12% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-23 |
| `QL.15` | Quốc lộ | 285 | 606.51 | 592.60 | 33.30% | 48.43% | 4.60% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-27 |
| `QL.37` | Quốc lộ | 535 | 601.77 | 562.92 | 12.40% | 33.03% | 13.18% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-25 |
| `QL.14C` | Quốc lộ | 163 | 562.68 | 555.44 | 4.93% | 26.33% | 2.57% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-14 |
| `QL.6` | Quốc lộ | 283 | 504.96 | 475.82 | 9.62% | 41.11% | 13.43% | 1 | 0 | 0 | 0 | 0 | 0 | 2026-12-27 |
| `CT.02` | Quốc lộ | 215 | 497.02 | 491.29 | 49.41% | 59.37% | 8.83% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-27 |
| `CT.05` | Cao tốc | 539 | 457.49 | 228.74 | 94.54% | 94.78% | 99.43% | 132 | 0 | 0 | 0 | 0 | 0 | 2026-11-27 |
| `QL.32` | Quốc lộ | 343 | 402.25 | 379.37 | 4.41% | 29.54% | 11.37% | 1 | 0 | 0 | 0 | 0 | 0 | 2026-12-27 |
| `QL.18` | Quốc lộ | 905 | 400.69 | 294.89 | 29.07% | 93.35% | 52.81% | 35 | 1 | 0 | 0 | 0 | 0 | 2026-12-18 |
| `QL.2` | Quốc lộ | 393 | 395.40 | 324.22 | 0.07% | 38.71% | 47.58% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-22 |
| `QL.3` | Quốc lộ | 253 | 373.88 | 335.93 | 2.64% | 11.07% | 20.30% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-08 |
| `QL.10` | Quốc lộ | 538 | 359.30 | 247.28 | 16.78% | 72.71% | 67.13% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-25 |
| `CT.06` | Cao tốc | 472 | 353.41 | 176.70 | 100.00% | 100.00% | 100.00% | 106 | 0 | 0 | 0 | 0 | 0 | 2026-12-17 |
| `QL.4A` | Quốc lộ | 117 | 352.54 | 346.61 | 4.61% | 10.61% | 3.44% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-04 |
| `QL.4H` | Quốc lộ | 153 | 343.30 | 339.79 | 7.34% | 0.00% | 2.04% | 2 | 0 | 0 | 0 | 0 | 0 | 2026-12-04 |
| `QL.19` | Quốc lộ | 245 | 330.58 | 284.42 | 20.50% | 36.76% | 27.96% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-17 |
| `QL.16` | Quốc lộ | 126 | 328.45 | 328.45 | 0.00% | 20.76% | 0.00% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-03-07 |
| `QL.12` | Quốc lộ | 158 | 327.98 | 320.19 | 0.96% | 31.18% | 4.75% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-05 |
| `QL.55` | Quốc lộ | 259 | 325.20 | 308.57 | 3.59% | 32.74% | 10.26% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-19 |
| `QL.28` | Quốc lộ | 129 | 320.39 | 315.73 | 3.17% | 14.08% | 6.34% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-22 |
| `QL.29` | Quốc lộ | 108 | 305.26 | 285.82 | 92.65% | 92.65% | 12.74% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-02 |
| `QL.27` | Quốc lộ | 146 | 292.27 | 279.09 | 78.10% | 99.73% | 9.02% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-22 |
| `QL.20` | Quốc lộ | 208 | 288.44 | 280.58 | 8.95% | 67.25% | 5.53% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-22 |
| `QL.34` | Quốc lộ | 114 | 287.67 | 282.61 | 0.00% | 30.66% | 3.51% | 0 | 0 | 0 | 0 | 0 | 0 | 2026-12-10 |
| `QL.5` | Quốc lộ | 554 | 283.49 | 141.75 | 44.18% | 43.91% | 100.00% | 6 | 0 | 0 | 0 | 0 | 0 | 2026-12-27 |
| `QL.13` | Quốc lộ | 432 | 278.34 | 156.45 | 6.28% | 81.44% | 87.58% | 3 | 0 | 0 | 0 | 0 | 0 | 2026-12-27 |

## 5. Nhận xét & bước tiếp theo

- **Ý nghĩa với RoadSense MVP:** Tỷ lệ `% maxspeed` và số lượng nút `traffic_sign` (`R.420`/`R.421`, `P.127`) cho thấy mức độ cần thiết của bộ **tốc độ mặc định theo Thông tư 38/2024** (Issue #2) kết hợp thuộc tính `lanes`/`oneway` khi đoạn đường chưa gắn thẻ `maxspeed`.
- **Theo dõi biến động theo thời gian:** Có thể kết hợp [HeiGIT ohsome API / OQAPI](https://heigit.org/introducing-the-new-oqapi-country-dashboard/) để xem đường cong tăng trưởng lịch sử, và đối soát tự động hàng tuần qua workflow GitHub Actions của repo.
