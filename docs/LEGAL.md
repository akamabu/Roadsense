# Tài liệu Pháp lý & Tuân thủ (Issue #10)

> **Tình trạng:** Bản rà soát kỹ thuật – pháp lý phục vụ thiết kế và chuẩn bị phát hành (ngày đối chiếu: **18/12/2026**). **Không thay thế tư vấn pháp lý chính thức** — xem danh sách đầu việc cần luật sư xác nhận ở Mục 7.

---

## 1. Tách biệt giấy phép Mã nguồn (MIT) và Dữ liệu (ODbL 1.0)

| Thành phần | Giấy phép | Tài liệu trong repo | Nghĩa vụ chính |
|---|---|---|---|
| Mã nguồn ứng dụng, lõi Rust, script pipeline, schema | **MIT License** | [`LICENSE`](../LICENSE) | Giữ thông báo bản quyền và điều khoản MIT khi phân phối mã/binary |
| Dữ liệu bản đồ, mạng đường, biển báo & camera trích xuất từ OpenStreetMap | **ODbL 1.0** | [`DATA_LICENSE.md`](../DATA_LICENSE.md) | Ghi nguồn bắt buộc; chia sẻ lại nếu phân phối *Derivative Database* |
| Thư viện bên thứ ba & nguồn dữ liệu tham khảo | MIT / BSD / Apache-2.0 / CC | [`NOTICE`](../NOTICE) | Ghi nhận bản quyền đầy đủ theo từng thành phần |

