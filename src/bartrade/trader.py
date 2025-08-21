import pandas as pd
import numpy as np

from services.svc_binance import Binance
from utils.data_utils import load_bar_by_sym
from binance.enums import *

class Trader:
    def __init__(self, strategy):
        self.strategy = strategy
        
        self._account_type = 'MARGIN'

        self._client = Binance() if self.is_live else None
        self.init()


    @property
    def is_live(self):
        return self.strategy.is_live
     
    def init(self):
        self.position = pd.DataFrame(columns=['datetime', 'asset', 'position', 'free', 'locked'])

        self.trades = pd.DataFrame(columns=['datetime', 'asset', 'price', 'quantity', 'commission', 'trade_id'])

    def get_last_position(self):
        if self.is_live:
            self.position = self._client.get_current_position_from_binance(self._account_type)
            return self.position.groupby(['asset']).last().reset_index()
        else:
            return self.position.groupby(['asset']).last().reset_index()
            
    def get_position_by_asset(self, asset):
        all_position = self.get_last_position().set_index('asset')
        return all_position['position'].to_dict().get(asset, 0.0)
    
    def send_order(self, symbol, quantity, order_type, price=None):
        if order_type == 'LIMIT':
            assert price is not None, 'Provide price if the order_type is LIMIT order'
        

        assert 'USDT' in symbol, 'Currently only support USDT based product'

        if abs(quantity) < 1e-6:
            return 0
        

        order = {}

        if self.is_live:
            # TODO: lots of details to do
            side = SIDE_BUY if quantity > 0 else SIDE_SELL
            # order = self._client.create_order(symbol=symbol, side=side, type=order_type, timeInForce=TIME_IN_FORCE_FOK, quantity=quantity, price=price)

            # update the positoin and trades dataframe
        
        else: # backtest, always fill

            today = self.strategy.now.strftime('%Y-%m-%d')
            today_bar = load_bar_by_sym(symbol, '1m', today, today, cache=False)
            last_price_ts = today_bar.set_index('datetime')['close'][:self.strategy.now]
            last_price = last_price_ts[last_price_ts.last_valid_index()]

            # 10 bps assumption
            commission = quantity * last_price * 1e-3
            order = {
                'symbol': symbol,
                'transactTime': self.strategy.now,
                'orderId': 0,
                'fills': [
                    {
                        'price': last_price,
                        'qty': quantity,
                        'commission': commission,
                        'commisionAsset': 'USDT',
                        'tradeId': int(pd.to_datetime(self.strategy.now).timestamp())
                    }]
                }
            
        # append to trades
        for trade in order.get('fills', []):
            symbol = order['symbol']
            # only support USDT for now
            asset = symbol.split('USDT')[0]
            
            this_trade = pd.DataFrame([[order['transactTime'], asset, trade['price'], trade['qty'], trade['commission'], trade['tradeId']]], columns=self.trades.columns)
            self.trades = pd.concat([self.trades, this_trade])

            cur_pos = self.get_position_by_asset(asset) + trade['qty']


            if self.is_live:
                update_pos = self.get_last_position()
            else:
                update_pos = pd.DataFrame([[order['transactTime'], asset, cur_pos, cur_pos, 0]], columns=self.position.columns)
            self.position = pd.concat([self.position, update_pos])

        print('Current Position')
        print(self.position)
        return order





if __name__ == '__main__':
    tmp = Trader(name='hehe', running_mode='backtest')
    import ipdb
    ipdb.set_trace()