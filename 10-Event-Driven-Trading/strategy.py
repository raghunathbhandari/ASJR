"""ASJR Quant: Event-Driven Trading. Research-only synthetic starter; no orders."""

def signal(news_rating, fresh, monthly_return, location, reaction="unknown"):
    if news_rating not in {"positive", "neutral", "negative"} or location not in {"base", "bottom", "breakout", "middle", "top"} or reaction not in {"buying", "selling", "absorption", "unknown"}:
        raise ValueError("Invalid news, location or reaction label")
    if news_rating == "positive" and location == "top" and monthly_return >= 0.25:
        return "DISTRIBUTION_FLAG"
    if fresh and news_rating == "positive" and location in {"base", "bottom", "breakout"} and monthly_return < 0.25 and reaction != "selling":
        return "LONG_WATCH"
    if news_rating == "negative" and location == "top" and reaction == "selling":
        return "SHORT_WATCH"
    return "WAIT"

if __name__ == "__main__":
    assert signal("positive", True, 0.33, "top", "selling") == "DISTRIBUTION_FLAG"
    result = signal("positive", True, 0.03, "base", "buying")
    assert result == "LONG_WATCH"
    print("Synthetic example:", result)
