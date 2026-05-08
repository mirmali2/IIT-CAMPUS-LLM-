import sys
import os
from pathlib import Path

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from db import (
    get_items_by_protein,
    get_items_by_meal,
    get_items_for_date,
    get_top_protein_items_by_meal,
)
from formatter import format_items
from gpt_parser import parse_query_with_gpt

_events_index = None
_events_meta = None
_curriculum_index = None
_curriculum_meta = None
_embed_model = None


def _load_rag_models(domain: str):
    global _events_index, _events_meta, _curriculum_index, _curriculum_meta, _embed_model

    from sentence_transformers import SentenceTransformer
    from rag.ask import load_index_and_metadata

    base_dir = Path(__file__).resolve().parents[1]

    if _embed_model is None:
        _embed_model = SentenceTransformer("all-MiniLM-L6-v2")

    if domain == "events" and _events_index is None:
        events_idx = base_dir / "data" / "rag" / "events.index"
        events_meta_path = base_dir / "data" / "rag" / "events_meta.json"

        if events_idx.exists():
            _events_index, _events_meta = load_index_and_metadata(
                events_idx,
                events_meta_path,
            )

    if domain == "curriculum" and _curriculum_index is None:
        curr_idx = base_dir / "data" / "rag" / "section_chunks.index"
        curr_meta_path = base_dir / "data" / "rag" / "section_chunks_meta.json"

        if curr_idx.exists():
            _curriculum_index, _curriculum_meta = load_index_and_metadata(
                curr_idx,
                curr_meta_path,
            )


def filter_items_by_diet(rows, diet):
    vegan_blockers = [
    "chicken", "beef", "pork", "bacon", "ham", "turkey", "fish", "salmon",
    "tuna", "shrimp", "seafood", "egg", "eggs", "cheese", "milk", "butter",
    "cream", "yogurt", "honey", "sausage", "meatball", "alfredo", "gravy",
    "mayo", "mayonnaise", "ranch", "parmesan", "cheddar", "mozzarella",
    "cottage cheese", "sour cream", "buttermilk", "croissant", "cake",
    "cookie", "cookies", "cupcake", "doughnut", "donut", "pudding",
    "country gravy"
    ]

    vegetarian_blockers = [
        "chicken", "beef", "pork", "bacon", "ham", "turkey", "fish", "salmon",
        "tuna", "shrimp", "seafood", "sausage", "meatball", "pepperoni",
        "egg", "eggs"
    ]

    non_veg_keywords = [
        "chicken", "beef", "pork", "bacon", "ham", "turkey", "fish", "salmon",
        "tuna", "shrimp", "seafood", "sausage", "meatball", "pepperoni",
        "bratwurst", "pulled chicken", "grilled chicken", "roasted chicken",
        "turkey bolognese"
    ]

    filtered = []

    for row in rows:
        item_name = str(row[6] or "").lower()
        description = str(row[7] or "").lower()
        ingredients = str(row[9] or "").lower()

        text = f"{item_name} {description} {ingredients}"

        if diet == "vegan":
            if not any(word in text for word in vegan_blockers):
                filtered.append(row)

        elif diet == "vegetarian":
            if not any(word in text for word in vegetarian_blockers):
                filtered.append(row)

        elif diet == "non_veg":
            if any(word in text for word in non_veg_keywords):
                filtered.append(row)

    return filtered


