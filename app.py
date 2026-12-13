import asyncio, os, time
from datetime import datetime, timezone
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import httpx

app=FastAPI(title="Fractal Crypto Scanner")
ROOT=os.path.dirname(os.path.abspath(__file__))
app.mount("/static",StaticFiles(directory=ROOT),name="static")
BASES={
 "Binance":"https://api.binance.com",
 "BinanceF":"https://fapi.binance.com",
 "OKX":"https://www.okx.com",
 "Bybit":"https://api.bybit.com",
 "Kraken":"https://api.kraken.com",
 "Coinbase":"https://api.exchange.coinbase.com"
}
TF={
 "Binance":{"1W":"1w","1D":"1d","4H":"4h","1H":"1h","15m":"15m"},
 "OKX":{"1W":"1W","1D":"1D","4H":"4H","1H":"1H","15m":"15m"},
 "Bybit":{"1W":"W","1D":"D","4H":"240","1H":"60","15m":"15"},
 "Kraken":{"1W":"1w","1D":"1d","4H":"240","1H":"60","15m":"15"},
 "Coinbase":{"1W":"成","1D":"ONE_DAY","4H":"FOUR_HOUR","1H":"ONE_HOUR","15m":"FIFTEEN_MINUTE"}
}
async def get(c,url,params=None):
 r=await c.get(url,params=params,timeout=12);r.raise_for_status();return r.json()
def signal(candles):
 # candles oldest first, each [open_time, open, high, low, close, volume]
 if len(candles)<3:return None
 # latest candle must be closed; callers filter current candle
 prev,cur=candles[-2],candles[-1]
 ph,pl=float(prev[2]),float(prev[3]); hi,lo,cl=float(cur[2]),float(cur[3]),float(cur[4])
 if lo<pl and cl>pl:return ("bullish",pl,cl)
 if hi>ph and cl<ph:return ("bearish",ph,cl)
 return None
def chart_url(exchange,symbol,market):
 if exchange=="Binance":return "https://www.tradingview.com/chart/?symbol="+("BINANCE:"+symbol if market=="spot" else "BINANCE:"+symbol+".P")
 if exchange=="OKX":return "https://www.tradingview.com/chart/?symbol=OKX:"+symbol.replace("-","")
 if exchange=="Bybit":return "https://www.tradingview.com/chart/?symbol=BYBIT:"+symbol.replace("-","")
 return "https://www.tradingview.com/chart/?symbol="+symbol
async def binance(c,market,tf):
 perp=market=="perp";base=BASES["BinanceF"] if perp else BASES["Binance"]
 info=await get(c,base+"/fapi/v1/exchangeInfo" if perp else base+"/api/v3/exchangeInfo")
 syms=[s["symbol"] for s in info["symbols"] if s.get("status")=="TRADING" and s.get("quoteAsset")=="USDT" and (s.get("contractType")=="PERPETUAL" if perp else s.get("isSpotTradingAllowed",False))]
 tick=await get(c,base+"/fapi/v1/ticker/24hr" if perp else base+"/api/v3/ticker/24hr")
 vols={x["symbol"]:float(x.get("quoteVolume",0)) for x in tick}
 async def one(s):
  try:
   data=await get(c,base+("/fapi/v1/klines" if perp else "/api/v3/klines"),{"symbol":s,"interval":TF["Binance"][tf],"limit":4})
   # remove forming candle based on close timestamp
   now=int(time.time()*1000); closed=[x for x in data if int(x[6])<now]
   return (s,closed,vols.get(s,0))
  except:return None
 return await asyncio.gather(*(one(s) for s in syms[:350]))
async def okx(c,market,tf):
 inst=await get(c,BASES["OKX"]+"/api/v5/public/instruments",{"instType":"SWAP" if market=="perp" else "SPOT"})
 instruments=[x["instId"] for x in inst.get("data",[]) if x.get("state")=="live" and (x["instId"].endswith("-USDT-SWAP") if market=="perp" else x["instId"].endswith("-USDT"))]
 async def one(s):
  try:
   d=await get(c,BASES["OKX"]+"/api/v5/market/candles",{"instId":s,"bar":TF["OKX"][tf],"limit":"4"})
   # OKX rows newest first; confirm flag 1 means closed
   rows=[x for x in reversed(d.get("data",[])) if len(x)>8 and x[8]=="1"]
   rows=[[x[0],x[1],x[2],x[3],x[4],x[5]] for x in rows]
   return (s,rows,0)
  except:return None
 return await asyncio.gather(*(one(s) for s in instruments[:250]))
