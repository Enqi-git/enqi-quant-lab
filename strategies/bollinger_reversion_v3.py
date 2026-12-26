"""策略: bollinger_reversion_v3 | 说明: v3: added EMA200 trend filter (close > EMA200 for long), fixed 2% SL (-2) & 5% TP (5), RSI>=70 normal exit, strict previous-bar only calculation with numpy. No talib."""

import numpy as np

def generate_signals(bars, params):
    """
    Bollinger Reversion v3
    - EMA200 trend filter (only long when close > EMA200)
    - Bollinger Bands mean reversion
    - Volume and RSI confirmation
    - Fixed 2% stop loss (-2), 5% take profit (5)
    - All signals based on previous bar (shift-1 logic)
    - Returns list of same length: 1=buy, -1=normal exit, -2=stop loss, 5=take profit, 0=hold/no signal
    """
    close = np.array([float(bar['close']) for bar in bars])
    high = np.array([float(bar['high']) for bar in bars])
    low = np.array([float(bar['low']) for bar in bars])
    volume = np.array([float(bar['volume']) for bar in bars])
    n = len(bars)
    
    # Default params
    bb_length = params.get('bb_length', 20)
    bb_mult = params.get('bb_mult', 2.0)
    vol_window = params.get('vol_window', 20)
    vol_mult = params.get('vol_mult', 1.5)
    rsi_length = params.get('rsi_length', 14)
    rsi_lower = params.get('rsi_lower', 30)
    ema_length = 200  # fixed for trend filter
    
    signals = [0] * n
    entry_price = None
    
    # Pre-calculate indicators (using previous data only)
    ema = np.zeros(n)
    bb_mid = np.zeros(n)
    bb_lower = np.zeros(n)
    vol_ma = np.zeros(n)
    rsi = np.zeros(n)
    
    for i in range(1, n):
        # EMA200 (simple recursive)
        if i == 1:
            ema[i] = close[i-1]
        else:
            ema[i] = ema[i-1] * (ema_length-1)/(ema_length+1) + close[i-1] * 2/(ema_length+1)
        
        # Bollinger (using data up to i-1)
        if i >= bb_length:
            prices = close[i-bb_length:i]
            bb_mid[i] = np.mean(prices)
            std = np.std(prices, ddof=0)
            bb_lower[i] = bb_mid[i] - bb_mult * std
        
        # Volume MA
        if i >= vol_window:
            vol_ma[i] = np.mean(volume[i-vol_window:i])
        
        # RSI (using data up to i-1)
        if i >= rsi_length + 1:
            gains = np.maximum(close[i-rsi_length:i] - close[i-rsi_length-1:i-1], 0)
            losses = np.maximum(close[i-rsi_length-1:i-1] - close[i-rsi_length:i], 0)
            avg_gain = np.mean(gains)
            avg_loss = np.mean(losses)
            rs = avg_gain / avg_loss if avg_loss != 0 else 0
            rsi[i] = 100 - 100 / (1 + rs) if rs != 0 else 100
    
    # Signal generation (signal at i uses data up to i-1, executed at i)
    for i in range(1, n):
        if entry_price is not None:
            # Check stop loss / take profit at open of current bar
            op = float(bars[i]['open'])
            stop_price = entry_price * 0.98
            target_price = entry_price * 1.05
            if op <= stop_price:
                signals[i] = -2
                entry_price = None
                continue
            elif op >= target_price:
                signals[i] = 5
                entry_price = None
                continue
            elif low[i] <= stop_price:
                signals[i] = -2
                entry_price = None
                continue
            elif high[i] >= target_price:
                signals[i] = 5
                entry_price = None
                continue
            else:
                # Normal exit condition (RSI overbought)
                if i > 0 and rsi[i] >= 70:
                    signals[i] = -1
                    entry_price = None
                continue  # hold
        
        # Entry condition (use previous bar data)
        if (i > 0 and 
            close[i-1] > ema[i-1] and  # trend filter
            i >= bb_length and close[i-1] < bb_lower[i-1] and  # below lower band
            volume[i-1] > vol_ma[i-1] * vol_mult and  # volume confirm
            rsi[i-1] <= rsi_lower):  # RSI oversold
            signals[i] = 1
            entry_price = float(bars[i]['open'])  # assume entry at next open, but record for SL/TP
    
    return signals
