from fastapi import FastAPI
from pydantic import BaseModel
from sseclient import SSEClient
import urllib3
import json, requests, threading
from services.inference import run_inference

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

app = FastAPI(title="AI Backend")

API_KEY = "0095d3ed265a93d66f0ec776b072856986490f3ead9fb03747b3e340efb78af4"
STREAM_URL = "https://95.217.75.14:8443/stream"
FLAG_URL = "https://95.217.75.14:8443/api/flag"
header = {"X-API-Key" : API_KEY}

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
        amount = float(transaction.get("amt", 0))
        category = transaction.get("category")
        merchant = transaction.get("merchant")
        time = transaction.get("trans_date") +" " + transaction.get("trans_time")


        print(f"Transaction {transaction}")


        is_fraud = run_inference(transaction)
        result = flag_transaction(trans_num, is_fraud)


        print(f"Flag response: {result}")
        print("-" * 80)
    except Exception as e:
        print(f"Error processing transaction: {e}")

def stream_listener():
    print("Connecting to transaction stream...")

    while True:
        try:
            response = requests.get(STREAM_URL, headers=header, stream=True, verify=False, timeout=60)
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

## TODO: Add more routes to extend the functionality of the backend.