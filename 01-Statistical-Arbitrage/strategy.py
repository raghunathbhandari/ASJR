"""ASJR Quant 01: exploratory intraday residual-convergence backtest.

Requires pandas and numpy. No broker connection or trade submission.
"""
from __future__ import annotations

import argparse
from pathlib import Path
from statistics import mean, pstdev

import numpy as np
import pandas as pd

TICKERS = ("AMAT", "GOOG", "INTC", "LRCX", "META", "MU", "NVDA", "PLTR", "SPY", "XOM")
SEMIS = ("AMAT", "INTC", "LRCX", "MU", "NVDA")
TECH = ("GOOG", "META", "PLTR")  # broad technology proxy, not same industry
TARGETS = tuple(t for t in TICKERS if t != "SPY")
# Known NYSE early closes for the supplied dataset, excluded entirely.
EARLY_CLOSES = {"2025-11-28", "2025-12-24"}
DATA_DIR = Path(__file__).resolve().parents[1] / "Backtesting/BacktestData/IBKR/MarketData/5m"


def signal(actual_return, factor_returns, fitted_weights, training_residuals, intercept=0.0, threshold=2.0):
    """Original V0.1 single-observation diagnostic."""
    if len(factor_returns) != len(fitted_weights) or not factor_returns:
        raise ValueError("Factor returns and fitted weights must match")
    if len(training_residuals) < 2:
        raise ValueError("Need at least two prior residuals")
    sd = pstdev(training_residuals)
    if not sd:
        return "WAIT", None
    expected = intercept + sum(r*w for r,w in zip(factor_returns,fitted_weights))
    z = (actual_return - expected - mean(training_residuals)) / sd
    return ("LONG_RESIDUAL_WATCH" if z < -threshold else "SHORT_RESIDUAL_WATCH" if z > threshold else "WAIT"), z


def read_data(data_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, list[str]]:
    """Require exactly aligned complete 78-bar normal sessions for every leg."""
    frames = {}
    for ticker in TICKERS:
        frame = pd.read_csv(data_dir / f"{ticker}_5m.csv", usecols=["Datetime", "Open", "Close"])
        frame.index = pd.to_datetime(frame.pop("Datetime"), utc=True).dt.tz_convert("America/New_York")
        if frame.index.has_duplicates or not frame.index.is_monotonic_increasing:
            raise ValueError(f"{ticker}: duplicate or unordered timestamps")
        if not np.isfinite(frame.to_numpy()).all() or (frame <= 0).any().any():
            raise ValueError(f"{ticker}: nonpositive or nonfinite prices")
        frames[ticker] = frame.between_time("09:30", "15:55", inclusive="both")
    opens = pd.concat({t: f.Open for t, f in frames.items()}, axis=1, join="inner")
    closes = pd.concat({t: f.Close for t, f in frames.items()}, axis=1, join="inner")
    expected = [f"{h:02d}:{m:02d}" for h in range(9, 16) for m in range(0, 60, 5)
                if h > 9 or m >= 30]
    valid = []
    for day, group in opens.groupby(opens.index.strftime("%Y-%m-%d")):
        if day not in EARLY_CLOSES and group.index.strftime("%H:%M").tolist() == expected:
            valid.append(day)
    mask = opens.index.strftime("%Y-%m-%d").isin(valid)
    return opens.loc[mask], closes.loc[mask], valid


def peers_for(ticker):
    group = SEMIS if ticker in SEMIS else TECH if ticker in TECH else ()
    return [t for t in group if t != ticker]


def weights_for(ticker, beta, direction):
    """Target + factor hedges; scale absolute gross exposure to one basket."""
    peers = peers_for(ticker)
    weights = {ticker: float(direction), "SPY": -direction * beta[0]}
    if peers:
        weights.update({t: -direction * beta[1] / len(peers) for t in peers})
    gross = sum(abs(v) for v in weights.values())
    return {t: v / gross for t, v in weights.items()}


