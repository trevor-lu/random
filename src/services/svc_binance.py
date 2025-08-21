import yaml
import pandas as pd
from binance.client import Client

from config.constant import ROOT_PATH

ACCOUNT_PATH = f'{ROOT_PATH}/account.yaml'

class Binance:
    def __init__(self):
        self.config = None
        with open(ACCOUNT_PATH, 'r') as file:
            self.config = yaml.safe_load(file)
        self._client = self._create_client()

    def _create_client(self):
        # self.__init__()
        assert 'binance' in self.config, f'Provide valid binance api in {ACCOUNT_PATH}' 
        return Client(self.config['binance']['api_key'], self.config['binance']['api_secret'])
    
    def create_client(self):
        return self._client

    def get_current_position_from_binance(self, account_type):
        if account_type == 'MARGIN':
            df = pd.DataFrame(self._client.get_margin_account()['userAssets'])
            df['position'] = df['netAsset']
            numeric_columns = ['free', 'position', 'locked']
            df[numeric_columns] = df[numeric_columns].apply(pd.to_numeric, axis=1)
        elif account_type == 'SPOT':
            df = pd.DataFrame(self._client.get_account()['balances'])
            numeric_columns = ['free', 'locked']
            df['position'] = df['free'] + df['locked']
        else:
            raise NotImplementedError
        
        df['datetime'] = pd.to_datetime('now', utc=True)
        df = df[['datetime', 'asset', 'position', 'free', 'locked']]
        return df[df['position'] != 0]

    def create_margin_order(self, **kwargs):
        return self._client.create_margin_order(**kwargs)

    def create_order(self, **kwargs):
        return self._client.create_order(**kwargs)
    
if __name__ == '__main__':
    client = Binance().create_client()