# Đối chiếu sai lệch trang OSM Wiki "OSM tags for routing/Maxspeed" mục Việt Nam

- **Ngày đối chiếu:** 18/12/2026
- **Trang OSM Wiki:** <https://wiki.openstreetmap.org/wiki/OSM_tags_for_routing/Maxspeed> (mục `3.51 Vietnam`)
- **Văn bản pháp quy hiện hành:** Thông tư **38/2024/TT-BGTVT** (hiệu lực từ `01/01/2025`, thay thế Thông tư 31/2019/TT-BGTVT), toàn văn đối chiếu tại <https://www.atld.vn/law/3364/content>.

## Sai lệch phát hiện được

1. **Đảo ngược tốc độ giữa xe tải ≤ 3,5 tấn và xe tải > 3,5 tấn ngoài khu đông dân cư:**
   - **Trên OSM Wiki (mục 3.51):** Ghi nhóm xe tải nhẹ tốc độ thấp hơn (60/70 km/h) trong khi xe tải nặng `hgv` > 3,5 tấn cao hơn (70/80 km/h), và dùng cấu trúc phân loại cũ.
   - **Theo Điều 6 khoản 2 Bảng 2 Thông tư 38/2024/TT-BGTVT:**
     - Ô tô chở người đến 28 chỗ (trừ xe buýt) và **ô tô tải ≤ 3,5 tấn**: **90 km/h** (đường đôi / đường 1 chiều ≥ 2 làn cơ giới) và **80 km/h** (đường 2 chiều / đường 1 chiều 1 làn cơ giới).
     - Ô tô chở người trên 28 chỗ (trừ xe buýt) và **ô tô tải > 3,5 tấn** (trừ xi-téc): **80 km/h** (đường đôi / 1 chiều ≥ 2 làn) và **70 km/h** (đường 2 chiều / 1 chiều 1 làn).
     - Xe buýt, đầu kéo sơ-mi rơ-moóc (trừ xi-téc), mô tô, ô tô chuyên dùng: **70 / 60 km/h**.
     - Ô tô kéo rơ-moóc, kéo xe khác, trộn bê tông/vữa, xi-téc: **60 / 50 km/h**.
2. **Thiếu quy định đường một chiều 1 làn vs từ 2 làn trở lên và cập nhật Thông tư 38/2024:**
   - Khoản 1 Điều 6: trong khu đông dân cư áp dụng **60 km/h** cho đường đôi hoặc đường 1 chiều ≥ 2 làn cơ giới; **50 km/h** cho đường 2 chiều hoặc đường 1 chiều 1 làn cơ giới.
   - Điều 7: xe gắn máy / xe máy chuyên dùng tối đa **40 km/h**.
   - Điều 8: xe 4 bánh gắn động cơ chở người **30 km/h**, chở hàng **50 km/h**.
   - Điều 9: cao tốc tối đa **120 km/h**, tối thiểu **60 km/h**.

## Nội dung dự thảo gửi lên trang Talk của OSM Wiki

Có thể dán nội dung dưới đây vào trang `Talk:OSM_tags_for_routing/Maxspeed` để cộng đồng OSM kiểm chứng và cập nhật mục `3.51 Vietnam`:

```mediawiki
== Outdated/reversed speeds in Section 3.51 Vietnam (Circular 38/2024/TT-BGTVT) ==

Starting January 1, 2025, Vietnam replaced Circular 31/2019/TT-BGTVT with '''Circular 38/2024/TT-BGTVT''' (issued Nov 15, 2024).

The current table in Section 3.51 Vietnam appears outdated and swaps speeds between light trucks and heavy trucks:
* Outside built-up areas (Article 6, Table 2):
** Passenger cars up to 28 seats (excl. bus) & trucks ≤ 3.5 t: '''90 km/h''' (dual carriageway / one-way ≥ 2 lanes) and '''80 km/h''' (two-way / one-way 1 lane).
** Passenger cars > 28 seats (excl. bus) & trucks > 3.5 t (excl. tankers): '''80 / 70 km/h'''.
** Buses, semi-tractor trailers (excl. tankers), motorcycles, special-purpose vehicles: '''70 / 60 km/h'''.
** Towing vehicles, concrete mixers, tankers: '''60 / 50 km/h'''.
* Inside built-up areas (Article 6, Table 1): '''60 km/h''' (dual / one-way ≥ 2 lanes) and '''50 km/h''' (two-way / one-way 1 lane).
* Motorways (Article 9): max '''120 km/h''', min '''60 km/h'''.
* Mopeds (xe gắn máy, Article 7): '''40 km/h'''.

Reference: Circular 38/2024/TT-BGTVT (15/11/2024).
```
