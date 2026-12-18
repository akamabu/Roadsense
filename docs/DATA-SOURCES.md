# Nguồn dữ liệu

Tổng hợp từ báo cáo nghiên cứu ngày 18/12/2026. Ô ghi "chưa xác minh" nghĩa là chưa có nguồn chính thức xác nhận.

| Nguồn | Có gì | Giấy phép | Dùng cho |
|---|---|---|---|
| OpenStreetMap (Geofabrik Vietnam PBF, Overpass) | `maxspeed`, `traffic_sign`, `highway=speed_camera`, `enforcement`, trạm thu phí, trạm dừng nghỉ | ODbL 1.0 | Nguồn chính cho MVP |
| Overture Maps (Transportation) | Đoạn đường có `speed_limits` (gộp từ OSM và nguồn khác) | ODbL 1.0 (lớp Transportation) | Đối chiếu. Độ phủ bổ sung ở VN chưa xác minh |
| Mapillary API v4 | Ảnh đường phố, biển báo do AI phát hiện | Ảnh CC BY-SA 4.0. Quyền trích xuất vào OSM được Mapillary cấp rõ. Quyền phân phối lại trực tiếp: chưa xác minh | Gợi ý biển, đối chứng, đóng góp vào OSM |
| KartaView | Ảnh đường phố, biển báo (qua plugin JOSM) | Mã MIT, ảnh CC BY-SA 4.0 | Đối chiếu thủ công |
| Panoramax | Hạ tầng ảnh đường phố mã nguồn mở, có thể tự vận hành | Ảnh theo từng instance (Etalab LO 2.0 hoặc CC BY-SA 4.0 kèm quyền phái sinh) | Instance cộng đồng cho Việt Nam |
| Bộ Xây dựng, Cục Đường bộ VN | Danh mục dữ liệu mở 2026-2030 (QĐ 943/QĐ-BXD), thông báo tải trọng cầu đường | Chưa xác minh | Chưa có API hoặc GIS mở cho biển tốc độ. Cần liên hệ trực tiếp |
| Cục CSGT, cổng dữ liệu mở địa phương (TP.HCM, Đà Nẵng) | Vị trí camera phạt nguội rải rác, cổng TP.HCM có biển tốc độ trên bản đồ web | Chưa xác minh | Không scrape khi chưa có giấy phép |
| HF `star092304/Traffic-sign-detection-VietNam` | 82 lớp ảnh biển VN, không có GPS | CC-BY-4.0 | Huấn luyện nhận diện biển |
| HF `NghiMe/vietspeedyolo` | Ảnh R.420, R.421 (nhỏ) | MIT | Huấn luyện nhận diện biển |
| Zalo AI 2025, một số dataset Kaggle/GitHub | Ảnh biển VN | CC-BY-NC-4.0 (Zalo AI 2025), còn lại chưa xác minh | **Không dùng** nếu không tương thích MIT |

## Không dùng

- Cơ sở dữ liệu của GOFA, WYN, VietMap Live, ICAR GSpeed, Kiki Auto (scrape hay dịch ngược).
- Dữ liệu CC-BY-NC.
- Mã nguồn GPL (OsmAnd, StreetComplete, Velociraptor).

## Văn bản pháp quy liên quan

- QCVN 41:2024/BGTVT về báo hiệu đường bộ (Thông tư 51/2024/TT-BGTVT, hiệu lực 01/01/2025). Dự thảo QCVN 41:2026/BXD thay thế, tình trạng ban hành chính thức chưa xác minh.
- Thông tư 38/2024/TT-BGTVT về tốc độ và khoảng cách an toàn (đang có dự thảo sửa đổi 11/2026).
- Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 và Nghị định 356/2025/NĐ-CP (hiệu lực 01/01/2026).
- Luật Đo đạc và bản đồ 27/2018/QH14, Nghị định 27/2019/NĐ-CP, sửa đổi bởi Nghị định 39/2026/NĐ-CP.

Các điều khoản pháp lý nên được người có chuyên môn xác nhận trước khi phát hành.
