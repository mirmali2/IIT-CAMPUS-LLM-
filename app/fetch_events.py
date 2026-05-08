import os
import urllib.request
import urllib.error
import logging
from icalendar import Calendar
from dateutil import tz

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def clean_text(text):
    if not text:
        return ""
    text = str(text)
    text = " ".join(text.split())
    return text

def fetch_and_normalize_events():
    url = "https://312.iit.edu/ical/iit/ical_iit.ics"
    logging.info(f"Starting events data collection from {url}...")
    
    events_data = []
    
    try:
        req = urllib.request.Request(
            url, 
            data=None, 
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        )
        with urllib.request.urlopen(req) as response:
            if response.getcode() == 200:
                data = response.read()
                logging.info(f"Successfully fetched ICS data. Parsing...")
                cal = Calendar.from_ical(data)
                
                chicago_tz = tz.gettz('America/Chicago')
                
                for component in cal.walk():
                    if component.name == "VEVENT":
                        title = clean_text(component.get('SUMMARY'))
                        description = clean_text(component.get('DESCRIPTION'))
                        
                        dtstart = component.get('DTSTART')
                        dtend = component.get('DTEND')
                        
                        def format_time(dt_prop):
                            if not dt_prop: return "", ""
                            if hasattr(dt_prop, 'dt'):
                                dt_obj = dt_prop.dt
                                if hasattr(dt_obj, 'astimezone'):
                                    dt_obj = dt_obj.astimezone(chicago_tz)
                                return dt_obj.strftime("%Y-%m-%d"), dt_obj.strftime("%I:%M %p")
                            return clean_text(dt_prop), ""
                            
                        start_date, start_time = format_time(dtstart)
                        end_date, end_time = format_time(dtend)
                        
                        location = clean_text(component.get('LOCATION'))
                        if "Sign in to download" in location:
                            location = ""
                            
                        event_url = clean_text(component.get('URL'))
                        
                        organizer = component.get('ORGANIZER')
                        organizer_name = ""
                        if organizer:
                            if hasattr(organizer, 'params') and 'CN' in organizer.params:
                                organizer_name = clean_text(organizer.params['CN'])
                        
                        events_data.append({
                            'Title': title,
                            'Description': description,
                            'Start Date': start_date,
                            'Start Time': start_time,
                            'End Date': end_date,
                            'End Time': end_time,
                            'Location': location,
                            'Organizer Name': organizer_name,
                            'Event URL': event_url
                        })
                        
                logging.info(f"Successfully parsed {len(events_data)} events.")
            else:
                logging.error(f"Failed to fetch data. HTTP Status Code: {response.getcode()}")
    except Exception as e:
        logging.error(f"Error fetching/parsing events: {str(e)}")
        
    return events_data
