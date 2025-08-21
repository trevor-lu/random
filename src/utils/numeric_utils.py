import numpy as np
import pandas as pd
from numba import jit

def compute_sharpe(ts_pnl):
    return np.sqrt(252) / np.sqrt(5) * ts_pnl.rolling(5).sum().mean() / ts_pnl.rolling(5).sum().std()

# def compute_sharpe(ts_pnl):
#     return np.sqrt(252) * ts_pnl.mean() / ts_pnl.sum().std()

def compute_sortino(ts_pnl):
    return np.sqrt(252) * ts_pnl.mean() / ts_pnl[ts_pnl < 0].std()

def compute_calmar(ts_pnl):
    return ts_pnl.mean() / compute_max_drawdown(ts_pnl)

def compute_drawdown(ts_pnl):
    ts_pnl_cum = ts_pnl.cumsum()
    return (ts_pnl_cum - ts_pnl_cum.cummax())
            
def compute_max_drawdown(ts_pnl):
    return compute_drawdown(ts_pnl).min()

def compute_holding_period(mkts_position: dict):
    # Compute the average holding period of the market positions

    # first compute the average absolute position by date, market
    # then compute the total trade size by date, market
    # finally compute the average holding period by market
    mean_avg_pos = {mkt: mkt_pos.abs().mean() for mkt, mkt_pos in mkts_position.items()}
    mean_trades = {mkt: mkt_pos.diff().abs().mean() for mkt, mkt_pos in mkts_position.items()}
    hour_tvr_by_mkts = {mkt: 60 * mean_trades[mkt] / mean_avg_pos[mkt] for mkt in mkts_position}
    
    avg_trading_hours = 0
    for mkt, mkt_pos in mkts_position.items():
        trading_datetime_group = pd.DataFrame(mkt_pos.index).reset_index().groupby(mkt_pos.index.date)
        trading_period_seconds = (trading_datetime_group.max() - trading_datetime_group.min())['datetime'].mean().seconds
        avg_trading_hours += trading_period_seconds
    avg_trading_hours_per_day = avg_trading_hours / 3600 / len(mkts_position)
    
    mean_daily_tvr = avg_trading_hours_per_day * np.mean(list(hour_tvr_by_mkts.values()))
    mean_holding_days = 2.0 / mean_daily_tvr
    return mean_holding_days

def compute_positive_position_ratio(mkts_position):
    """
    average positive position ratio
    """
    mkts_posi_pos_ratio = []
    for _, mkt_pos in mkts_position.items():
        posi_sum_pos = mkt_pos[mkt_pos>0].sum()
        posi_sum_pos = posi_sum_pos if not np.isnan(posi_sum_pos) else 0.0
        total_sum_pos = abs(mkt_pos).sum()
        posi_pos_ratio = posi_sum_pos / total_sum_pos
        mkts_posi_pos_ratio.append(posi_pos_ratio)
    return np.mean(mkts_posi_pos_ratio)
