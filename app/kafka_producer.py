import sys
import os
import json
import time
from kafka import KafkaProducer

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from fetch_menu import get_today_date, fetch_all_menus
from normalize import normalize_menu
from fetch_events import fetch_and_normalize_events

KAFKA_TOPIC = "campus_data_stream"
KAFKA_BROKER = "localhost:9092"

def json_serializer(data):
    return json.dumps(data).encode("utf-8")

def run_producer():
    print(f"Connecting to Kafka Broker at {KAFKA_BROKER}...")
    producer = KafkaProducer(
        bootstrap_servers=[KAFKA_BROKER],
        value_serializer=json_serializer
    )
    
    print("\n[PRODUCER] Scraping Dining Menu...")
    date = get_today_date()
    all_menu = fetch_all_menus(date_str=date)
    normalized_items = normalize_menu(all_menu, date)
    
    if normalized_items:
        print(f"[PRODUCER] Publishing batch of {len(normalized_items)} menu items to Kafka...")
        producer.send(KAFKA_TOPIC, {"type": "menu_batch", "data": normalized_items})
        print("[PRODUCER] Dining data published successfully!")
    
    print("\n[PRODUCER] Scraping Campus Events...")
    events_list = fetch_and_normalize_events()
    
    if events_list:
        print(f"[PRODUCER] Publishing batch of {len(events_list)} campus events to Kafka...")
        producer.send(KAFKA_TOPIC, {"type": "events_batch", "data": events_list})
        print("[PRODUCER] Campus events published successfully!")
    
    producer.flush()
    producer.close()
    print("\n[PRODUCER] Stream publishing complete!")

if __name__ == "__main__":
    run_producer()
