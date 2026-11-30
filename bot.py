import ccxt
import pandas as pd
import json
import os
from datetime import datetime

# --- 1. LOAD MEMORY ---
# If state.json exists, read it. If not,  create default memory.
if os.path.exists('state.json'):
    with open('state.json', 'r') as f:
        state = json.load(f)
else:
    state = {
        "cash_balance": 100.0,
        "coin_balance": 0.0,
        "in_position": False,
        "entry_price": 0.0,
        "last_closed_candle_ts": None
    }

cash_balance = state['cash_balance']
coin_balance = state['coin_balance']
in_position = state['in_position']
entry_price = state['entry_price']
last_closed_candle_ts = state['last_closed_candle_ts']

# --- 2. FETCH LIVE DATA ---
exchange = ccxt.coinbase()
symbol = 'BTC/USD'
timeframe = '1h'

print(f"⏰ Waking up at {datetime.now().strftime('%H:%M:%S')}...")
bars = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=250)
df = pd.DataFrame(bars, columns=['Timestamp','Open','High','Low','Close','Volume'])
df['Timestamp'] = pd.to_datetime(df['Timestamp'], unit='ms')

# Calculate Indicators (Hybrid Strategy)
w = 20
df['SMA_20'] = df['Close'].rolling(w).mean()
df['StdDev'] = df['Close'].rolling(w).std()
df['Lower_Band'] = df['SMA_20'] - (df['StdDev'] * 2)
delta = df['Close'].diff()
gain = (delta.where(delta > 0, 0)).ewm(alpha=1/14, min_periods=14).mean()
loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/14, min_periods=14).mean()
df['RSI'] = 100 - (100 / (1 + gain/loss))
df['EMA_200'] = df['Close'].ewm(span=200, adjust=False).mean()

# Get the last CLOSED candle
closed = df.iloc[-2]
o, h, l, c = closed['Open'], closed['High'], closed['Low'], closed['Close']
rsi, lb, ema = closed['RSI'], closed['Lower_Band'], closed['EMA_200']
sma = closed['SMA_20']
closed_ts = str(closed['Timestamp'])

print(f"📊 Price: ${c:.0f} | RSI: {rsi:.1f} | Lower Band: ${lb:.0f} | EMA200: ${ema:.0f}")

# --- 3. EXECUTE LOGIC ---
trade_happened = False
fee_rate = 0.001
position_size = 0.25

if in_position:
    hit_tp = h >= sma
    sl_price = lb * (1 - 0.03)
    hit_sl = l <= sl_price
    
    # If both hit, assume the one closer to the open happened first
    if hit_tp and hit_sl:
        hit_tp, hit_sl = (h - o) < (o - l), (h - o) >= (o - l)
        
    if hit_tp:
        gross = coin_balance * sma
        cash_balance += gross - gross*fee_rate
        coin_balance = 0.0; in_position = False
        print(f"   ✅ TAKE PROFIT at ${sma:.2f}")
        trade_happened = True
    elif hit_sl:
        gross = coin_balance * sl_price
        cash_balance += gross - gross*fee_rate
        coin_balance = 0.0; in_position = False
        print(f"   🛑 STOP LOSS at ${sl_price:.2f}")
        trade_happened = True

elif (l <= lb) and (rsi < 30) and (c > ema):
    spend = cash_balance * position_size
    fee = spend * fee_rate
    coin_balance += (spend - fee) / c
    cash_balance -= spend
    in_position = True
    entry_price = c
    print(f"   🟦 BUY TRIGGERED at ${c:.2f}")
    trade_happened = True

# --- 4. SAVE MEMORY ---
# Only update if a trade happened OR if it's a brand new candle
if trade_happened or last_closed_candle_ts != closed_ts:
    state['cash_balance'] = cash_balance
    state['coin_balance'] = coin_balance
    state['in_position'] = in_position
    state['entry_price'] = entry_price
    state['last_closed_candle_ts'] = closed_ts
    
    with open('state.json', 'w') as f:
        json.dump(state, f, indent=2)
    print("💾 Memory saved to state.json.")
else:
    print("💤 No new candle closed yet. Going back to sleep.")

portfolio = cash_balance + coin_balance * c
print(f"💰 Current Portfolio Value: ${portfolio:.2f}")
