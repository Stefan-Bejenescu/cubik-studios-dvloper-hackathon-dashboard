from fastapi import FastAPI
from pydantic import BaseModel
from sseclient import SSEClient
import urllib3
import json, requests, threading
from services.inference import run_inference
import sqlite3
import logging
from datetime import datetime, timedelta
import os
import pandas as pd
from fastapi.middleware.cors import CORSMiddleware
from services.explain_fraud import explain_fraud
from services.model_loader import get_model

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

last_fraud_at = None
fraud_lock = threading.Lock()

app = FastAPI(title="AI Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://192.168.1.108:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

API_KEY = "0095d3ed265a93d66f0ec776b072856986490f3ead9fb03747b3e340efb78af4"
STREAM_URL = "https://95.217.75.14:8443/stream"
FLAG_URL = "https://95.217.75.14:8443/api/flag"

DB_PATH = os.path.join(os.path.dirname(__file__), "fraud_data.db")
header = {"X-API-Key" : API_KEY}

def log_transaction_to_db(trans_num, trans_date, trans_time, amt, city, state, merchant, category, city_pop, is_fraud):
    try:
        # Thread-safe connection
        conn = sqlite3.connect(DB_PATH, isolation_level=None, check_same_thread=False)
        cursor = conn.cursor()

        # Force reliability
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=FULL;")

        # Ensure schema exists
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                trans_num TEXT PRIMARY KEY,
                trans_date TEXT,
                trans_time TEXT,
                amt REAL,
                city TEXT,
                state TEXT,
                merchant TEXT,
                category TEXT,
                city_pop INTEGER,
                is_fraud INTEGER
            )
        """)

        # Insert data, ignoring duplicates
        cursor.execute("""
            INSERT OR REPLACE INTO transactions
            (trans_num, trans_date, trans_time, amt, city, state, merchant, category, city_pop, is_fraud)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (trans_num, trans_date, trans_time, amt, city, state, merchant, category, city_pop, is_fraud))

        print(f"[DB] Stored transaction {trans_num} ({'FRAUD' if is_fraud == 1 else 'OK' if is_fraud == 0 else 'UNKNOWN'})")


    except Exception as e:
        print(f"[DB ERROR] Could not insert {trans_num}: {e}")

    finally:
        conn.close()



def flag_transaction(trans_num, flag_value):
    try:
        payload = {
            "trans_num" : trans_num,
            "flag_value" : flag_value
        }
        response = requests.post(FLAG_URL, headers = header, json = payload, verify = False, timeout = 60)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.Timeout:
        print(f"Timeout while flagging transaction {trans_num}")
        return None
    except requests.exceptions.RequestException as e:
        print(f"Error flagging transaction {trans_num}")
        return None
    except json.JSONDecodeError:
        print(f"Non-JSON response while flagging transaction {trans_num}")
        return None


def process_transaction(transaction):
    try:
        trans_num = transaction.get("trans_num")
        amt = float(transaction.get("amt", 0))
        category = transaction.get("category")
        merchant = transaction.get("merchant")
        trans_date = transaction.get("trans_date")
        trans_time = transaction.get("trans_time")
        city = transaction.get("city")
        state = transaction.get("state")
        city_pop = transaction.get("city_pop")

        time = transaction.get("trans_date") +" " + transaction.get("trans_time")


        print(f"Transaction {transaction.get("trans_date") + " " + transaction.get("trans_time")}")

        is_fraud = run_inference(transaction)

        if is_fraud == 1:
            global last_fraud_at
            with fraud_lock:
                last_fraud_at = datetime.utcnow()
        result = flag_transaction(trans_num, is_fraud)

        log_transaction_to_db(trans_num, trans_date, trans_time, amt, city, state, merchant, category, city_pop, is_fraud)

        print(f"Flag response: {result}")
        print("-" * 80)
    except Exception as e:
        print(f"Error processing transaction: {e}")



def stream_listener():
    print("Connecting to transaction stream...")

    while True:
        try:
            response = requests.get(STREAM_URL, headers=header, stream=True, verify=False, timeout=30)
            response.raise_for_status()
            client = SSEClient(response)
            print("Connected to stream. Waiting for transactions...")

            for event in client.events():
                try:
                    if not event.data:
                        continue
                    transaction = json.loads(event.data)
                    print(f"Received transaction: {transaction.get('trans_num')}")
                    thread = threading.Thread(target=process_transaction, args=(transaction,))
                    thread.daemon = True
                    thread.start()
                except json.JSONDecodeError as e:
                    print(f"Error parsing transaction: {e}")
                except Exception as e:
                    print(f"Error handling event: {e}")

        except requests.exceptions.RequestException as e:
            print(f"Connection error: {e}")
            print("Reconnecting in 5 seconds...")
            import time
            time.sleep(5)
        except KeyboardInterrupt:
            print("\nStopped by user.")
        except Exception as e:
            print(f" Unexpected stream error: {e}")
            import time
            time.sleep(5)

@app.on_event("startup")
def start_stream_listener():
    thread = threading.Thread(target = stream_listener, daemon = True)
    thread.start()
    print("Background stream listener started")

@app.get("/")
def home():
    return {"status": "running", "message": "Threaded stream listener active"}

@app.get("/stats/frauds_in_1h")
def get_frauds_stats_last_1h():
    try:
        conn = sqlite3.connect("fraud_data.db")
        since = datetime.utcnow() - timedelta(hours = 1)

        query = "SELECT * FROM transactions WHERE datetime(trans_date || ' ' || trans_time) >= ?"
        df = pd.read_sql_query(query, conn, params=(since,))
        conn.close()

        if df.empty:
            return {"frauds_last_1h": 0, "total_last_1h": 0, "fraud_rate": 0.0, "top_merchants": {}}

        frauds = df[df["is_fraud"] == 1]
        total = len(df)
        fraud_rate = len(frauds) / total if total > 0 else 0

        return {
            "frauds_last_1h": int(len(frauds)),
            "total_last_1h": int(total),
            "fraud_rate": round(fraud_rate, 3),
        }
    except Exception as e:
        return {"Something went wrong": str(e)}

@app.get("/latest_transactions")
def get_latest_transactions():
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()

        cursor.execute("""
            SELECT trans_num, amt, trans_date, trans_time, city, state, merchant, category, city_pop, is_fraud
            FROM transactions
            ORDER BY rowid DESC
            LIMIT 4
        """)
        rows = cursor.fetchall()
        conn.close()

        json_data = [
            {
                "trans_num": row[0],
                "amt": f"${row[1]:,.2f}",
                "trans_date": row[2],
                "trans_time": row[3],
                "city": row[4],
                "state": row[5],
                "merchant": row[6],
                "category": row[7],
                "city_pop": row[8],
                "is_fraud": "Fraud" if row[9] == 1 else "Not Fraud"
            }
            for row in rows
        ]

        return{"latest_transactions": json_data}
    except Exception as e:
        return {"Not yet 4": str(e)}
    
@app.get("/stats/time_since_last_fraud")
def get_time_since_last_fraud():
    global last_fraud_at

    if last_fraud_at is None:
        return {"message": "No fraudulent transactions detected yet."}

    delta = datetime.utcnow() - last_fraud_at
    hours, remainder = divmod(int(delta.total_seconds()), 3600)
    minutes, seconds = divmod(remainder, 60)

    formatted = f"{hours}h {minutes}m {seconds}s ago"

    return {
        "time_since_last_fraud": formatted,
    }