### Quy tắc ghi nguồn `© OpenStreetMap contributors` (Bắt buộc)
Theo [OSMF Licence FAQ](https://osmfoundation.org/wiki/Licence/Licence_and_Legal_FAQ), mọi sản phẩm hiển thị hoặc dùng dữ liệu OSM đều phải hiển thị rõ:
- Dòng chữ **`© OpenStreetMap contributors`** (kèm liên kết tới `https://www.openstreetmap.org/copyright` và ODbL 1.0) ở góc màn hình bản đồ chính, màn hình "Giới thiệu / Giấy phép" trên điện thoại, màn hình thông tin gọn trên đồng hồ (`© OpenStreetMap`), và trong tệp `ATTRIBUTION.txt` của mỗi gói dữ liệu tỉnh.

### Ranh giới *Derivative Database* vs *Collective Database*
- **Chính sách của RoadSense:** Ưu tiên tối đa **đóng góp ngược trực tiếp vào OpenStreetMap** (qua JOSM / iD / OSM Notes kèm `source=survey` / `Mapillary` / `Panoramax`) thay vì duy trì một CSDL biển báo đóng tách rời.
- Khi cần phân phối thêm điểm cảnh báo cộng đồng tạm thời chưa đưa kịp lên OSM:
  - **Không trộn vào geometry OSM:** Lưu bảng/tệp riêng (chỉ chứa ID nội bộ, tọa độ độc lập, loại biển, thời điểm xác minh) để cấu thành **Collective Database** độc lập, không bị ODbL ràng buộc ngược sang báo cáo tạm thời có vòng đời ngắn.
  - Nếu ghép trực tiếp dữ liệu ngoài vào hình học hoặc thẻ của tập `roads`/`signs` xuất ra từ OSM để phát hành thành một CSDL thống nhất (*Derivative Database*), toàn bộ tập kết hợp đó phải tuân thủ **ODbL 1.0** (không dùng dữ liệu `CC-BY-NC` hoặc `CC BY-SA` chưa có ngoại lệ ODbL).

---

## 2. Chủ quyền bản đồ nền & Pháp luật Đo đạc, Bản đồ Việt Nam

- **Căn cứ pháp lý:**
  - Luật Đo đạc và bản đồ số **27/2018/QH14** ([Văn bản hợp nhất 70/VBHN-VPQH năm 2026](https://luatvietnam.vn/tai-nguyen/van-ban-hop-nhat-70-vbhn-vpqh-2026-hop-nhat-luat-do-dac-va-ban-do-430274-d5.html)).
  - Nghị định **27/2019/NĐ-CP** ([phapluat.gov.vn](https://phapluat.gov.vn/legal-documents/134555)) được sửa đổi, bổ sung bởi **Nghị định 39/2026/NĐ-CP** (hiệu lực 25/01/2026 – [Báo Chính phủ](https://baochinhphu.vn/sua-doi-mot-so-quy-dinh-ve-hoat-dong-do-dac-va-ban-do-102260126181831849.htm)).
- **Yêu cầu kỹ thuật bắt buộc cho bản đồ nền:**
  1. Thể hiện đầy đủ, chính xác chủ quyền lãnh thổ Việt Nam, đường biên giới quốc gia và hai quần đảo **Hoàng Sa (Đà Nẵng)**, **Trường Sa (Khánh Hòa)** bằng tiếng Việt chuẩn quy định pháp luật hiện hành.
  2. **Quyết định kỹ thuật:** Không gọi trực tiếp tile server công cộng mặc định quốc tế (dễ hiển thị sai tên địa danh/biển đảo hoặc đường ranh giới theo dữ liệu đa ngôn ngữ thô). Thay vào đó, sử dụng **MapLibre** kết hợp **vector tiles (PMTiles/Planetiler) tự build** có lớp lọc/override địa danh hành chính Việt Nam (34 tỉnh/thành sau 01/07/2025) và kiểm tra thủ công hiển thị Hoàng Sa, Trường Sa ở mọi mức zoom trước khi phát hành.

---

## 3. Bảo vệ dữ liệu cá nhân (Luật 91/2025/QH15 & Nghị định 356/2025/NĐ-CP)

- **Căn cứ:** Luật Bảo vệ dữ liệu cá nhân số **91/2025/QH15** ([Cổng TTĐT Chính phủ](https://chinhphu.vn/?pageid=27160&docid=214590&classid=1&typegroupid=3)) và **Nghị định 356/2025/NĐ-CP** ([phapluat.gov.vn](https://phapluat.gov.vn/legal-documents/187276)), cùng có hiệu lực từ **01/01/2026**.
- **Nguyên tắc Privacy-by-Design trong RoadSense:**
  1. **Offline-first & không định danh hành trình:** Xử lý GPS, map matching và cảnh báo hoàn toàn trên điện thoại. Không gửi tọa độ GPS thời gian thực lên máy chủ khi chạy chế độ lái xe bình thường.
  2. **Đồng ý minh bạch (Opt-in):** Mọi tính năng gửi báo cáo biển báo hoặc ảnh dashcam đều phải tắt mặc định; chỉ bật khi người dùng đọc thông báo mục đích xử lý dữ liệu và chủ động đồng ý.
  3. **Ẩn danh hóa bắt buộc trước khi rời thiết bị:** Ảnh đường phố do người dùng đóng góp **phải được làm mờ tự động khuôn mặt và biển số xe trên thiết bị (on-device)** và xóa siêu dữ liệu không cần thiết (giữ lại tọa độ, hướng và thời điểm) trước khi tải lên server kiểm duyệt hoặc Panoramax/Mapillary.
  4. **Hạn chế lưu trữ & chuyển dữ liệu ra nước ngoài:** Khi sử dụng máy chủ cộng đồng hoặc chuyển tập ảnh đóng góp sang nền tảng lưu trữ đặt ngoài lãnh thổ Việt Nam, cần lập hồ sơ đánh giá tác động xử lý/chuyển dữ liệu cá nhân ra nước ngoài (nếu ảnh còn khả năng nhận dạng) theo hướng dẫn của Nghị định 356/2025/NĐ-CP.

---

## 4. An toàn lái xe, miễn trừ trách nhiệm & Quy định kho ứng dụng

### Mẫu thông báo miễn trừ trách nhiệm trong ứng dụng (lần mở đầu & màn hình Giới thiệu)
> **Tiếng Việt:** *RoadSense là công cụ hỗ trợ lái xe mã nguồn mở, không thay thế việc quan sát trực tiếp. Dữ liệu bản đồ và biển báo (© OpenStreetMap contributors) có thể chưa đầy đủ hoặc chưa cập nhật kịp thay đổi tổ chức giao thông mới nhất. Người điều khiển phương tiện luôn phải chấp hành biển báo hiệu thực tế, vạch kẻ đường, đèn tín hiệu và hiệu lệnh của người điều khiển giao thông.*

### Đối chiếu quy định App Store (Apple) & AppGallery / Wear Engine (Huawei)
- **Apple App Store Review Guidelines** ([developer.apple.com](https://developer.apple.com/app-store/review/guidelines/)):
  - **1.2 (UGC):** Nếu app có tính năng người dùng báo cáo biển/camera trực tiếp trong app → bắt buộc có bộ lọc nội dung thô tục/spam, nút báo cáo lạm dụng, khóa tài khoản vi phạm và kênh liên hệ quản trị viên.
  - **1.4 / 1.4.3 (An toàn):** Không khuyến khích chạy quá tốc độ; **không** hiển thị chốt kiểm tra nồng độ cồn/CSGT di động trừ thông tin do cơ quan thực thi pháp luật công bố công khai. Cảnh báo giới hạn tốc độ & camera cố định để nâng cao tuân thủ luật là hợp lệ.
  - **2.4.2 & 2.5.4 (Pin & Chạy nền):** Sử dụng `CLBackgroundActivitySession` / `allowsBackgroundLocationUpdates` cho dẫn đường, **không** dùng `HKWorkoutSession` cho lái ô tô.
  - **5.1.3 & 5.1.5 (Dữ liệu sức khỏe & Vị trí):** Chỉ xin quyền vị trí gắn với tính năng dẫn đường/cảnh báo; không xin quyền HealthKit nếu không cung cấp tính năng sức khỏe thực chất.
- **Huawei AppGallery & Wear Engine:** Tuân thủ giới hạn kênh P2P (≤ 1 KB), kênh thông báo mẫu (≤ 400 ký tự), đăng ký chữ ký SHA-256 mọi nguồn cài đặt trên AppGallery Connect.

---

## 5. Cân nhắc tư cách phát hành (Cá nhân vs Tổ chức)

| Khía cạnh | Tài khoản Cá nhân | Tài khoản Tổ chức / Pháp nhân |
|---|---|---|
| **Chi phí đăng ký** | Huawei miễn phí; Apple **\$99/năm** | Huawei miễn phí; Apple **\$99/năm** (cần mã **D-U-N-S**) |
| **Quyền Huawei Wear Engine** | Cấp được `DEVICE_MANAGER` & `NOTIFY` (đủ cho MVP) | Cấp thêm `WEAR_USER_STATUS`, `DEVICE_SN` (chưa cần cho MVP) |
| **Phát hành tại VN** | Dễ khởi động nhanh giai đoạn thử nghiệm | Thuận lợi hơn khi làm thủ tục xác nhận/xuất bản bản đồ số hoặc hợp tác dữ liệu mở với cơ quan nhà nước (BXD/DRVN/Sở) |
| **Trách nhiệm pháp lý** | Gắn trực tiếp với cá nhân đứng tên tài khoản | Tách bạch trách nhiệm dân sự thông qua tổ chức chủ quản |

**Khuyến nghị giai đoạn hiện tại:** Dùng tài khoản cá nhân để hoàn thiện MVP mã nguồn mở và thử nghiệm Wear Engine (vì đã đủ quyền `DEVICE_MANAGER` + `NOTIFY`); trước khi phát hành bản chính thức rộng rãi có máy chủ cộng đồng/vector tile Việt Nam, cân nhắc thành lập tổ chức hoặc hợp tác với tổ chức pháp nhân tại Việt Nam.

---

## 6. Nguồn bị cấm tuyệt đối
- Không scrape hoặc dịch ngược dữ liệu của GOFA, WYN, VietMap Live, ICAR GSpeed, Kiki Auto hoặc bất kỳ sản phẩm thương mại nào.
- Không tích hợp tập dữ liệu mang giấy phép phi thương mại (`CC-BY-NC-4.0`, ví dụ Zalo AI 2025) hoặc sao chép mã nguồn `GPLv3` (OsmAnd, StreetComplete, Velociraptor) vào dự án MIT.

---

## 7. Danh sách việc cần luật sư tại Việt Nam xác nhận trước khi phát hành công khai

1. **Nghĩa vụ xuất bản / cấp phép bản đồ số tại Việt Nam:** Ứng dụng mã nguồn mở phi lợi nhuận phát hành miễn phí sử dụng vector tile tự build từ OSM có thuộc diện phải xin giấy phép hoạt động đo đạc và bản đồ hoặc xác nhận xuất bản bản đồ theo Luật 27/2018/QH14 & Nghị định 39/2026/NĐ-CP hay không?
2. **Tính hợp lệ của bản đồ nền tự render:** Xác nhận hình ảnh hiển thị ranh giới quốc gia, địa danh hành chính 34 tỉnh/thành và hai quần đảo Hoàng Sa, Trường Sa đáp ứng đúng quy định hiện hành.
3. **Thẩm định Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15 & Nghị định 356/2025/NĐ-CP:** Nếu triển khai server cộng đồng nhận ảnh dashcam đã làm mờ mặt/biển số, có cần nộp Hồ sơ đánh giá tác động xử lý dữ liệu cá nhân và đánh giá chuyển dữ liệu ra nước ngoài (khi đóng góp ngược sang Mapillary/OSM) không?
4. **Tính pháp lý của tính năng cảnh báo camera cố định:** Xác nhận phạm vi mô tả thông tin camera công khai/cố định hoàn toàn hợp pháp theo quy định giao thông đường bộ Việt Nam, không bị coi là cản trở hoạt động tuần tra kiểm soát.
5. **Tư cách pháp nhân vận hành máy chủ cộng đồng:** Chọn mô hình pháp nhân (doanh nghiệp xã hội / hội nghề nghiệp / tổ chức OSS) để giảm rủi ro trách nhiệm cá nhân cho các maintainer.
