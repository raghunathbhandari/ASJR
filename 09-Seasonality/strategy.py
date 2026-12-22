"""ASJR Quant: Seasonality. Research-only synthetic starter; no orders."""

from datetime import date
from statistics import mean

def week_of_month(session_date):
    return (session_date.day - 1) // 7 + 1

def summarize(samples):
    groups = {}
    for session_date, realized_return in samples:
        groups.setdefault(week_of_month(session_date), []).append(realized_return)
    return {week: {"count": len(values), "mean": mean(values), "positive_rate": sum(v > 0 for v in values)/len(values)}
            for week, values in sorted(groups.items())}

if __name__ == "__main__":
    result = summarize([(date(2026, 1, 5), 0.01), (date(2026, 1, 6), -0.002), (date(2026, 1, 22), -0.01)])
    assert result[1]["count"] == 2 and result[4]["positive_rate"] == 0
    print("Synthetic example:", result)
