import pandas as pd
import numpy as np
import logging

from utils.data_utils import load_bar_by_sym, filter_feed_by_start_end, snap_eod

VOL_LOOKBACK = 50

class Asset:
    def __init__(self, name=None, config=None):
        self.name = name if name is not None else config['name']
        self.config = config
        
    def get_hist_bar(self, start_date, end_date):
        pass

    def get_live_bar(self, now, lookback=pd.Timedelta(days=1)):
        pass

    def _compute_asset_cum_pnl(self):
        raise NotImplementedError
    

class Outright(Asset):
    def __init__(self, name, config=None):
        super().__init__(name, config)
        self._hist_data = pd.DataFrame()
        self._live_data = pd.DataFrame()

        self._last_valid_ts = pd.to_datetime('2000-01-01', utc=True)
        self._last_valid_ts = pd.to_datetime('2000-01-01', utc=True)

        self.trade_start_time = self.config['trading_time']['start_time']
        self.trade_end_time = self.config['trading_time']['end_time']
        self.feed_start_time = self.config['feed_time']['start_time']
        self.feed_end_time = self.config['feed_time']['end_time']
        self.feed_start_tz = self.config['feed_time']['start_timezone']
        self.feed_end_tz = self.config['feed_time']['end_timezone']

        self._cost_in_bp = self.config.get('cost_in_bp', 0.0)
        self._volatility = None
        self._hist_close = None
        self._close = None

        # self.load_data(start_date='2020-01-01', end_date='2021-01-01')
        # filter_df = filter_feed_by_start_end(self._hist_data, self.feed_start_time, self.feed_start_tz, self.feed_end_time, self.feed_end_tz)
        # import ipdb
        # ipdb.set_trace()


    def load_data(self, start_date, end_date, vol_lookback=VOL_LOOKBACK):
        self.load_raw_hist_bar(start_date, end_date, freq='1m')
        self._volatility = self._compute_asset_volatility(start_date, end_date, vol_lookback)
        return
    
    @property
    def volatility(self):
        assert self._volatility is not None, "Please initialize the asset by asset.load_data"
        return self._volatility
    
    def _compute_asset_volatility(self, start_date, end_date, vol_lookback):
        ts = self.get_hist_ts_by_field(start_date, end_date, field='close')
        daily_close = snap_eod(ts=ts, snap_time=pd.Timedelta(self.feed_end_time), snap_timezone=self.feed_end_tz)
        daily_ret = daily_close.pct_change()
        vol = daily_ret.ewm(span=vol_lookback, min_periods=vol_lookback // 2).std().shift(1)
        vol.loc[vol<=0] = np.nan
        vol = vol.iloc[vol_lookback // 2:].ffill()
        # drop the first rows with NaNs in vol
        vol = vol.loc[vol.first_valid_index():]
        return vol

    def load_raw_hist_bar(self, start_date, end_date, freq='1m'):
        if (self._hist_data is not None) and (len(self._hist_data) > 0) and (self._hist_data['datetime'].iloc[-1] >= pd.to_datetime(end_date, utc=True) - pd.Timedelta('2d')):
            return self._hist_data

        if self._hist_data is not None and len(self._hist_data) > 0:
            start_date = max(self._hist_data['datetime'].iloc[0], pd.to_datetime(start_date, utc=True))
            start_date = start_date.strftime("%Y-%m-%d")

        assert 'symbol' in self.config, 'SYMBOL is required in the config to load data'
        assert 'instrtype' in self.config, 'INSTRTYPE is required in the config to load data'
        # print(f'{self.name} {start_date}, {end_date}')
        self._hist_data = load_bar_by_sym(self.config['symbol'], freq, start_date, end_date, instrtype=self.config['instrtype'], cache=False)

        self._hist_data = filter_feed_by_start_end(self._hist_data, self.feed_start_time, self.feed_start_tz, self.feed_end_time, self.feed_end_tz)
        self._last_valid_ts = self._hist_data['datetime'].iloc[-1]
        self._last_hist_ts = self._last_valid_ts
        return self._hist_data

    def load_raw_live_bar(self, now, lookback=pd.Timedelta(days=1), freq='1m'):
        assert 'symbol' in self.config, 'SYMBOL is required in the config to load data'
        assert 'instrtype' in self.config, 'INSTRTYPE is required in the config to load data'
        
        start_date = (now - lookback).strftime('%Y-%m-%d')
        end_date = now.strftime('%Y-%m-%d')

        if self._last_valid_ts is None:
            self.load_raw_hist_bar(start_date=start_date, end_date=end_date, freq=freq)
        # if need to reload the data
        if self._last_valid_ts < now - pd.Timedelta(freq):
            self._live_data = load_bar_by_sym(self.config['symbol'], freq, start_date, end_date, instrtype=self.config['instrtype'], cache=False)

            self._live_data = filter_feed_by_start_end(self._live_data, self.feed_start_time, self.feed_start_tz, self.feed_end_time, self.feed_end_tz)
            if len(self._live_data) >= 0:
                self._last_valid_ts = self._live_data['datetime'].iloc[-1]
        return self._live_data
    
    def get_hist_ts_by_field(self, start_date, end_date, freq='1m', field='close'):
        if len(self._hist_data) <= 0:
            self.load_raw_hist_bar(start_date, end_date, freq)
        assert field in self._hist_data.columns, f'{field} not in the data'
        
        ts = self._hist_data.set_index('datetime')[field]
        return ts
    
    def get_live_ts_by_field(self, now, lookback=pd.Timedelta(days=1), freq='1m', field='close'):
        self.load_raw_live_bar(now, lookback, freq)
        if len(self._live_data) <= 0:
            return pd.Series()
        assert field in self._live_data.columns, f'{field} not in the data'
        ts = self._live_data.set_index('datetime')[field]
        return ts
    
    def get_full_ts_by_field(self, now, field='close'):
        assert len(self._hist_data) >= 0, 'Please initialize the Outirhgt'
        hist_ts = self._hist_data.set_index('datetime')[field]

        if now <= self._last_hist_ts:
            return hist_ts[:now]
        
        live_ts = self.get_live_ts_by_field(now, field=field)
        live_ts = live_ts[self._last_hist_ts+pd.Timedelta('1s'):]
        return pd.concat([hist_ts, live_ts])[:now]
    
    def get_last_price(self, dt):
        full_ts = self.get_full_ts_by_field(dt, field='close').dropna()
        return full_ts.index[-1], full_ts.values[-1]
        

 