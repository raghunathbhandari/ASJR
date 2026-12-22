"""ASJR Quant: Market Making. Research-only synthetic starter; no orders."""

def quote(bid, ask, inventory=0, inventory_limit=100, skew_per_share=0.001):
    if not 0 < bid < ask or inventory_limit <= 0 or skew_per_share < 0:
        raise ValueError("Invalid market or inventory settings")
    if abs(inventory) >= inventory_limit:
        return None
    shift = inventory * skew_per_share
    proposed = (bid - shift, ask - shift)
    if proposed[0] <= 0 or proposed[0] >= ask or proposed[1] <= bid:
        return None
    return proposed

if __name__ == "__main__":
    result = quote(99.95, 100.05, inventory=10)
    assert result[0] < 99.95 and result[1] < 100.05
    assert quote(99.95, 100.05, inventory=100) is None
    print("Synthetic example; unrounded research quotes:", result)
