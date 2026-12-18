//! Bộ lọc khung giờ hoạt động của biển phụ theo múi giờ Việt Nam (UTC+7).
//! Hỗ trợ cú pháp OSM `opening_hours` phổ biến:
//! - `"24/7"`, chuỗi rỗng
//! - Khung giờ đơn hoặc nhiều khung (`"06:00-09:00; 16:00-19:30"`)
//! - Khung qua đêm (`"22:00-05:00"`)
//! - Tiền tố ngày trong tuần (`"Mo-Fr 06:30-08:00"`, `"Mo-Sa 06:00-20:00"`, `"Sa,Su 07:00-19:00"`)

const VN_OFFSET_MS: i64 = 7 * 3_600 * 1_000;
const DAY_NAMES: [&str; 7] = ["mo", "tu", "we", "th", "fr", "sa", "su"];

fn parse_day_name(tok: &str) -> Option<usize> {
    let norm = tok.trim().to_ascii_lowercase();
    DAY_NAMES.iter().position(|&d| d == norm)
}

fn parse_day_mask(day_spec: &str) -> Option<[bool; 7]> {
    let mut mask = [false; 7];
    let mut matched_any = false;
    for part in day_spec.split(',') {
        let p = part.trim();
        if p.is_empty() {
            continue;
        }
        if let Some((start_s, end_s)) = p.split_once('-') {
            let s = parse_day_name(start_s)?;
            let e = parse_day_name(end_s)?;
            if s <= e {
                for m in mask.iter_mut().take(e + 1).skip(s) {
                    *m = true;
                }
            } else {
                for m in mask.iter_mut().skip(s) {
                    *m = true;
                }
                for m in mask.iter_mut().take(e + 1) {
                    *m = true;
                }
            }
            matched_any = true;
        } else {
            let d = parse_day_name(p)?;
            mask[d] = true;
            matched_any = true;
        }
    }
    if matched_any {
        Some(mask)
    } else {
        None
    }
}

fn parse_hhmm(tok: &str) -> Option<u16> {
    let (h_s, m_s) = tok.trim().split_once(':')?;
    let h: u16 = h_s.parse().ok()?;
    let m: u16 = m_s.parse().ok()?;
    if h > 24 || m >= 60 || (h == 24 && m > 0) {
        return None;
    }
    Some(h * 60 + m)
}

fn parse_time_range(tok: &str) -> Option<(u16, u16)> {
    let (start_s, end_s) = tok.trim().split_once('-')?;
    let start = parse_hhmm(start_s)?;
    let end = parse_hhmm(end_s)?;
    Some((start, end))
}

fn time_in_range(minute_of_day: u16, start: u16, end: u16) -> bool {
    if start == end {
        return true;
    }
    if start < end {
        minute_of_day >= start && minute_of_day < end
    } else {
        // Khoảng qua đêm, ví dụ 22:00-05:00
        minute_of_day >= start || minute_of_day < end
    }
}

/// Kiểm tra nhãn khung giờ `spec` có đang hiệu lực tại thời điểm UTC `timestamp_ms` (quy đổi UTC+7) hay không.
/// Nếu chuỗi không parse được (OSM tag phức tạp hoặc lỗi chính tả), fail-open trả về `true` để giữ an toàn.
pub fn is_active_at_vn_time(spec: &str, timestamp_ms: i64) -> bool {
    let trimmed = spec.trim();
    if trimmed.is_empty() || trimmed.eq_ignore_ascii_case("24/7") {
        return true;
    }

    let local_ms = timestamp_ms.saturating_add(VN_OFFSET_MS);
    let total_secs = local_ms.div_euclid(1000);
    let secs_of_day = total_secs.rem_euclid(86_400);
    let minute_of_day = (secs_of_day / 60) as u16;
    let days_since_epoch = total_secs.div_euclid(86_400);
    // 1970-01-01 UTC là Thứ 5 -> index 3 với quy ước 0=Mo .. 6=Su
    let weekday = (days_since_epoch + 3).rem_euclid(7) as usize;

    let mut matched = false;
    for raw_rule in trimmed.split(';') {
        let rule = raw_rule.trim();
        if rule.is_empty() {
            continue;
        }
        if rule.eq_ignore_ascii_case("24/7") {
            return true;
        }

        // Tách thành tiền tố ngày (nếu có) và phần khung giờ
        let (day_mask, time_part) = if let Some(first_digit_idx) = rule.find(|c: char| c.is_ascii_digit()) {
            let prefix = rule[..first_digit_idx].trim();
            let rest = rule[first_digit_idx..].trim();
            if prefix.is_empty() {
                ([true; 7], rest)
            } else {
                match parse_day_mask(prefix) {
                    Some(mask) => (mask, rest),
                    None => return true, // fail-open với cú pháp lạ
                }
            }
        } else {
            // Chỉ ghi thứ trong tuần (ví dụ "Sa-Su")
            match parse_day_mask(rule) {
                Some(mask) => {
                    if mask[weekday] {
                        return true;
                    }
                    continue;
                }
                None => return true,
            }
        };

        if !day_mask[weekday] {
            continue;
        }

        for range_tok in time_part.split(',') {
            let r = range_tok.trim();
            if r.is_empty() {
                continue;
            }
            match parse_time_range(r) {
                Some((start, end)) => {
                    if time_in_range(minute_of_day, start, end) {
                        matched = true;
                        break;
                    }
                }
                None => return true, // fail-open khi không hiểu khung giờ
            }
        }
        if matched {
            break;
        }
    }

    matched
}

#[cfg(test)]
mod tests {
    use super::*;

    fn ts_vn(days_since_epoch_thu: i64, hour_vn: i64, minute_vn: i64) -> i64 {
        let utc_hour = hour_vn - 7;
        ((days_since_epoch_thu * 86_400) + utc_hour * 3_600 + minute_vn * 60) * 1000
    }

    #[test]
    fn test_peak_hours_and_overnight_windows() {
        // 1970-01-01 (day 0) = Thứ 5 (Thứ 5 = day index 3 -> weekday trong Mo..Su là 3)
        let thu_0730 = ts_vn(0, 7, 30);
        let thu_1200 = ts_vn(0, 12, 0);
        let thu_2330 = ts_vn(0, 23, 30);
        let thu_0430 = ts_vn(0, 4, 30);

        let peak = "06:00-09:00; 16:00-19:30";
        assert!(is_active_at_vn_time(peak, thu_0730));
        assert!(!is_active_at_vn_time(peak, thu_1200));

        let night = "22:00-05:00";
        assert!(is_active_at_vn_time(night, thu_2330));
        assert!(is_active_at_vn_time(night, thu_0430));
        assert!(!is_active_at_vn_time(night, thu_0730));
    }

    #[test]
    fn test_weekday_prefixes_and_fail_open() {
        // day 0 = Thu, day 1 = Fri, day 2 = Sat, day 3 = Sun
        let fri_0715 = ts_vn(1, 7, 15);
        let sun_0715 = ts_vn(3, 7, 15);

        assert!(is_active_at_vn_time("Mo-Fr 06:30-08:00", fri_0715));
        assert!(!is_active_at_vn_time("Mo-Fr 06:30-08:00", sun_0715));
        assert!(is_active_at_vn_time("Sa-Su 06:30-08:00", sun_0715));
        assert!(is_active_at_vn_time("24/7", sun_0715));
        // Fail-open cho nhãn phức tạp (ngày lễ âm lịch hoặc từ khóa chưa hỗ trợ)
        assert!(is_active_at_vn_time("PH off; sunrise-sunset", sun_0715));
    }
}