def answer_question(question: str, date_str: str):
    question_lower = question.lower()
    intent = parse_query_with_gpt(question, date_str)

    domain = "unknown"

    if intent is not None:
        domain = intent.get("domain", "unknown")
    else:
        event_keywords = ["event", "events", "meeting", "workshop", "fair", "club", "career"]
        curriculum_keywords = [
            "admission", "major", "minor", "apply", "scholarship",
            "tuition", "housing", "course", "courses", "program"
        ]
        dining_keywords = [
            "breakfast", "lunch", "dinner", "protein", "menu", "today",
            "food", "vegan", "vegetarian", "veg", "non veg", "non-veg",
            "non vegetarian", "meat"
        ]

        if any(word in question_lower for word in event_keywords):
            domain = "events"
        elif any(word in question_lower for word in curriculum_keywords):
            domain = "curriculum"
        elif any(word in question_lower for word in dining_keywords):
            domain = "dining"

    if domain == "events" and intent and intent.get("date_filter") and not intent.get("event_topic"):
        from db import get_events_by_date_filter

        date_filter = intent.get("date_filter")
        rows = get_events_by_date_filter(date_str, date_filter)

        if not rows:
            return f"There are no events scheduled for {date_filter.replace('_', ' ')}."

        lines = [f"**Events happening {date_filter.replace('_', ' ')}:**\n"]

        for row in rows:
            title, sdate, stime, loc, url, desc = row
            lines.append(f"- **{title}** on {sdate} at {stime} ({url})")

        return "\n".join(lines)

    if domain in ["events", "curriculum"]:
        try:
            from rag.ask import retrieve_chunks, build_context, generate_answer

            _load_rag_models(domain)

            index = _events_index if domain == "events" else _curriculum_index
            meta = _events_meta if domain == "events" else _curriculum_meta

            if index is None or meta is None:
                return f"Sorry, the {domain} database hasn't been built yet."

            valid_urls = None

            if domain == "events":
                from db import get_events_by_date_filter, get_upcoming_events

                if intent and intent.get("date_filter"):
                    date_filter = intent.get("date_filter")
                    rows = get_events_by_date_filter(date_str, date_filter)
                    valid_urls = {r[4] for r in rows if r[4]}
                    if not valid_urls:
                        return f"There are no events matching your topic scheduled for {date_filter.replace('_', ' ')}."
                else:
                    rows = get_upcoming_events(date_str)
                    valid_urls = {r[4] for r in rows if r[4]}
                    if not valid_urls:
                        return "There are no upcoming events."

            if domain == "events":
                results = retrieve_chunks(
                    index=index,
                    metadata=meta,
                    model=_embed_model,
                    user_query=question,
                    top_k=5,
                    valid_urls=valid_urls,
                )
            else:
                results = retrieve_chunks(
                    index=index,
                    metadata=meta,
                    model=_embed_model,
                    user_query=question,
                    top_k=5,
                )

            if not results:
                return f"I couldn't find any relevant {domain} information for that."

            context = build_context(results)
            answer = generate_answer(question, context, date_str)

            return answer

        except Exception as e:
            return f"An error occurred while searching for {domain}: {e}"

    if domain == "unknown" and intent is not None and not intent.get("valid_query"):
        return "Sorry, I didn’t understand that. Try asking about breakfast, lunch, dinner, protein items, campus events, or academics."

    if domain == "unknown" and intent is None:
        return "Sorry, I didn’t understand that. Try asking about breakfast, lunch, dinner, protein items, or campus events."

    from db import has_data_for_date, get_latest_menu_date

    if not has_data_for_date(date_str):
        latest_date = get_latest_menu_date()

        if latest_date:
            date_str = latest_date

    if intent is None:
        meal_slug = None
        wants_protein = "protein" in question_lower
        diet = None

        if "breakfast" in question_lower:
            meal_slug = "breakfast"
        elif "lunch" in question_lower:
            meal_slug = "lunch"
        elif "dinner" in question_lower:
            meal_slug = "dinner"

        if "vegan" in question_lower:
            diet = "vegan"
        elif "vegetarian" in question_lower or "veg" in question_lower:
            diet = "vegetarian"
        elif (
            "non veg" in question_lower
            or "non-veg" in question_lower
            or "non vegetarian" in question_lower
            or "meat" in question_lower
        ):
            diet = "non_veg"

    else:
        meal_slug = intent.get("meal")
        wants_protein = intent.get("protein", False)
        diet = intent.get("diet")

    if diet:
        if meal_slug:
            rows = get_items_by_meal(date_str, meal_slug)
            heading = f"{diet.replace('_', ' ').title()} {meal_slug.capitalize()} Items:"
        else:
            rows = get_items_for_date(date_str)
            heading = f"{diet.replace('_', ' ').title()} Items Today:"

        rows = filter_items_by_diet(rows, diet)
        rows = rows[:15]

    elif wants_protein and meal_slug:
        rows = get_top_protein_items_by_meal(date_str, meal_slug, 5)
        heading = f"Top Protein {meal_slug.capitalize()} Items:"

    elif wants_protein:
        rows = get_items_by_protein(date_str, 5)
        heading = "Top Protein Items:"

    elif meal_slug:
        rows = get_items_by_meal(date_str, meal_slug)
        rows = rows[:10]
        heading = f"{meal_slug.capitalize()} Menu:"

    else:
        rows = get_items_for_date(date_str)
        rows = rows[:15]
        heading = "Today's Menu:"

    if not rows:
        return "No menu items found for that request."

    formatted_rows = format_items(rows)
    return f"### {heading}\n" + "\n".join(formatted_rows)