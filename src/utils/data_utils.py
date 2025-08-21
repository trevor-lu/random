import os
import logging
from datetime import datetime, timezone

import pandas as pd
from binance import HistoricalKlinesType

from config.constant import ROOT_PATH
from services.svc_binance import Binance

logger = logging.getLogger(__name__)

_DATA_PATH = f'{ROOT_PATH}/data/'
_BINANCE_CLIENT = Binance().create_client()

def compute_past_perf(df_bar, mid_col='close', unit='usd', name='return'):
    cols = ['datetime', mid_col]
    for c in cols:
        assert c in df_bar.columns
    df = df_bar[cols].set_index('datetime').sort_index().dropna()
    if unit == 'usd':
        ts = df[mid_col].diff() / df[mid_col].shift(1)
        ts = ts.fillna(0).rename(name)
    else:
        ts = df[mid_col].diff().rename(name)
    return ts

def snap_eod(ts, snap_time=pd.Timedelta('00:00:00'), snap_timezone='UTC'):
    # Localize the DataFrame index to UTC (if not already)
    ts = ts.tz_localize('UTC') if ts.index.tz is None else ts
    
    # Convert the index to the target timezone
    ts = ts.tz_convert(snap_timezone)
    
    # ffill and snap at wanted time
    ts = ts.reindex(ts.index.normalize().unique() + snap_time, method = 'ffill').dropna()
    return ts.tz_convert('UTC')

def filter_feed_by_start_end(ts, start_time, start_timezone, end_time, end_timezone, common_timezone='UTC'):
    if isinstance(ts, pd.Series):
        ts_dtt = pd.Series(ts.index)
        ts_mask = ts_dtt[within_start_end(ts_dtt,start_time, start_timezone, end_time, end_timezone, common_timezone)]
        return ts[ts_mask]
    
    elif isinstance(ts, pd.DataFrame):
        assert 'datetime' in ts.columns
        ts_dtt = ts['datetime']
        ts_mask = within_start_end(ts_dtt,start_time, start_timezone, end_time, end_timezone, common_timezone)
        return ts[ts_mask]
    else:
        raise NotImplementedError

def series_within_start_end(dtt, start_time, start_timezone, end_time, end_timezone, common_timezone='UTC'):
    assert dtt.dt.tz is not None
    ref_date = dtt.dt.normalize().dt.tz_localize(None)
    start_dt = ref_date + pd.Timedelta(start_time)
    start_dt = start_dt.dt.tz_localize(start_timezone).dt.tz_convert(common_timezone)
    
    end_dt = ref_date + pd.Timedelta(end_time)
    end_dt = end_dt.dt.tz_localize(end_timezone).dt.tz_convert(common_timezone)
    end_dt = end_dt.where(end_dt >= start_dt, end_dt + pd.Timedelta('1d'))
    return (start_dt <= dtt) & (dtt <= end_dt)

def dt_within_start_end(dtt, start_time, start_timezone, end_time, end_timezone, common_timezone='UTC'):
    dtt = pd.to_datetime(dtt)
    assert dtt.tz is not None
    ref_date = dtt.normalize().tz_localize(None)
    start_dt = ref_date + pd.Timedelta(start_time)
    start_dt = start_dt.tz_localize(start_timezone).tz_convert(common_timezone)
    
    end_dt = ref_date + pd.Timedelta(end_time)
    end_dt = end_dt.tz_localize(end_timezone).tz_convert(common_timezone)
    end_dt = end_dt + pd.Timedelta('1d') if end_dt < start_dt else end_dt
    return(start_dt <= dtt) and (dtt <= end_dt)


def within_start_end(dtt, start_time, start_timezone, end_time, end_timezone, common_timezone='UTC'):
    if isinstance(dtt, datetime):
        return dt_within_start_end(dtt, start_time, start_timezone, end_time, end_timezone, common_timezone)
    elif isinstance(dtt, pd.Series):
        return series_within_start_end(dtt, start_time, start_timezone, end_time, end_timezone, common_timezone)
    else:
        raise NotImplementedError

