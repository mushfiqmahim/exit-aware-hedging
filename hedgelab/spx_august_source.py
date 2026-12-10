"""Read the vendor's public August 2019 Level 2 sample into daily SPX/ETF marks."""
import io
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .data import fetch_verified, unique_index


ARCHIVE = "Sample_L2_2019_August.zip"
# Historical Option Data's own sample link, as listed on
# https://historicaloptiondata.com/sample-files/ (Level 2 monthly, August 2019).
URL = ("https://www.dropbox.com/scl/fi/1a0tlv4do2ejx2v7cumhe/"
       "Sample_L2_2019_August.zip?dl=1&rlkey=ibxlrbngoirxke47w0bfx1r3y")
SHA256 = "abde318f2cae75b12b9fa5719b43562b9ffd15351bdbecbee0619fc8e5cde6c1"
SESSIONS = pd.bdate_range("2019-08-01", "2019-08-30")


def sample_archive(path, download=False):
    """Cache only after verification so an interrupted transfer can be retried."""
    return fetch_verified(path, URL, SHA256, download)


def _symbol_rows(zipped, member, symbol):
    """Symbol is the first column in both vendor tables; avoid parsing the full market."""
    prefix = symbol.encode("ascii") + b","
    with zipped.open(member) as compressed, io.BufferedReader(compressed, 1 << 20) as source:
        header = source.readline()
        buffer = io.BytesIO(header + b"".join(row for row in source if row.startswith(prefix)))
    return pd.read_csv(buffer)


def normalize_puts(rows, day):
    """Select valid quoted standard SPX puts by their OCC root and actual series fields."""
    rows = rows.loc[(rows.UnderlyingSymbol == "SPX") & (rows.Type == "put")
                    & (rows.Exchange == "*")
                    & rows.OptionSymbol.str.fullmatch(r"SPX\d{6}P\d{8}")].copy()
    if rows.empty or not pd.to_datetime(rows.DataDate, format="%m/%d/%Y").eq(day).all():
        raise ValueError(f"Missing standard SPX puts or unexpected record date on {day}")
    frame = rows.rename(columns={"OptionSymbol": "contract", "Strike": "strike",
                        "UnderlyingPrice": "underlying_close", "Delta": "delta",
                        "Gamma": "gamma", "IV": "iv", "Bid": "bid", "Ask": "ask"})
    frame["expiration"] = pd.to_datetime(frame.Expiration, format="%m/%d/%Y")
    occ_date = pd.to_datetime(frame.contract.str.slice(3, 9), format="%y%m%d")
    occ_strike = frame.contract.str.slice(-8).astype(int) / 1000
    if not occ_date.eq(frame.expiration).all() or not np.allclose(
            occ_strike, frame.strike, rtol=0, atol=1e-8):
        raise ValueError(f"Contract identity disagrees with vendor fields on {day}")
    frame["dte"] = (frame.expiration - day).dt.days
    marks = np.isfinite(frame[["bid", "ask", "strike", "underlying_close"]]).all(axis=1)
    frame = frame.loc[marks & frame.dte.between(15, 65) & frame.strike.gt(0)
                      & frame.bid.gt(0) & frame.ask.ge(frame.bid)].copy()
    if frame.empty or frame.underlying_close.nunique() != 1 or frame.underlying_close.iloc[0] <= 0:
        raise ValueError(f"Missing or inconsistent index mark on {day}")
    frame["distance"] = (frame.strike / frame.underlying_close - 1).abs()
    frame["mid"] = (frame.bid + frame.ask) / 2
    frame["valid"] = (frame.delta.between(-1, 0) & frame.gamma.ge(0) & frame.iv.gt(0)
                      & np.isfinite(frame[["delta", "gamma", "iv"]]).all(axis=1))
    columns = ["strike", "expiration", "underlying_close", "dte", "distance", "delta",
               "gamma", "iv", "bid", "ask", "mid", "valid"]
    return unique_index(frame, "contract")[columns]


def read_august_2019(path, download=False):
    """Return SPY closing prices and standard SPX put marks; no quote sizes are imputed."""
    prices, chains = [], {}
    with ZipFile(sample_archive(path, download)) as zipped:
        for day in SESSIONS:
            stamp = day.strftime("%Y%m%d")
            stock = _symbol_rows(zipped, f"L2_stockquotes_{stamp}.csv", "SPY")
            if (len(stock) != 1 or pd.Timestamp(stock.quotedate.iat[0]) != day
                    or not np.isfinite(stock.close.iat[0]) or stock.close.iat[0] <= 0):
                raise ValueError(f"Missing, duplicated or invalid SPY close on {day}")
            prices.append(stock.close.iat[0])
            rows = _symbol_rows(zipped, f"L2_options_{stamp}.csv", "SPX")
            chains[day] = normalize_puts(rows, day)
    # SPY's adjacent ex-dividend dates were June 21 and September 20, 2019.
    spy = pd.DataFrame({"close": prices, "dividend": 0.0}, index=SESSIONS.rename("date"))
    return spy, chains
