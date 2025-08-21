import os
import yaml
from typing import Literal
import pandas as pd
import logging

from bartrade.trader import Trader

from assets.asset import Outright

VOL_LOOKBACK = 100

class Strategy:
    def __init__(self, strategy_path, running_mode: Literal['backtest','live']):
        self._running_mode = running_mode
        
        self._strategy_path = strategy_path
        self._strategy_config = self.load_strategy_config()

        self._strategy_name = self._strategy_config.get('name', 'MyStrategy')
        self._timezone = self.strategy_config.get('timezone', 'UTC')
        self._asset_by_name = {}

        self._vol_lookback = self._strategy_config.get('vol_lookback', VOL_LOOKBACK)

        self._trader = Trader(self)
        self._step_time = pd.Timedelta('00:01:00')

        self.last_update_time = pd.to_datetime('2000-01-01', utc=True)

        # a flag to do it once
        self.done_it_once = False 


        self.eod_report = pd.DataFrame(columns=['datetime', 'asset', 'position', 'buy_quantity', 'buy_cost', 'sell_quantity', 'sell_cost', 'bod_pnl', 'trade_pnl'])
        self.trade_report = pd.DataFrame(columns=['datetime', 'asset', 'price', 'quantity', 'cost_usd'])

        if not self.is_live:
            self.init_backtest()
        

    @property
    def name(self):
        return self._strategy_name
    
    @property
    def is_live(self):
        return self._running_mode == 'live'

    @property
    def now(self):
        if self.is_live:
            return pd.to_datetime('now', utc=True)
        else:
            return self._backtest_now
            

    @property
    def strategy_config(self):
        return self._strategy_config

    def init_backtest(self):
        self._bt_start = self.strategy_config.get('start_date', '2020-01-01')
        self._bt_end = self.strategy_config.get('end_date', pd.to_datetime('now').strftime('%Y-%m-%d'))
        self._backtest_now = pd.to_datetime(self._bt_start, utc=True)

    def load_strategy_config(self):
        config_path = f'{self._strategy_path}/config/strategy.yaml'
        # check if the file exists
        assert os.path.exists(config_path), f'Provide valid strategy config in {config_path}'
        with open(config_path, 'r') as file:
            self._strategy_config = yaml.safe_load(file)
        return self._strategy_config

    def start_live(self):
        # start the live trading
        # load all the data for instruments
        self.cancel_open_orders()
        self.build_asset(rebuild=self.is_live)
        self.load_history_data()
        
        # rolling related: SKIP for now
        self.load_rolling_schedule()
        self.load_adj_factors()

        # if the instruments has carry: # SKIP for now
        self.compute_carry()
        
        self.update_position()
        self.do_it_all_start_live()

        self.done_it_once = False

    def on_step(self):
        current_time = self.now
        if current_time >= self.last_update_time + self._step_time:
            self.last_update_time = current_time
            # check feed

            # do trading house keeping
            if not self.done_it_once:
                self.do_it_all_once()
            self.do_it_all_step()

    def stop_live(self):
        self.do_it_all_stop_live()
        # save to persist file?
        # clear memory
        self.append_report(self)

    def append_report(self):
        pass

    def update_position(self):
        self._position = self._trader.get_last_position()

    def fill_alpha_to_asset(self):
        pass

    def do_it_all_start_live(self):
        """
        To be overrode
        """
        pass

    def do_it_all_once(self):
        pass

    def do_it_all_step(self):
        pass

    def do_it_all_stop_live(self):
        pass

    def live_run(self):
        pass

    def backtest_run(self):
        pass

    def cancel_open_orders(self):
        pass

    def load_history_data(self):
        pass

    def load_rolling_schedule(self):
        pass

    def load_adj_factors(self):
        pass

    def compute_carry(self):
        pass

    def build_asset(self, rebuild=False):
        for asset_cfg in self._strategy_config['instrument']:
            if (not asset_cfg['name'] in self._asset_by_name) or rebuild:
                self._asset_by_name[asset_cfg['name']] = Outright(name=asset_cfg['name'], config=asset_cfg)  

    def load_history_data(self):
        """
        Load data for physical asset (asset with instrtype)
        including price and volatility
        """
        if self._running_mode == 'backtest':
            load_start_date = pd.to_datetime(self._strategy_config['start_date']) - pd.Timedelta(days=self._vol_lookback)
            load_start_date = load_start_date.strftime('%Y-%m-%d')
            load_end_date = self._strategy_config['end_date']
        elif self._running_mode == 'live':
            load_start_date = self.now - pd.Timedelta(days=self._vol_lookback)
            load_start_date = load_start_date.strftime('%Y-%m-%d')
            load_end_date = self.now.strftime('%Y-%m-%d')
        else:
            raise ValueError('Invalid running mode')
        
        inst_config = self._strategy_config['instrument']
        physical_name_to_load = [asset['name'] for asset in inst_config if asset.get('instrtype', None) is not None]

        for asset_name in physical_name_to_load:
            self._asset_by_name[asset_name].load_data(start_date=load_start_date, end_date=load_end_date, vol_lookback=self._vol_lookback)
            try:
                logging.info(f'Loading data for {asset_name} from {load_start_date} to {load_end_date}')
                self._asset_by_name[asset_name].load_data(start_date=load_start_date, end_date=load_end_date, vol_lookback=self._vol_lookback)
            except:
                logging.error(f'Error loading data for {asset_name} from {load_start_date} to {load_end_date}')