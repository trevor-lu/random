import pandas as pd
import numpy as np
from numba import jit


def macrossover(ts, fast=10, slow=30, vol_lookback=None):
    """
    fast: float is the span of the fast moving average
    slow: float is the span of the slow moving average
    vol_lookback: float is the lookback period for the volatility calculation, default is 5 time the slow moving average
    """
    if vol_lookback is None:
        vol_lookback = 5 * slow
    ts_fast = ts.ewm(span=fast, min_periods=1).mean()
    ts_slow = ts.ewm(span=slow, min_periods=1).mean()
    diff = ts_fast - ts_slow
    vol = diff.ewm(span=vol_lookback, min_periods=1).std()
    return diff / vol

def macrossover_t(ts, fast, slow, vol_lookback=None):
    """
    fast: float is the span in seconds of the fast moving average
    slow: float is the span in seconds of the slow moving average
    vol_lookback: float is the lookback period in seconds for the volatility calculation, default is 5 time the slow moving average
    """
    if vol_lookback is None:
        vol_lookback = 5 * slow
    ts_fast = ewma_t(ts, fast, burnin_t=vol_lookback)
    ts_slow = ewma_t(ts, slow, burnin_t=vol_lookback)
    diff = ts_fast - ts_slow
    vol = ewmvol_t(diff, vol_lookback, burnin_t=vol_lookback / 2)
    return diff / vol

def ewma_t(ts, span, burnin_t=0, burnin_s=0, overnight=7200.0):
    ewma_values = ewma_core(ts.values, np.array(ts.index, dtype=float)/1e9, span=float(span), overnight=float(overnight), burnin_t=float(burnin_t), burnin_s=int(burnin_s), is_cumulative=False)
    return pd.Series(ewma_values, index=ts.index)

def ewmvol_t(ts, span, burnin_t=0, burnin_s=0, overnight=7200.0):
    ewma_val = ewma_t(ts, span, burnin_t, burnin_s, overnight)
    return (span / (span - 1.0)) * (ts - ewma_val).pow(2).ewm(span=span, min_periods=1).mean().pow(0.5)

@jit(nopython=True)
def ewma_core(x, t, span, overnight, burnin_t, burnin_s, is_cumulative):
    """
    Computes the exponentially weighted moving average (EWMA) of a time series with adjustments for overnight gaps and burn-in periods.
    Parameters:
    x (np.ndarray): Input array containing the time series data.
    t (np.ndarray): Array containing the time indices corresponding to the data points in `x`.
    span (float): The span parameter for the EWMA, which controls the decay rate.
    overnight (float): The maximum time gap considered as overnight.
    burnin_t (float): The burn-in period in terms of time, after which the initial values are set to NaN.
    burnin_s (int): The burn-in period in terms of the number of samples, after which the initial values are set to NaN.
    is_cumulative (bool): If True, the EWMA is computed cumulatively; otherwise, it is computed with a fixed window.
    Returns:
    np.ndarray: The adjusted array with the EWMA values, with initial values set to NaN based on the burn-in periods.
    """

    hl = np.log(0.5) / np.log( (span - 1.0) / (span + 1.0) )
    res_adj = np.empty_like(x)

    first_index_valid = 0
    for i in range(x.size):
        if np.isnan(x[i]):
            res_adj[i] = np.nan
            first_index_valid += 1
        else:
            break

    if first_index_valid == x.size:
        return x
    
    sum_weights = 1.0
    sum_x = x[first_index_valid]
    last_index_not_nan = first_index_valid

    for i in range(last_index_not_nan + 1, x.size):
        if not np.isnan(x[i]):
            dt = min(overnight, t[i] - t[last_index_not_nan])
            decay = np.exp(np.log(0.5) * dt / hl)
            # avg = decay * res_adj[last_index_not_nan] + x[i]
            sum_x = decay * sum_x + x[i]
            if not is_cumulative:
                sum_weights = decay * sum_weights + 1.0
            res_adj[i] = sum_x / sum_weights
            last_index_not_nan = i
        else:
            res_adj[i] = np.nan
    n_set_to_nan = 0
    for i in range(first_index_valid, x.size):
        if (n_set_to_nan > burnin_s) and (t[i] - t[first_index_valid] > burnin_t):
            break
        if not np.isnan(x[i]):
            res_adj[i] = np.nan
            n_set_to_nan += 1
    return res_adj

def buffer(ts, threshold):
    bufferized = buffer_core(ts.values, threshold)
    return pd.Series(bufferized, index=ts.index)

@jit(nopython=True)
def buffer_core(x, threshold):
    """
    x: a numpy array
    threshold: float of buffer size
    """
    x_actual = np.empty(x.size)

    first_index_valid = 0
    for i in range(x.size):
        if np.isnan(x[i]):
            x_actual[i] = np.nan
            first_index_valid = first_index_valid + 1
        else:
            break
    if first_index_valid == x.size:
        return x
    x_actual[first_index_valid] = x[first_index_valid]
    last_index_not_nan = first_index_valid
    for i in range(last_index_not_nan+1, x.size):
        if not np.isnan(x[i]):
            mismatch = x[i] - x_actual[last_index_not_nan]
            if np.abs(mismatch) <= threshold:
                x_actual[i] = x_actual[last_index_not_nan]
            else:
                x_actual[i] = x[i] - np.sign(mismatch) * threshold
            last_index_not_nan = i
        else:
            x_actual[i] = np.nan
    return x_actual
    
