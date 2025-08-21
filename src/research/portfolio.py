from multiprocessing import Pool

import pandas as pd

from utils.basic_utils import merge_dicts
from utils.data_utils import snap_eod
from utils.numeric_utils import compute_drawdown, compute_max_drawdown, compute_sharpe, compute_holding_period, compute_positive_position_ratio


class PortfolioIntraday:
    def __init__(self, assets:dict, signals:dict, weights=None, lag:int=2, name=None, multiplier=1.0, 
                 start_date=pd.to_datetime('2000.01.01', utc=True), end_date=pd.to_datetime('today', utc=True), in_sample='INSAMPLE'):
        
        self.start_date = start_date
        self.end_date = end_date
        self.assets = self._filter_assets_by_signals(assets, signals)
        self.signals = self._compute_aligned_signals(signals)
        self.weights = weights if weights is not None else {asset_name: 1.0 for asset_name in assets.keys()}
        self.lag = lag
        self.name = name if name is not None else '_'.join([asset.name for asset in self.assets.values()])
        self.in_sample = in_sample
        self.multiplier = multiplier

        self._mkts_adj = self._compute_mkts_adj()
        self._assets_position = self._compute_assets_position_from_signals(self.signals)
        self._assets_eod_pnl = self._compute_assets_eod_pnl_from_assets_position(self._assets_position, lag=self.lag)
        self._mkts_position = self._compute_mkts_position_from_assets_position(self._assets_position)
        self._mkts_eod_pnl = self._compute_eod_pnl_by_mkts_from_mkts_position(self._mkts_position, lag=self.lag)
        self._portfolio_eod_pnl = self._compute_portfolio_eod_pnl(lag=self.lag)
    
    def _compute_aligned_signals(self, signals):
        aligned_signals = {}
        for asset_name, signal in signals.items():
            asset = self.assets[asset_name]
            sig = signal.reindex(asset.get_asset_calendar(), method='ffill')
            aligned_signals[asset_name] = sig[sig.first_valid_index():]
        return aligned_signals

    def _filter_assets_by_signals(self, assets, signals):
        # only keep assets that have signals
        return {asset_name: asset for asset_name, asset in assets.items() if asset_name in signals}
    
    def _compute_mkts_adj(self):
        return merge_dicts([asset.get_mkts_adj() for _, asset in self.assets.items()])
    
    def _compute_assets_position_from_signals(self, signals):
        assets_position = {}
        for asset_name, signal in signals.items():
            asset = self.assets[asset_name]
            asset_calendar = asset.get_asset_calendar()
            sig_reindex = signal.reindex(asset_calendar, method='ffill')
            pos = self.weights[asset_name] * sig_reindex / asset.get_volatility().reindex(sig_reindex.index, method='ffill')
            assets_position[asset_name] = pos[pos.first_valid_index():].ffill().dropna() * self.multiplier
        return assets_position
    
    def _compute_pnl_by_mkts_from_mkts_position(self, mkts_position, lag=2):
        mkts_pnl = {}
        for mkt, mkt_pos in mkts_position.items():
            mkt_return_1bar = self._mkts_adj[mkt].reindex(mkt_pos.index, method='ffill').diff()
            mkts_pnl[mkt] = (mkt_pos.shift(lag) * mkt_return_1bar).fillna(0.0).rename(mkt)
        return mkts_pnl
    
    def _compute_eod_pnl_by_mkts_from_mkts_position(self, mkts_position, lag=2):
        mkts_pnl = self._compute_pnl_by_mkts_from_mkts_position(mkts_position, lag=lag)
        return {mkt: snap_eod(mkt_pnl.cumsum(), snap_time=pd.Timedelta('23:59:59'), snap_timezone='UTC').diff().fillna(0.0) for mkt, mkt_pnl in mkts_pnl.items()}

    def _compute_mkts_position_from_assets_position(self, assets_position):
        mkts_position = {}
        for asset_name, position in assets_position.items():
            asset = self.assets[asset_name]
            asset_calendar = asset.get_asset_calendar()
            for mkt, mkt_pos in asset.get_mkts_position().items():
                if mkt not in mkts_position:
                    mkts_position[mkt] = pd.Series(0.0, index=asset_calendar)
                mkts_position[mkt] += position.reindex(mkt_pos.index, method='ffill') * mkt_pos
            mkts_position[mkt] = mkts_position[mkt][mkts_position[mkt].first_valid_index():].ffill().dropna()
        return mkts_position

    def _compute_assets_pnl_from_assets_position(self, assets_position, lag=2):
        pnl_by_assets = {}
        for asset_name, asset_pos in assets_position.items():
            mkt_pos = self._compute_mkts_position_from_assets_position({asset_name: asset_pos})
            pnl_by_mkts = self._compute_pnl_by_mkts_from_mkts_position(mkts_position=mkt_pos, lag=lag)
            pnl_by_assets[asset_name] = pd.DataFrame(pnl_by_mkts).sum(axis=1).rename(asset_name)
        return pnl_by_assets
    
    def _compute_assets_eod_pnl_from_assets_position(self, assets_position, lag=2):
        assets_pnl = self._compute_assets_pnl_from_assets_position(assets_position, lag)
        return {asset_name: snap_eod(asset_pnl.cumsum(), snap_time=pd.Timedelta('23:59:59'), snap_timezone='UTC').diff().fillna(0.0) for asset_name, asset_pnl in assets_pnl.items()}

    def _compute_portfolio_pnl(self, lag=2):
        assets_pnl = self._compute_assets_pnl_from_assets_position(self._assets_position, lag)
        return pd.DataFrame(assets_pnl).sum(axis=1).rename('portfolio')

    def _compute_portfolio_eod_pnl(self, lag=2):
        intraday_cum_pnl = self._compute_portfolio_pnl(lag).cumsum()
        daily_cum_pnl = snap_eod(intraday_cum_pnl, snap_time=pd.Timedelta('23:59:59'), snap_timezone='UTC').rename('portfolio')
        return daily_cum_pnl.diff().fillna(0.0)
    
    def _compute_lag_sharpe(self, signals, lag, lag_type='signal'):
        portfolio_pnl = None
        if lag_type == 'signal':
            lagged_signals = {asset: sig.shift(lag) for asset, sig in signals.items()}
            assets_position = self._compute_assets_position_from_signals(lagged_signals)
            assets_pnl = self._compute_assets_eod_pnl_from_assets_position(assets_position=assets_position, lag=self.lag)
            portfolio_pnl = pd.DataFrame(assets_pnl).sum(axis=1)
        elif lag_type == 'position':
            assets_position = self._compute_assets_position_from_signals(signals)
            assets_pnl = self._compute_assets_eod_pnl_from_assets_position(assets_position=assets_position, lag=lag+self.lag)
            portfolio_pnl = pd.DataFrame(assets_pnl).sum(axis=1)
        else:
            raise ValueError('Invalid lag type, choose between: [signal, position]')
        return compute_sharpe(portfolio_pnl)
        
    def _compute_lead_lag_sharpe(self, signals, lag_type='signal'):
        global _compute_lag_sharpe_wrapper
        
        def _compute_lag_sharpe_wrapper(args):
            signals, lag, lag_type = args
            return lag, self._compute_lag_sharpe(signals, lag, lag_type)

        USE_MULTIPROCESSING = False
        if USE_MULTIPROCESSING:
            with Pool() as pool:
                lag_sharpe = dict(pool.map(_compute_lag_sharpe_wrapper, [(signals, lag, lag_type) for lag in range(-5, 60)]))
        else:
            lag_sharpe = {lag: self._compute_lag_sharpe(signals, lag, lag_type) for lag in range(-5, 60)}
        return lag_sharpe

    def _compute_portfolio_metrics(self, start_date=None, end_date=None):
        
        start_date = pd.to_datetime('1990.01.01', utc=True) if start_date is None else pd.to_datetime(start_date, utc=True)
        end_date = pd.to_datetime('2100.01.01', utc=True) if end_date is None else pd.to_datetime(end_date, utc=True)

        portfolio_pnl = self._portfolio_eod_pnl[start_date:end_date]
        # Sharpe Ratio
        raw_sharpe = compute_sharpe(portfolio_pnl)
        max_drawdown = compute_max_drawdown(portfolio_pnl)
        mkt_holding_period = compute_holding_period({mkt: pos[start_date:end_date] for mkt, pos in self._mkts_position.items()})
        signal_holding_period = compute_holding_period({asset: sig[start_date:end_date] for asset, sig in self.signals.items()})
        asset_holding_period = compute_holding_period({asset: pos[start_date:end_date] for asset, pos in self._assets_position.items()})
        positive_position_ratio = compute_positive_position_ratio({asset: pos[start_date:end_date] for asset, pos in self._assets_position.items()})

    

        metrics = {
            'raw_sharpe': raw_sharpe,
            'max_drawdown': max_drawdown,
            'signal_holding_period': signal_holding_period,
            'mkt_holding_period': mkt_holding_period,
            'asset_holding_period': asset_holding_period, 
            'positive_position_ratio': positive_position_ratio}
        return metrics


