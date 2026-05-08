import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "menus.db")


def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return sqlite3.connect(DB_PATH)

def has_data_for_date(date_str:str):
    query = """
    SELECT 1 
    FROM menu_items
    WHERE date = ?
    LIMIT 1 """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query, (date_str,))
        row = cursor.fetchone()
    return row is not None

def get_latest_menu_date():
    query = "SELECT MAX(date) FROM menu_items;"
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query)
        row = cursor.fetchone()
    return row[0] if row and row[0] else None


def init_db():
    create_table_query = """
    CREATE TABLE IF NOT EXISTS menu_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL,
        meal_slug TEXT NOT NULL,
        meal_name TEXT NOT NULL,
        category_name TEXT NOT NULL,
        item_id TEXT NOT NULL,
        item_name TEXT NOT NULL,
        description TEXT,
        portion TEXT,
        ingredients TEXT,
        calories INTEGER,
        allergens TEXT,
        protein_g REAL,
        fat REAL
    );
    """
    
    create_events_table_query = """
    CREATE TABLE IF NOT EXISTS campus_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        start_date TEXT,
        start_time TEXT,
        end_date TEXT,
        end_time TEXT,
        location TEXT,
        organizer_name TEXT,
        event_url TEXT
    );
    """

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(create_table_query)
        cursor.execute(create_events_table_query)
        conn.commit()


def delete_rows_for_date(date_str: str):
    delete_query = """
    DELETE FROM menu_items
    WHERE date = ?;
    """

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(delete_query, (date_str,))
        conn.commit()


def save_menu_items(normalized_items):
    if not normalized_items:
        return

    date_str = normalized_items[0]["date"]
    delete_rows_for_date(date_str)

    insert_query = """
    INSERT INTO menu_items (
        date,
        meal_slug,
        meal_name,
        category_name,
        item_id,
        item_name,
        description,
        portion,
        ingredients,
        calories,
        allergens,
        protein_g,
        fat
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
    """

    rows = []

    for item in normalized_items:
        allergens = item.get("Allergens", [])

        if isinstance(allergens, list):
            allergens_str = ", ".join(str(a) for a in allergens)
        else:
            allergens_str = str(allergens) if allergens is not None else ""

        calories = item.get("calories")
        try:
            calories = int(calories) if calories is not None else None
        except (TypeError, ValueError):
            calories = None

        protein_g = item.get("Protein_g")
        try:
            protein_g = float(protein_g) if protein_g is not None else None
        except (TypeError, ValueError):
            protein_g = None

        fat = item.get("fat")
        try:
            fat = float(fat) if fat is not None else None
        except (TypeError, ValueError):
            fat = None

        rows.append(
            (
                item.get("date"),
                item.get("meal_slug"),
                item.get("meal_name"),
                item.get("category_name"),
                item.get("item_id"),
                item.get("item_name"),
                item.get("desc"),
                item.get("portion"),
                item.get("ingredients"),
                calories,
                allergens_str,
                protein_g,
                fat,
            )
        )

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.executemany(insert_query, rows)
        conn.commit()


def get_items_for_date(date_str: str):
    query = """
    SELECT *
    FROM menu_items
    WHERE date = ?
    ORDER BY meal_slug, category_name, item_name;
    """

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query, (date_str,))
        rows = cursor.fetchall()

    return rows


def get_items_by_meal(date_str: str, meal_slug: str):
    query = """
    SELECT *
    FROM menu_items
    WHERE date = ? AND meal_slug = ?
    ORDER BY category_name, item_name;
    """

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query, (date_str, meal_slug))
        rows = cursor.fetchall()

    return rows


def get_items_by_protein(date_str: str, limit: int = 10):
    query = """
    SELECT *
    FROM menu_items
    WHERE date = ? AND protein_g IS NOT NULL
    ORDER BY protein_g DESC
    LIMIT ?;
    """

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query, (date_str, limit))
        rows = cursor.fetchall()

    return rows

