import pandas as pd
from core.db import get_conn


def add_flow_entry(
    symbol: str,
    institution_group: str,
    side: str,
    quantity: int,
    rate: float,
    buy_date: str = "",
    sell_date: str = "",
    notes: str = ""
):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO institutional_flow_logs
            (symbol, institution_group, side, quantity, rate, buy_date, sell_date, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                symbol.upper().strip(),
                institution_group.strip(),
                side.upper().strip(),
                int(quantity),
                float(rate),
                buy_date.strip(),
                sell_date.strip(),
                notes.strip()
            )
        )


def load_flow_report(symbol: str | None = None) -> pd.DataFrame:
    with get_conn() as conn:
        if symbol and symbol.strip():
            df = pd.read_sql_query(
                "SELECT * FROM institutional_flow_logs WHERE symbol = ? ORDER BY id DESC",
                conn,
                params=(symbol.upper().strip(),)
            )
        else:
            df = pd.read_sql_query(
                "SELECT * FROM institutional_flow_logs ORDER BY id DESC",
                conn
            )
    return df


def summarize_flow_for_symbol(symbol: str) -> dict:
    df = load_flow_report(symbol)
    if df.empty:
        return {
            "total_buy_qty": 0,
            "total_sell_qty": 0,
            "net_qty": 0,
            "latest_buy_date": "N/A",
            "latest_sell_date": "N/A",
            "groups_buying": [],
            "groups_selling": [],
            "records": []
        }
    buy_df = df[df["side"] == "BUY"]
    sell_df = df[df["side"] == "SELL"]
    buy_qty = int(buy_df["quantity"].sum()) if not buy_df.empty else 0
    sell_qty = int(sell_df["quantity"].sum()) if not sell_df.empty else 0

    buy_dates = [d for d in buy_df["buy_date"].tolist() if d]
    sell_dates = [d for d in sell_df["sell_date"].tolist() if d]

    return {
        "total_buy_qty": buy_qty,
        "total_sell_qty": sell_qty,
        "net_qty": buy_qty - sell_qty,
        "latest_buy_date": buy_dates[0] if buy_dates else "N/A",
        "latest_sell_date": sell_dates[0] if sell_dates else "N/A",
        "groups_buying": sorted(list(set(buy_df["institution_group"].tolist()))),
        "groups_selling": sorted(list(set(sell_df["institution_group"].tolist()))),
        "records": df.head(10).to_dict(orient="records")
    }
