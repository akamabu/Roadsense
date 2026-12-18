#!/usr/bin/env python3
"""
So sánh độ phủ tốc độ giới hạn (`speed_limits`) trong Overture Maps Transportation GeoParquet
với báo cáo OSM Việt Nam (`osm-completeness/reports/summary.csv`).
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import duckdb

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OSM_SUMMARY = REPO_ROOT / "data-pipeline" / "osm-completeness" / "reports" / "summary.csv"


def analyze_overture_parquet(
    parquet_glob: str,
    osm_summary_csv: Optional[Path] = DEFAULT_OSM_SUMMARY,
) -> Dict[str, Any]:
    """
    Đọc GeoParquet Overture Transportation (`class`, `speed_limits`, optional `bbox`) bằng DuckDB,
    lọc phạm vi Việt Nam nếu có cột `bbox`, và thống kê độ phủ `speed_limits` theo từng loại đường.
    """
    con = duckdb.connect(database=":memory:")
    escaped_path = parquet_glob.replace("'", "''")
    cols_info = con.execute(f"DESCRIBE SELECT * FROM read_parquet('{escaped_path}')").fetchall()
    col_names = {row[0] for row in cols_info}

    if "class" not in col_names:
        raise ValueError("Tệp GeoParquet thiếu cột 'class' của Overture Transportation")

    bbox_filter = ""
    if "bbox" in col_names:
        bbox_filter = (
            "WHERE bbox.xmin >= 102.0 AND bbox.xmax <= 118.0 "
            "AND bbox.ymin >= 8.0 AND bbox.ymax <= 24.0"
        )

    if "speed_limits" in col_names:
        has_speed_expr = (
            "CASE WHEN speed_limits IS NOT NULL AND length(CAST(speed_limits AS VARCHAR)) > 2 "
            "AND CAST(speed_limits AS VARCHAR) <> '[]' THEN 1 ELSE 0 END"
        )
    else:
        has_speed_expr = "0"

    query = f"""
        SELECT
            class AS road_class,
            COUNT(*) AS total_segments,
            SUM({has_speed_expr}) AS with_speed_limit
        FROM read_parquet('{escaped_path}')
        {bbox_filter}
        GROUP BY class
        ORDER BY class ASC
    """
    rows = con.execute(query).fetchall()
    con.close()

    osm_by_highway: Dict[str, float] = {}
    if osm_summary_csv is not None and osm_summary_csv.is_file():
        with open(osm_summary_csv, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                group = row.get("road_group", "")
                pct = row.get("maxspeed_pct")
                if group and pct is not None:
                    try:
                        osm_by_highway[group] = float(pct)
                    except ValueError:
                        pass

    classes: List[Dict[str, Any]] = []
    total_all = 0
    total_with_speed = 0
    for r_cls, total_seg, with_spd in rows:
        total_seg_i = int(total_seg)
        with_spd_i = int(with_spd or 0)
        total_all += total_seg_i
        total_with_speed += with_spd_i
        pct = round((with_spd_i * 100.0 / total_seg_i) if total_seg_i > 0 else 0.0, 2)
        classes.append(
            {
                "road_class": str(r_cls),
                "total_segments": total_seg_i,
                "with_speed_limit": with_spd_i,
                "overture_speed_pct": pct,
                "osm_group_maxspeed_pct": osm_by_highway.get(str(r_cls)),
            }
        )

    return {
        "source": "Overture Maps Transportation (ODbL 1.0)",
        "parquet_glob": parquet_glob,
        "total_segments": total_all,
        "with_speed_limit": total_with_speed,
        "overall_overture_speed_pct": round((total_with_speed * 100.0 / total_all) if total_all > 0 else 0.0, 2),
        "classes": classes,
    }


def render_markdown_report(summary: Dict[str, Any]) -> str:
    lines = [
        "# Đối chiếu tốc độ giới hạn Overture Maps vs OpenStreetMap (Việt Nam)",
        "",
        f"- Nguồn: `{summary['parquet_glob']}`",
        f"- Tổng đoạn đường: **{summary['total_segments']}**, có `speed_limits`: **{summary['with_speed_limit']}** (**{summary['overall_overture_speed_pct']}%**)",
        "",
        "| Loại đường (`class`) | Tổng đoạn | Có `speed_limits` | Overture % | OSM group % |",
        "|---|---:|---:|---:|---:|",
    ]
    for item in summary["classes"]:
        osm_str = f"{item['osm_group_maxspeed_pct']}%" if item["osm_group_maxspeed_pct"] is not None else "-"
        lines.append(
            f"| `{item['road_class']}` | {item['total_segments']} | {item['with_speed_limit']} | {item['overture_speed_pct']}% | {osm_str} |"
        )
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="So sánh độ phủ tốc độ Overture Transportation với OSM")
    parser.add_argument("--parquet", required=True, help="Đường dẫn tệp/glob GeoParquet Overture Transportation")
    parser.add_argument("--osm-summary", type=Path, default=DEFAULT_OSM_SUMMARY)
    parser.add_argument("--out-json", type=Path, default=Path("overture-comparison.json"))
    parser.add_argument("--out-md", type=Path, default=Path("overture-comparison.md"))
    args = parser.parse_args()

    summary = analyze_overture_parquet(args.parquet, args.osm_summary)
    args.out_json.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.out_md.write_text(render_markdown_report(summary), encoding="utf-8")
    print(f"Đã ghi {args.out_json} và {args.out_md} ({summary['total_segments']} đoạn)")


if __name__ == "__main__":
    main()
