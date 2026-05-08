import sys
import os
import json
import subprocess
from kafka import KafkaConsumer

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from db import init_db, save_menu_items, save_events

KAFKA_TOPIC = "campus_data_stream"
KAFKA_BROKER = "localhost:9092"

def run_consumer():
    print(f"Initializing SQLite database...")
    init_db()
    
    print(f"Connecting to Kafka Broker at {KAFKA_BROKER}...")
    try:
        consumer = KafkaConsumer(
            KAFKA_TOPIC,
            bootstrap_servers=[KAFKA_BROKER],
            auto_offset_reset='latest',
            enable_auto_commit=True,
            group_id='campus-bot-consumer',
            value_deserializer=lambda x: json.loads(x.decode('utf-8'))
        )
    except Exception as e:
        print(f"Failed to connect to Kafka. Is the broker running? Error: {e}")
        return

    print(f"=== [CONSUMER] Listening for live streams on '{KAFKA_TOPIC}' ===")
    print("Waiting for messages... (Press Ctrl+C to stop)")

    for message in consumer:
        payload = message.value
        msg_type = payload.get("type")
        data = payload.get("data")
        
        if msg_type == "menu_batch":
            print(f"\n[CONSUMER] Received LIVE menu stream! ({len(data)} items)")
            print("[CONSUMER] Writing to SQLite database...")
            save_menu_items(data)
            print("[CONSUMER] Dining menu successfully updated!")
            
        elif msg_type == "events_batch":
            print(f"\n[CONSUMER] Received LIVE events stream! ({len(data)} events)")
            print("[CONSUMER] Writing to SQLite database...")
            save_events(data)
            
            print("[CONSUMER] Rebuilding FAISS Vector Index in real-time...")
            # Rebuild the FAISS index so the chatbot has instant access to semantic search for the new events
            subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "build_events_faiss.py")])
            print("[CONSUMER] Vector Index updated! Events are fully synced.")
            
        else:
            print(f"[CONSUMER] Received unknown message type: {msg_type}")

if __name__ == "__main__":
    run_consumer()
