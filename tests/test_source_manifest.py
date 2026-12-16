from scripts.build_source_manifest import summarize


def test_summarize_counts_keys_sum_and_dates(tmp_path):
    csv = tmp_path / "sales.csv"
    csv.write_text(
        "Store,Dept,Date,Weekly_Sales\n"
        "1,1,2010-02-05,100.10\n"
        "1,1,2010-02-05,50.00\n"  # duplicate key
        "1,2,2010-02-12,\n"  # null measure
        "2,1,2012-10-26,0.20\n"
        "2,2,2011-01-07,inf\n"  # divide-by-zero score, as in stockout_risk.csv
    )
    s = summarize(csv, ["Store", "Dept", "Date"], "Weekly_Sales", "Date")
    assert s["row_count"] == 5
    assert s["distinct_keys"] == 4
    assert s["measure_sum"] == 150.3
    assert s["measure_nulls"] == 1
    assert s["measure_infinite"] == 1
    assert (s["min_date"], s["max_date"]) == ("2010-02-05", "2012-10-26")
