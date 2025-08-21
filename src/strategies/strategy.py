import os

import logging
import pandas as pd
from bartrade.strategy import Strategy

from assets.asset import Outright
from utils.data_utils import load_bar_by_sym

from ipdb import set_trace as tt

STRATEGY_PATH = os.path.dirname(os.path.realpath(__file__))

class ExampleStrategy(Strategy):
    def __init__(self, running_mode: str):
        super().__init__(strategy_path=STRATEGY_PATH, running_mode=running_mode)
        self._strategy_name = 'example_strategy'

if __name__ == '__main__':
    strategy = ExampleStrategy(running_mode='backtest')
    strategy.start_live()
    # strategy._asset_by_name['BTC'].get_last_price(dt=pd.to_datetime('2025-02-16 02:00:00', utc=True))

    strategy._trader.send_order('BTCUSDT', 1, 'MARKET')
    tt()

