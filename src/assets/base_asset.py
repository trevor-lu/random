import pandas as pd
import numpy as np
from utils.data_utils import snap_eod
from utils.basic_utils import merge_dicts

VOL_LOOKBACK = 50
FAST_VOL_LOOKBACK = 20
SLOW_VOL_LOOKBACK = VOL_LOOKBACK
CORRELATION_LOOKBACK = 180

class AssetIntraday:
    def __init__(self, adjs_intraday=None, config=None):
        self.name = None if config is None else config.get('name', None)
        self.adjs_intraday = adjs_intraday
        self.config = config if config is not None else {}

        self._mkts = self._compute_mkts()
        self._mkts_calendar = self._compute_mkts_calendar()
        self._asset_calendar = self._compute_asset_calendar()
        self._mkts_adj = self._compute_mkts_adj()
        self._mkts_position = self._compute_mkts_position()
        self._asset_cum_pnl = self._compute_asset_cum_pnl()
        self._asset_cum_pnl_intraday = self._compute_asset_cum_pnl_intraday()
        self._volatility = self._compute_asset_volatility()

    def get_mkts_adj(self):
        return self._mkts_adj
        
    def get_volatility(self):
        return self._volatility
    
    def get_mkts_position(self):
        return self._mkts_position

    def get_mkts(self):
        return self._mkts
    
    def get_asset_calendar(self):
        return self._asset_calendar
    
    def get_asset_cum_pnl(self):
        return self._asset_cum_pnl
    
    def _compute_mkts_adj(self):
        pass

    def _compute_mkts_position(self):
        pass 
        
    def _compute_volatility(self):
        raise NotImplementedError

    def _compute_asset_cum_pnl_intraday(self):
        mkts_pnl = {}
        for mkt in self._mkts:
            position = self._mkts_position[mkt]
            adj = self.adjs_intraday[mkt]
            mkts_pnl[mkt] = position.shift(2) * adj.reindex(self._mkts_calendar[mkt], method='ffill').diff()
        return pd.DataFrame(mkts_pnl).sum(axis=1).cumsum().rename('asset_cum_pnl_intraday')

    def _compute_asset_cum_pnl(self):
        intraday_pnl = self._compute_asset_cum_pnl_intraday()
        return snap_eod(intraday_pnl, snap_time=pd.Timedelta('23:59:59'), snap_timezone='UTC').rename('asset_cum_pnl')

    def _compute_mkts_calendar(self):
        return {mkt: self.adjs_intraday[mkt].index for mkt in self._mkts}
        
    def _compute_mkts(self):
        return list(self.adjs_intraday.keys())

    def _compute_asset_volatility(self):
        pass

    def _compute_asset_calendar(self):
        pass
 
    def _compute_asset_volatility(self):
        burns_in = FAST_VOL_LOOKBACK
        daily_pnl = self._asset_cum_pnl.diff()
        df_vol = pd.DataFrame(
            {'vol_fast': daily_pnl.ewm(span=FAST_VOL_LOOKBACK, min_periods=int(FAST_VOL_LOOKBACK // 2)).std().shift(1),
             'vol_slow': daily_pnl.ewm(span=SLOW_VOL_LOOKBACK, min_periods=int(SLOW_VOL_LOOKBACK // 2)).std().shift(1),
            })
        vol = df_vol.max(axis=1)

        vol.loc[vol<=0] = np.nan
        vol = vol.iloc[burns_in:].ffill()
        # drop the first rows with NaNs in vol
        vol = vol.loc[vol.first_valid_index():]
        return vol
    

class OutrightIntraday(AssetIntraday):
    def __init__(self, adjs_intraday, config=None):
        assert len(adjs_intraday) == 1
        super().__init__(adjs_intraday, config)
        self.name = list(adjs_intraday.keys())[0]

    def _compute_mkts_position(self):
        return {mkt: pd.Series(1.0, self._mkts_calendar[mkt]) for mkt in self._mkts} 

    def _compute_asset_calendar(self):
        return self._mkts_calendar[self._mkts[0]]

    def _compute_mkts_adj(self):
        return self.adjs_intraday
    # def _compute_asset_cum_pnl(self):
    #     return list(self.adjs_daily.values())[0]
        
        
class BasketVolWeightedIntraday(AssetIntraday):
    def __init__(self, assets, weights, is_asynchroneous=False):
        assert len(assets) == len(weights)
        self.assets = assets
        self.weights = weights
        self.name = '_'.join([asset.name for asset in assets])
        self.adjs_intraday = merge_dicts([asset.adjs_intraday for asset in assets])
        self.config = merge_dicts([asset.config for asset in assets])
        self._is_asynchroneous = is_asynchroneous

        self._mkts = self._compute_mkts()
        self._mkts_calendar = self._compute_mkts_calendar()
        self._mkts_adj = self._compute_mkts_adj()
        self._mkts_position = self._compute_mkts_position()
        self._asset_calendar = self._compute_asset_calendar()
        self._asset_cum_pnl = self._compute_asset_cum_pnl()
        self._asset_cum_pnl_intraday = self._compute_asset_cum_pnl_intraday()
        self._volatility = self._compute_asset_volatility()

    def _compute_asset_calendar(self):
        # take the union of the markets calendars if self._is_asynchroneous is True, else take the intersection
        if self._is_asynchroneous:
            basket_calendar = self.assets[0].get_asset_calendar()
            for asset in self.assets[1:]:
                basket_calendar = basket_calendar.union(asset.get_asset_calendar())
        else:
            basket_calendar = self.assets[0].get_asset_calendar()
            for asset in self.assets[1:]:
                basket_calendar = basket_calendar.intersection(asset.get_asset_calendar())    
        return basket_calendar.sort_values()

    def _compute_mkts(self):
        mkts = []
        for asset in self.assets:
            for mkt in asset.get_mkts():
                mkts.append(mkt)
        return list(set(mkts))
    
    def _compute_mkts_adj(self):
        return merge_dicts([asset.get_mkts_adj() for asset in self.assets])
    
    def _compute_mkts_position(self):
        basket_mkts_position = {}
        for weight, asset in zip(self.weights, self.assets):
            asset_position = weight / asset.get_volatility()
            asset_mkt_position = asset.get_mkts_position()
            for mkt, pos in asset_mkt_position.items():
                if mkt not in basket_mkts_position:
                    basket_mkts_position[mkt] = asset_position.reindex(self._mkts_calendar[mkt], method='ffill') * pos
                else:
                    basket_mkts_position[mkt] += asset_position.reindex(self._mkts_calendar[mkt], method='ffill') * pos
        return basket_mkts_position