def clear_events():
    delete_query = "DELETE FROM campus_events;"
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(delete_query)
        conn.commit()


def save_events(events):
    if not events:
        return

    clear_events()

    insert_query = """
    INSERT INTO campus_events (
        title, description, start_date, start_time, 
        end_date, end_time, location, organizer_name, event_url
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
    """

    rows = []
    for e in events:
        rows.append((
            e.get("Title"), e.get("Description"), e.get("Start Date"), e.get("Start Time"),
            e.get("End Date"), e.get("End Time"), e.get("Location"), e.get("Organizer Name"),
            e.get("Event URL")
        ))

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.executemany(insert_query, rows)
        conn.commit()


def search_events_by_keyword(keyword: str, limit: int = 5):
    base_query = """
    SELECT title, start_date, start_time, location, event_url
    FROM campus_events
    """

    if not keyword or keyword.strip().lower() == "all":
        query = base_query + "\nORDER BY start_date ASC, start_time ASC LIMIT ?;"
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query, (limit,))
            return cursor.fetchall()

    words = keyword.split()
    conditions = []
    params = []
    
    for w in words:
        conditions.append("(title LIKE ? OR description LIKE ? OR location LIKE ? OR organizer_name LIKE ?)")
        params.extend([f"%{w}%", f"%{w}%", f"%{w}%", f"%{w}%"])

    query_and = base_query + " WHERE " + " AND ".join(conditions) + "\nORDER BY start_date ASC, start_time ASC LIMIT ?;"
    
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query_and, tuple(params + [limit]))
        rows = cursor.fetchall()

    # Fallback to OR if AND is too strict
    if not rows and len(words) > 1:
        query_or = base_query + " WHERE " + " OR ".join(conditions) + "\nORDER BY start_date ASC, start_time ASC LIMIT ?;"
        with get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute(query_or, tuple(params + [limit]))
            rows = cursor.fetchall()

    return rows


def get_top_protein_items_by_meal(date_str: str, meal_slug: str, limit: int = 10):
    query = """
    SELECT *
    FROM menu_items
    WHERE date = ? AND meal_slug = ? AND protein_g IS NOT NULL
    ORDER BY protein_g DESC
    LIMIT ?;
    """

    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query, (date_str, meal_slug, limit))
        rows = cursor.fetchall()

    return rows

def get_events_by_date_filter(current_date_str: str, date_filter: str):
    from datetime import datetime, timedelta
    
    if not date_filter:
        return []
        
    try:
        curr_date = datetime.strptime(current_date_str, "%Y-%m-%d")
    except ValueError:
        return []
        
    df = date_filter.lower()
    if df == "today":
        start, end = curr_date, curr_date
    elif df == "tomorrow":
        start, end = curr_date + timedelta(days=1), curr_date + timedelta(days=1)
    elif df == "this_week":
        start, end = curr_date, curr_date + timedelta(days=7)
    elif df == "next_week":
        start = curr_date + timedelta(days=7)
        end = start + timedelta(days=7)
    elif df == "this_month":
        start = curr_date
        end = (curr_date.replace(day=28) + timedelta(days=4))
        end = end - timedelta(days=end.day)
    else:
        return []
        
    start_str = start.strftime("%Y-%m-%d")
    end_str = end.strftime("%Y-%m-%d")
    
    query = """
    SELECT title, start_date, start_time, location, event_url, description
    FROM campus_events
    WHERE start_date BETWEEN ? AND ?
    ORDER BY start_date ASC, start_time ASC
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query, (start_str, end_str))
        return cursor.fetchall()

def get_upcoming_events(current_date_str: str):
    query = """
    SELECT title, start_date, start_time, location, event_url, description
    FROM campus_events
    WHERE start_date >= ?
    ORDER BY start_date ASC, start_time ASC
    """
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(query, (current_date_str,))
        return cursor.fetchall()