def generate_monthly_intervals(start_date: str, end_date: str, date_format: str = "%Y.%m.%d"):
    # Convert strings to datetime
    start = datetime.strptime(start_date, date_format)
    end = datetime.strptime(end_date, date_format)
    
    # Generate month start dates
    date_ranges = pd.date_range(start=start, end=end, freq='MS')
    
    # Create (start, end) tuples in string format
    intervals = [(d.strftime(date_format), (min(end, d + pd.DateOffset(months=1) - pd.Timedelta(days=1))).strftime(date_format))
                 for d in date_ranges if d <= end]
    return intervals

def bar_by_sym_basic(symbol, freq, start_date=None, end_date=None, limit=None, instrtype='SPOT'):
    start_date = start_date.strftime('%Y.%m.%d') if not (isinstance(start_date, str) or isinstance(start_date, int)) else start_date
    end_date = end_date.strftime('%Y.%m.%d') if not (isinstance(end_date, str) or isinstance(end_date, int)) else end_date

    # process so 
    end_date = (pd.to_datetime(end_date if isinstance(end_date, str) else str(end_date)) + pd.Timedelta('1d')).strftime('%Y.%m.%d')
    
    klines = _BINANCE_CLIENT.get_historical_klines(
        symbol, 
        freq, 
        start_str=start_date, end_str=end_date, limit=limit, 
        klines_type=HistoricalKlinesType[instrtype])
    # Convert the data into a pandas DataFrame
    columns = [
            'open_time', 'open', 'high', 'low', 'close', 'volume_base',
            'close_time', 'volume_quote', 'num_trade',
            'volume_buy_base', 'volume_buy_quote', 'ignore'
        ]
    df = pd.DataFrame(klines, columns=columns)
    # Convert timestamp to readable date format
    df['open_time'] = pd.to_datetime(df['open_time'], unit='ms', utc=True)
    df['close_time'] = pd.to_datetime(df['close_time'], unit='ms', utc=True)
    # this is to avoid forward looking
    df['datetime'] = df['open_time'] + pd.Timedelta(freq)
    # Convert numeric columns to float
    numeric_columns = ['open', 'high', 'low', 'close', 'volume_base', 'volume_quote', 'volume_buy_base', 'volume_buy_quote']
    df[numeric_columns] = df[numeric_columns].apply(pd.to_numeric, axis=1)
    df['symbol'] = symbol
    df['instrtype'] = instrtype
    cols = ['datetime', 'symbol', 'instrtype'] + [col for col in df.columns if not col in ['datetime', 'symbol', 'instrtype', 'ignore']]
    df = df[cols]
    if len(df) <= 0:
        return pd.DataFrame(columns=cols)
    # df.set_index('datetime', inplace=True)
    # Get rid of the last bar if it is not realtime bar
    if df['datetime'].iloc[-1] < datetime.now(timezone.utc) - pd.Timedelta('5min'):
        df = df.iloc[:-1]
    return df

def bar_by_sym_by_split_month(symbol, freq, start_date, end_date, instrtype='SPOT'):
    date_ranges = generate_monthly_intervals(start_date, end_date)
    list_df = []
    for (sd, ed) in date_ranges:
        logger.debug(f'Query data for {instrtype} {symbol} from {sd} to {ed}')
        list_df.append(bar_by_sym_basic(symbol, freq, start_date=sd, end_date=ed, instrtype=instrtype))
    df = pd.concat(list_df)
    return df

def bar_by_sym(symbol, freq, start_date, end_date, instrtype='SPOT', cache=False):
    """
    load the data by symbol, frequency, start date and end date.
    force to cache if cache is True
    """
    start_date = start_date.strftime('%Y.%m.%d') if not (isinstance(start_date, str) or isinstance(start_date, int)) else start_date
    end_date = end_date.strftime('%Y.%m.%d') if not (isinstance(end_date, str) or isinstance(end_date, int)) else end_date
    df = None
    if (pd.to_datetime(end_date) - pd.to_datetime(start_date)).days > 31:
        df = bar_by_sym_by_split_month(symbol, freq, start_date=start_date, end_date=end_date, instrtype=instrtype)
    else:
        df = bar_by_sym_basic(symbol, freq, start_date=start_date, end_date=end_date, instrtype=instrtype)
    if cache:
        save_to_parquet_by_date(df)
    return df

