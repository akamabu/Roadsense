# Đóng góp cho RoadSense

Cảm ơn bạn đã quan tâm. Có ba cách đóng góp chính.

## 1. Dữ liệu (ưu tiên đóng góp thẳng vào OpenStreetMap)

- Biển tốc độ, camera, khu đông dân cư nên được thêm vào OSM (iD, JOSM, StreetComplete, OSM Notes) để mọi người cùng hưởng lợi.
- Ghi `source=survey`, `source=Mapillary` hoặc `source=Panoramax` đúng với nguồn thực tế.
- Không chỉnh sửa hàng loạt hoặc dùng bot khi chưa theo [Import Guidelines](https://wiki.openstreetmap.org/wiki/Import/Guidelines) và [Automated Edits](https://wiki.openstreetmap.org/wiki/Automated_Edits_code_of_conduct).
- Báo biển sai hoặc thiếu qua mẫu issue "Báo cáo dữ liệu".

## 2. Mã nguồn

- Chọn issue, bình luận để nhận việc, tạo nhánh và gửi pull request nhỏ, dễ review.
- Mã đóng góp được cấp phép MIT. Dữ liệu đóng góp theo ODbL 1.0.
- **Không** sao chép mã từ dự án GPL (OsmAnd, StreetComplete, Velociraptor...).
- **Không** lấy dữ liệu từ ứng dụng thương mại (GOFA, WYN, VietMap Live...) bằng scrape hay dịch ngược.
- Thay đổi logic cảnh báo cần kèm test (xem `tools/gpx-replay` khi có).

## 3. Tài liệu và quy chuẩn

- Đối chiếu mã biển với văn bản chính thức (xem issue #3) là việc rất cần, không đòi hỏi biết code.

## Nguyên tắc an toàn

Không thêm tính năng khuyến khích chạy quá tốc độ, né chốt kiểm tra nồng độ cồn hoặc thao tác phức tạp khi xe đang chạy. PR vi phạm sẽ bị từ chối.
