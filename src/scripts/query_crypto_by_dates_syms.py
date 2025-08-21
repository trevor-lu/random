import argparse
from datetime import datetime
import pandas as pd
from utils.data_utils import load_bar_by_sym

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--symbols",
        nargs="+",  # Accepts one or more values
        default=["BTCUSDT", "ETHUSDT"],
        help="List of symbols (e.g. --symbols BTCUSDT BNBUSDT DOGEUSDT ETHUSDT SOLUSDT)")
    
    parser.add_argument("--instrtypes", nargs="+", default=["SPOT"], help="List of symbols (e.g. --insrtypes FUTURES SPOT)")
    parser.add_argument("--freq", default='1m')
    parser.add_argument("--start_date",  default='2025.01.01')
    parser.add_argument("--end_date", default='2025.01.08')
    
    args = parser.parse_args()


    symbols = args.symbols
    instrtypes = args.instrtypes
    start_date = args.start_date
    end_date = args.end_date
    freq = args.freq
    

    list_df = []
    for instrtype in instrtypes:
        for symbol in symbols:
            print(f"[{datetime.now()}] Query {symbol} - {instrtype}, from {start_date} to {end_date} at {freq}")
            df = load_bar_by_sym(symbol, freq, start_date, end_date, instrtype=instrtype, cache=True)
            list_df.append(df)
    
    res = pd.concat(list_df).sort_values('datetime')
    print("Query finish with tail results")
    print(res.tail().set_index('datetime'))