def save_to_parquet(df, base_path=_DATA_PATH):
    save_to_parquet_by_date(df, base_path)

def save_to_parquet_by_date(df, base_path=_DATA_PATH):
    df = df.set_index('datetime')
    # only can save data before today
    df = df[df.index < pd.to_datetime('now', utc=True).normalize()]
    for (symbol, instrtype, date), group in df.groupby(["symbol", "instrtype", df.index.tz_localize(None).to_period("D")]):
        # Construct the directory path
        dir_path = os.path.join(base_path, symbol, instrtype)
        os.makedirs(dir_path, exist_ok=True)  # Create directories if they don't exist
        
        # Define the Parquet file name
        file_name = f"{date.strftime('%Y-%m-%d')}.parquet"
        file_path = os.path.join(dir_path, file_name)
        
        # Save to Parquet
        group.reset_index().to_parquet(file_path, index=False)

def load_from_parquet(base_path=_DATA_PATH):
    """Load all Parquet files from structured directories back into a DataFrame."""
    all_dfs = []
    
    for root, _, files in os.walk(base_path):
        for file in files:
            if file.endswith(".parquet"):
                file_path = os.path.join(root, file)
                temp_df = pd.read_parquet(file_path)
                all_dfs.append(temp_df)
    
    return pd.concat(all_dfs, ignore_index=True) if all_dfs else pd.DataFrame()

def load_symbol_instrtype_from_parquet(symbol, instrtype='SPOT', base_path=_DATA_PATH):
    """Load Parquet files for a specific symbol."""
    all_dfs = []
    
    # Traverse through the directory to find files for the given symbol
    symbol_path = os.path.join(base_path, symbol, instrtype)
    if os.path.exists(symbol_path):
        for root, _, files in os.walk(symbol_path):
            for file in files:
                if file.endswith(".parquet"):
                    file_path = os.path.join(root, file)
                    temp_df = pd.read_parquet(file_path)
                    all_dfs.append(temp_df)
    # Return the concatenated DataFrame, or an empty DataFrame if no files were found
    return pd.concat(all_dfs, ignore_index=True) if all_dfs else pd.DataFrame()

def load_bar_by_sym(symbol, freq, start_date, end_date, instrtype='SPOT', cache=False):
    """
    Load bar data for a specific symbol and date range. and cache the data if not exist.
    Safe to use cache. Because it will not overwrite the existing date.

    freq is not supported yet...
    """
    # Load the data from Parquet files if there are data for the given symbol and date range
    date_range = pd.date_range(start=start_date, end=end_date, freq='D')
    dict_exist_in_cache = {}
    for date in date_range:
        wanted_file_name = f'{_DATA_PATH}/{symbol}/{instrtype}/{date.strftime("%Y-%m-%d")}.parquet'
        if os.path.exists(wanted_file_name):
            dict_exist_in_cache[date] = wanted_file_name
        else:
            dict_exist_in_cache[date] = None
    all_dfs = []
    all_exist_file = [v for v in dict_exist_in_cache.values() if v is not None]
    for file in all_exist_file:
        all_dfs.append(pd.read_parquet(file))
    # for all Non local existing data
    all_date_non_exist = [k.strftime('%Y.%m.%d') for k, v in dict_exist_in_cache.items() if v is None]
    # print(all_date_non_exist)
    for date in all_date_non_exist:
        logger.debug(f'Query data for {instrtype} {symbol} on {date}')
        df = bar_by_sym(symbol, freq, start_date=date, end_date=date, instrtype=instrtype, cache=cache)
        if len(df) > 0:
            # save_to_parquet_by_date(df)
            all_dfs.append(df)
    return pd.concat(all_dfs, ignore_index=True) if all_dfs else pd.DataFrame()