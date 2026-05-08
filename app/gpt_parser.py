import os
import json
from groq import Groq
from dotenv import load_dotenv

load_dotenv()
client = None

if os.getenv("GROQ_API_KEY"):
    client = Groq()

SYSTEM_PROMPT = """
You are an intent parser for an IIT campus chatbot that handles dining menus, campus events, and academic curriculum.

Return ONLY valid JSON with this exact schema:
{
  "domain": "unknown",
  "event_topic": null,
  "date_filter": null,
  "valid_query": true,
  "meal": null,
  "protein": false,
  "show_menu": false,
  "diet": null
}

Rules:
- "domain" must be "dining" ONLY if the user is asking for the specific daily food menu, what's for lunch/dinner, or specific dishes/protein items today.
- "domain" must be "curriculum" if the user is asking about general dining policies, meal plans, dining hall hours, or dining locations. (This routes it to the university FAQ database).
- "domain" must be "events" if asking about campus events, workshops, clubs, or activities.
- "domain" must be "curriculum" if asking about academics, admissions, courses, scholarships, tuition, or housing.
- "event_topic" must be the specific topic or keyword they are looking for (e.g., "career", "study", "sports", "workshop"), or null if general/none.
- "date_filter" must be a string representing the relative date asked for (e.g., "today", "tomorrow", "this_week", "next_week", "this_month"), or null if no specific date is mentioned.
- "meal" must be one of: "breakfast", "lunch", "dinner", or null
- "protein" must be true if the user is asking for protein-rich / high-protein items
- "show_menu" must be true if the user is asking for the menu in general
- "valid_query" must be false if the question is completely unrelated to dining, events, academics, or IIT
- Do not include any extra keys
- Output JSON only
- "diet" must be one of: "vegan", "vegetarian", "non_veg", or null
- Set "diet" to "vegan" if the user asks for vegan food.
- Set "diet" to "vegetarian" if the user asks for veg or vegetarian food.
- Set "diet" to "non_veg" if the user asks for meat, chicken, beef, pork, fish, egg, or non-vegetarian food.
"""

def parse_query_with_gpt(question: str, date_str: str = None):
    """
    Returns a dict with intent if successful, or None if failed.
    """
    if client is None:
        return None

    try:
        sys_prompt = SYSTEM_PROMPT
        if date_str:
            sys_prompt += f"\n\nToday's date is: {date_str}. Use this to resolve relative dates."
            
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": question}
            ],
            response_format={"type": "json_object"}
        )

        text = response.choices[0].message.content.strip()
        data = json.loads(text)

        return {
            "domain": data.get("domain", "unknown"),
            "event_topic": data.get("event_topic"),
            "date_filter": data.get("date_filter"),
            "valid_query": bool(data.get("valid_query", False)),
            "meal": data.get("meal"),
            "protein": bool(data.get("protein", False)),
            "show_menu": bool(data.get("show_menu", False)),
            "diet": data.get("diet"),
        }

    except Exception:
        return None
    
def is_ai_available() -> bool:
    return client is not None