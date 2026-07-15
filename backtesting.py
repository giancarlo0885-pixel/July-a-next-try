from __future__ import annotations
import pandas as pd
from engine import analyze_market

def run_backtest(symbol: str, history: pd.DataFrame, starting_cash=10.0) -> dict:
    if history.empty or len(history)<120:
        return {"error":"Not enough data"}
    cash=starting_cash; qty=0.0; trades=0
    curve=[]
    for i in range(60,len(history)):
        window=history.iloc[:i+1]
        signal=analyze_market(symbol,window,0.0)
        price=float(window["Close"].iloc[-1])
        if signal and signal.action=="BUY" and qty==0:
            qty=cash/price; cash=0; trades+=1
        elif signal and signal.action=="SELL" and qty>0:
            cash=qty*price; qty=0; trades+=1
        curve.append(cash+qty*price)
    final=curve[-1] if curve else starting_cash
    return {"symbol":symbol,"starting_cash":starting_cash,"ending_equity":final,
            "return_pct":(final/starting_cash-1)*100,"trades":trades,"equity_curve":curve}