def fit_and_test(opens, closes, days, *, train_fraction, z_threshold, hold_bars, cost_bps, notional):
    if not 0 < train_fraction < 1 or z_threshold <= 0 or hold_bars < 1 or cost_bps < 0 or notional <= 0:
        raise ValueError("Invalid research parameters")
    split = int(len(days) * train_fraction)
    if split < 2 or split == len(days):
        raise ValueError("Insufficient sessions for chronological split")
    train_days, test_days = days[:split], days[split:]
    date_index = closes.index.strftime("%Y-%m-%d")
    # Never use overnight returns. First close of each session has no signal.
    returns = closes.groupby(date_index).pct_change(fill_method=None)
    train = returns.loc[date_index.isin(train_days)].dropna()
    trades, models = [], []
    for ticker in TARGETS:
        peers = peers_for(ticker)
        factors = pd.DataFrame({"market": returns.SPY})
        if peers:
            factors["peers"] = returns[peers].mean(axis=1, skipna=False)
        x_train = factors.loc[train.index].to_numpy()
        y_train = train[ticker].to_numpy()
        design = np.column_stack((np.ones(len(x_train)), x_train))
        coeff, _, rank, _ = np.linalg.lstsq(design, y_train, rcond=None)
        if rank != design.shape[1]:
            raise ValueError(f"{ticker}: rank-deficient training model")
        residual = y_train - design @ coeff
        sd = float(residual.std(ddof=0))
        if sd <= 0:
            raise ValueError(f"{ticker}: zero training residual variance")
        mu = float(residual.mean())
        beta = coeff[1:]
        models.append({"ticker": ticker, "market_beta": float(beta[0]),
                       "peer_beta": float(beta[1]) if peers else None,
                       "train_residual_sd": sd, "train_observations": len(train)})
        # Fixed coefficients and z-scale from training only.
        z = (returns[ticker] - coeff[0] - factors.dot(beta) - mu) / sd
        for day in test_days:
            day_opens = opens.loc[date_index == day]
            z_day = z.loc[day_opens.index].to_numpy()
            i = 1
            while i + 1 + hold_bars < len(day_opens):
                value = z_day[i]
                if not np.isfinite(value) or abs(value) <= z_threshold:
                    i += 1
                    continue
                direction = 1 if value < 0 else -1
                entry, exit_ = i + 1, i + 1 + hold_bars
                weights = weights_for(ticker, beta, direction)
                symbols = list(weights)
                signed = np.array([weights[t] for t in symbols])
                entry_price = day_opens.iloc[entry][symbols].to_numpy()
                exit_price = day_opens.iloc[exit_][symbols].to_numpy()
                leg_return = exit_price / entry_price - 1
                gross = notional * float(signed @ leg_return)
                # Apply bps at both entry and exit to each leg's traded notional.
                turnover = notional * float(np.abs(signed).sum() + (np.abs(signed) * (1 + leg_return)).sum())
                costs = turnover * cost_bps / 10_000
                trades.append({"ticker": ticker, "signal": day_opens.index[i],
                               "entry": day_opens.index[entry], "exit": day_opens.index[exit_],
                               "direction": "LONG_TARGET" if direction == 1 else "SHORT_TARGET",
                               "z": float(value), "entry_target": float(entry_price[0]),
                               "exit_target": float(exit_price[0]), "gross": gross,
                               "cost": costs, "net": gross - costs})
                # The basket exits at the next bar's open. New signal only after
                # that bar has completed; never overlap baskets for one target.
                i = exit_
    return pd.DataFrame(trades), pd.DataFrame(models), train_days, test_days


def stats(trades, capital):
    if trades.empty:
        return (0, 0, 0.0, 0.0, 0.0, 0.0)
    count = len(trades)
    wins = int((trades.net > 0).sum())
    gross, net = float(trades.gross.sum()), float(trades.net.sum())
    return count, wins, wins / count * 100, gross, net, net / capital * 100


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--train-fraction", type=float, default=0.60)
    parser.add_argument("--z", type=float, default=2.0)
    parser.add_argument("--hold-bars", type=int, default=6)
    parser.add_argument("--cost-bps", type=float, default=5.0, help="per side, on all legs")
    parser.add_argument("--notional", type=float, default=1000.0, help="gross basket exposure")
    parser.add_argument("--trades-out", type=Path)
    args = parser.parse_args()
    opens, closes, days = read_data(args.data_dir)
    trades, models, train_days, test_days = fit_and_test(
        opens, closes, days, train_fraction=args.train_fraction, z_threshold=args.z,
        hold_bars=args.hold_bars, cost_bps=args.cost_bps, notional=args.notional)
    print(f"Aligned full sessions: {len(days)}; bars per ticker: {len(opens)}")
    print(f"Training: {train_days[0]} to {train_days[-1]} ({len(train_days)} sessions)")
    print(f"Holdout: {test_days[0]} to {test_days[-1]} ({len(test_days)} sessions)")
    print(f"z>{args.z:g} in absolute value; hold {args.hold_bars*5} min; cost {args.cost_bps:g} bps/side; gross ${args.notional:,.0f}/basket")
    print("| Ticker | Trades | Wins | Net win % | Gross P/L | Net P/L | Net % on allocation |")
    print("|---|---:|---:|---:|---:|---:|---:|")
    for ticker in (*TARGETS, "TOTAL"):
        sub = trades if ticker == "TOTAL" else trades.loc[trades.ticker == ticker] if not trades.empty else trades
        n, w, rate, gross, net, gain = stats(sub, args.notional * (len(TARGETS) if ticker == "TOTAL" else 1))
        print(f"| {ticker} | {n} | {w} | {rate:.2f}% | ${gross:,.2f} | ${net:,.2f} | {gain:+.2f}% |")
    if not trades.empty:
        daily = trades.groupby(trades.exit.dt.strftime("%Y-%m-%d")).net.sum().reindex(test_days, fill_value=0)
        equity = args.notional * len(TARGETS) + daily.cumsum()
        peak = np.maximum.accumulate(np.r_[args.notional * len(TARGETS), equity.to_numpy()])[1:]
        dd = float(np.max((peak-equity.to_numpy())/peak))*100
        print(f"Total assumed costs: ${trades.cost.sum():,.2f}; daily realised-equity drawdown: {dd:.2f}%")
        print(f"Gross-positive trades: {(trades.gross>0).sum()}/{len(trades)}; gross P/L per basket: ${trades.gross.mean():.4f}; net P/L per basket: ${trades.net.mean():.4f}")
        print("Direction counts:", trades.direction.value_counts().to_dict())
        if args.trades_out:
            trades.sort_values(["entry", "ticker"]).to_csv(args.trades_out, index=False)
    print("Training models:")
    print(models.to_string(index=False))


if __name__ == "__main__":
    main()