async def bybit(c,market,tf):
 cat="linear" if market=="perp" else "spot"
 info=await get(c,BASES["Bybit"]+"/v5/market/instruments-info",{"category":cat,"limit":1000})
 syms=[x["symbol"] for x in info.get("result",{}).get("list",[]) if x.get("status")=="Trading" and x.get("quoteCoin")=="USDT"]
 tick=await get(c,BASES["Bybit"]+"/v5/market/tickers",{"category":cat})
 vols={x["symbol"]:float(x.get("turnover24h",0)) for x in tick.get("result",{}).get("list",[])}
 async def one(s):
  try:
   d=await get(c,BASES["Bybit"]+"/v5/market/kline",{"category":cat,"symbol":s,"interval":TF["Bybit"][tf],"limit":4})
   rows=list(reversed(d.get("result",{}).get("list",[])))
   now=int(time.time()*1000);rows=[x for x in rows if int(x[0])+({"15":900000,"60":3600000,"240":14400000,"D":86400000,"W":604800000}[TF["Bybit"][tf]])<now]
   rows=[[x[0],x[1],x[2],x[3],x[4],x[5]] for x in rows]
   return (s,rows,vols.get(s,0))
  except:return None
 return await asyncio.gather(*(one(s) for s in syms[:250]))
async def kraken(c,market,tf):
 # Kraken public OHLC is spot only. Futures are not enabled by this connector in this starter.
 if market=="perp":return []
 pairs=await get(c,BASES["Kraken"]+"/0/public/AssetPairs")
 syms=[k for k,v in pairs.get("result",{}).items() if v.get("quote") in ("ZUSD","USD") and v.get("status","online")=="online"]
 interval={"15m":15,"1H":60,"4H":240,"1D":1440,"1W":10080}[tf]
 async def one(s):
  try:
   d=await get(c,BASES["Kraken"]+"/0/public/OHLC",{"pair":s,"interval":interval})
   key=next(k for k in d["result"] if k!="last"); rows=d["result"][key][:-1]
   return (s,rows[-4:],0)
  except:return None
 return await asyncio.gather(*(one(s) for s in syms[:120]))
async def coinbase(c,market,tf):
 # Coinbase Exchange spot public API only; Coinbase International derivatives require separate access.
 if market=="perp":return []
 products=await get(c,BASES["Coinbase"]+"/products")
 syms=[x["id"] for x in products if x.get("status")=="online" and x.get("quote_currency")=="USD"]
 gran={"15m":900,"1H":3600,"4H":14400,"1D":86400,"1W":604800}[tf]
 async def one(s):
  try:
   d=await get(c,BASES["Coinbase"]+f"/products/{s}/candles",{"granularity":gran})
   # Coinbase [time, low, high, open, close, volume], newest first
   rows=sorted(d, key=lambda x:x[0])[-4:]
   rows=[[x[0],x[3],x[2],x[1],x[4],x[5]] for x in rows]
   # Exclude candle whose start + granularity is not yet past
   now=int(time.time());rows=[x for x in rows if int(x[0])+gran<now]
   return (s,rows,0)
  except:return None
 return await asyncio.gather(*(one(s) for s in syms[:120]))
async def run_exchange(c,ex,market,tf):
 if ex=="Binance":
  markets=["spot","perp"] if market=="both" else [market]
  out=[]
  for m in markets:out += await binance(c,m,tf)
  return out
 if ex in ("OKX","Bybit"):
  markets=["spot","perp"] if market=="both" else [market]
  out=[]
  for m in markets:out += await (okx(c,m,tf) if ex=="OKX" else bybit(c,m,tf))
  return out
 if ex=="Kraken":
  markets=["spot"] if market in ("both","spot") else []
  out=[]
  for m in markets:out += await kraken(c,m,tf)
  return out
 if ex=="Coinbase":
  markets=["spot"] if market in ("both","spot") else []
  out=[]
  for m in markets:out += await coinbase(c,m,tf)
  return out
 return []
@app.get("/")
async def home():return FileResponse(os.path.join(ROOT,"index.html"))
@app.get("/api/scan")
async def scan(exchange:str="all",market:str="both",timeframes:str="1W,1D,4H,1H,15m"):
 selected=["Binance","OKX","Bybit","Kraken","Coinbase"] if exchange=="all" else [exchange]
 tfs=[x for x in timeframes.split(",") if x in TF["Binance"]]
 results=[];errors=[];connected=set();scanned=0
 limits=httpx.Limits(max_connections=35,max_keepalive_connections=15)
 async with httpx.AsyncClient(headers={"User-Agent":"FractalScanner/1.0"},limits=limits) as c:
  for ex in selected:
   ex_ok=False
   for tf in tfs:
    try:
     rows=await run_exchange(c,ex,market,tf);scanned+=len(rows)
     if rows:ex_ok=True
     for item in rows:
      if not item:continue
      symbol,candles,vol=item
      sig=signal(candles)
      if sig:
       direction,swept,close=sig
       market_type="perp" if (symbol.endswith("-SWAP") or ex=="Binance" and market=="perp" or ex=="Bybit" and market=="perp") else "spot"
       # Binance symbols are indistinguishable by suffix; tag from selected market path where possible.
       if ex=="Binance" and market=="perp":market_type="perp"
       if ex=="Bybit" and market=="perp":market_type="perp"
       results.append({"symbol":symbol,"exchange":ex,"market":market_type,"tf":tf,"direction":direction,"swept":swept,"close":close,"volume":vol,"chart":chart_url(ex,symbol,market_type)})
    except Exception as e:errors.append(ex+": "+str(e)[:180])
   if ex_ok:connected.add(ex)
 return {"results":results,"connected":len(connected),"scanned":scanned,"errors":errors,"generated_at":datetime.now(timezone.utc).isoformat()}
