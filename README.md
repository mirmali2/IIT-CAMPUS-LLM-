# Campus Assistant

A highly advanced, date-aware campus assistant chatbot built with a Hybrid RAG-SQL architecture and real-time Apache Kafka event streaming. 

This system dynamically routes user questions about dining menus, campus events, and academics to either a strict SQL relational database or a FAISS semantic vector search engine, preventing AI hallucinations.

## Architecture Highlights
* **Agentic Intent Routing:** Uses Llama-3 (via Groq) to parse messy human queries into structured JSON.
* **Hybrid Search (SQL + RAG):** Pre-filters events and menus by date/dietary restrictions using SQLite before passing the context to the LLM.
* **Event-Driven Pipeline:** Uses an Apache Kafka producer/consumer microservice architecture to scrape, broadcast, and ingest campus data in real-time.

---

## Initial Setup

### Python Environment
1. Create a virtual environment: `python -m venv venv`
2. Activate it: `.\venv\Scripts\activate` (Windows)
3. Install dependencies: `pip install -r requirements.txt`

### Environment Variables
Create a `.env` file in the root directory and add your Groq API key:
```env
GROQ_API_KEY=your_api_key_here
```

### Kafka Installation (Windows)
Because this project uses a real-time streaming architecture, you need a local Kafka broker.
1. Install **Java 8+**.
2. Download Kafka 4.x from [kafka.apache.org/downloads](https://kafka.apache.org/downloads).
3. Extract the folder directly to your C: drive (e.g., `C:\kafka`).

---

## How to Run the System

To run the entire architecture, you will need to open **four separate terminals**.

### Terminal 1: Start the Kafka Broker
Initialize and start your local Kafka transmission tower (KRaft mode).
```powershell
# 1. Bypass the Windows wmic bug
$env:KAFKA_HEAP_OPTS="-Xmx1G -Xms1G"

# 2. Format the storage (Only needed the first time!)
# Copy the UUID it gives you and paste it into the next command
.\bin\windows\kafka-storage.bat random-uuid
.\bin\windows\kafka-storage.bat format -t <YOUR_UUID> -c .\config\server.properties --standalone

# 3. Start the Server
.\bin\windows\kafka-server-start.bat .\config\server.properties
```

### Terminal 2: Start the Kafka Consumer (The Daemon)
Open a new terminal in the project folder and start the background listener. This script stays alive 24/7, waiting for incoming data to write to the SQL/FAISS databases.
```powershell
python app/kafka_consumer.py
```

### Terminal 3: Publish Live Data (The Producer)
Open a new terminal and run the producer. This will scrape the university internet, package the data, and broadcast it to the Kafka stream. Watch Terminal 2 instantly catch and process the data!
```powershell
python app/kafka_producer.py
```

### Terminal 4: Launch the Chatbot UI
Finally, launch the Streamlit web interface to interact with your data!
```powershell
streamlit run streamlit_app.py
```
