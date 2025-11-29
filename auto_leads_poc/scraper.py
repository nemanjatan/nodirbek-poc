import requests
import pandas as pd
import datetime
import re
import time
import json
import sys
import os

# Try to import the enrichment function
try:
    from llm_enrichment import enrich_post_with_llm
except ImportError:
    try:
        from auto_leads_poc.llm_enrichment import enrich_post_with_llm
    except ImportError:
        enrich_post_with_llm = None

# --- Configuration ---
# Keywords to identify intent. We look for these in the title or body.
KEYWORDS = [
    "ship", "transport", "move", "shipping", "hauling", "quote", "moving"
]

# Recency filter: How many days back to look?
LAST_DAYS = 6

# Subreddits to scrape
SUBREDDITS = ["AutoTransport", "moving"]

# User Agent to respect API terms (generic but descriptive)
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.114 Safari/537.36"

# List of US States for filtering and extraction
US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa",
    "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland",
    "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri",
    "MT": "Montana", "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey",
    "NM": "New Mexico", "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio",
    "OK": "Oklahoma", "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming"
}

# Reverse map for normalization (Name -> Abbr)
STATE_NAME_TO_ABBR = {v.upper(): k for k, v in US_STATES.items()}

def fetch_reddit_posts(subreddit, limit=100):
    """
    Fetches the latest posts from a subreddit using the JSON API.
    """
    url = f"https://www.reddit.com/r/{subreddit}/new.json?limit={limit}"
    headers = {"User-Agent": USER_AGENT}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 429:
            print(f"Rate limited on r/{subreddit}. Waiting...")
            time.sleep(5)
            response = requests.get(url, headers=headers, timeout=10)
        
        if response.status_code != 200:
            print(f"Error fetching r/{subreddit}: Status {response.status_code}")
            return []
            
        data = response.json()
        return data.get("data", {}).get("children", [])
    except Exception as e:
        print(f"Exception fetching r/{subreddit}: {e}")
        return []

def normalize_state(text):
    """
    Converts full state name to abbreviation if possible.
    """
    text_upper = text.upper().strip()
    if text_upper in STATE_NAME_TO_ABBR:
        return STATE_NAME_TO_ABBR[text_upper]
    if text_upper in US_STATES:
        return text_upper
    return text_upper

def extract_locations(text):
    """
    Attempts to extract origin and destination states.
    Strategy:
    1. Find all mentions of US states (abbr or full).
    2. If exactly 2 unique states are found, assume Order: Origin -> Dest.
    3. If 'to' or '->' is present, split text and look for states before and after.
    """
    text_upper = text.upper()
    
    # Build regex pattern for all states
    # Sort by length descending
    all_states = list(US_STATES.keys()) + list(STATE_NAME_TO_ABBR.keys())
    
    # Remove common words that are also state abbrs to avoid false positives
    # We will only match these if they are full names (which are already in the list)
    # or if we add specific context logic (omitted for simplicity in PoC)
    risky_abbrs = ["OR", "IN", "OH", "HI", "ME", "OK", "ID", "AL", "MO", "NE", "LA", "PA", "MA"]
    
    # We keep full names of risky states, just remove the 2-letter codes
    safe_tokens = [s for s in all_states if s not in risky_abbrs]
    safe_tokens.sort(key=len, reverse=True)
    
    pattern_str = "|".join([re.escape(s) for s in safe_tokens])
    matches = list(re.finditer(r'\b(' + pattern_str + r')\b', text_upper))
    
    found_states = []
    for m in matches:
        s = normalize_state(m.group(1))
        # Filter out common false positives if they appear as just 2 letters
        # e.g. "OR", "IN", "ME", "US", "IT" (not a state but similar)
        # "HI" (greeting).
        # Heuristic: If it's a 2-letter word that is also a common English word, 
        # only accept it if it looks like a state (e.g. "Portland, OR" or "OR 97205").
        # For PoC simplicity, we'll accept them but maybe dedupe.
        if s not in found_states:
            found_states.append(s)
            
    # Remove "OR", "IN", "OH", "HI", "ME" if they are likely noise?
    # Let's keep it simple. If we have exactly 2, return them.
    if len(found_states) == 2:
        return found_states[0], found_states[1]
        
    # If we have more, try to split by "TO"
    if "TO" in text_upper.split() or "->" in text_upper:
        # Split by the first " TO " or "->"
        parts = re.split(r'\bTO\b|->', text_upper, 1)
        if len(parts) == 2:
            left_states = [normalize_state(m.group(1)) for m in re.finditer(r'\b(' + pattern_str + r')\b', parts[0])]
            right_states = [normalize_state(m.group(1)) for m in re.finditer(r'\b(' + pattern_str + r')\b', parts[1])]
            
            # Take last from left, first from right
            origin = left_states[-1] if left_states else None
            dest = right_states[0] if right_states else None
            
            if origin and dest:
                return origin, dest
                
    return None, None

def extract_car_details(text):
    """
    Extracts potential car details like '2019 Toyota Camry'.
    """
    # Look for 4-digit year (1950-2025) followed by words
    match = re.search(r'\b(19[5-9]\d|20[0-2]\d)\s+([A-Za-z0-9]+\s+[A-Za-z0-9]+)', text)
    if match:
        return f"{match.group(1)} {match.group(2)}"
    return None

def extract_contact_info(text):
    """
    Extracts phone and email if present.
    """
    # Phone: xxx-xxx-xxxx or (xxx) xxx-xxxx
    phone_match = re.search(r'\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}', text)
    phone = phone_match.group(0) if phone_match else None
    
    # Email: simple regex
    email_match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
    email = email_match.group(0) if email_match else None
    
    return phone, email

def process_post(post_data, keywords=KEYWORDS, last_days=LAST_DAYS):
    """
    Normalizes a Reddit post object into a Lead dictionary.
    """
    title = post_data.get("title", "")
    selftext = post_data.get("selftext", "")
    full_text = f"{title}\n{selftext}"
    
    # 1. Keyword Filter
    # Check if any keyword is in the text
    if not any(kw in full_text.lower() for kw in keywords):
        return None
        
    # 2. Recency Filter
    created_utc = post_data.get("created_utc", 0)
    post_date = datetime.datetime.fromtimestamp(created_utc)
    days_old = (datetime.datetime.now() - post_date).days
    
    if days_old > last_days:
        return None
        
    # 3. Data Extraction
    origin, dest = extract_locations(full_text)
    car = extract_car_details(full_text)
    phone, email = extract_contact_info(full_text)
    
    # 4. Heuristic: If we didn't find states, but it's in r/AutoTransport and has "quote" or "ship", 
    # we might still want it, but let's mark states as Unknown.
    # However, for a high-quality list, we might prefer those with locations.
    # Let's keep it if we found EITHER a car OR a location OR contact info.
    if not (origin or dest or car or phone or email):
        # If we found absolutely nothing structured, it might just be a discussion post.
        # But let's be generous for the PoC and include it if it passed keyword filter.
        pass

    return {
        "full_name": post_data.get("author"),
        "phone": phone,
        "email": email,
        "origin_state": origin,
        "destination_state": dest,
        "car_details": car,
        "post_text": full_text.replace("\n", " ").strip(), # Keep full text for LLM
        "posting_date": post_date.strftime("%Y-%m-%d %H:%M:%S"),
        "source": "Reddit",
        "source_subreddit": post_data.get("subreddit"),
        "source_url": f"https://reddit.com{post_data.get('permalink')}"
    }

def scrape_leads(keywords=KEYWORDS, last_days=LAST_DAYS, subreddits=SUBREDDITS, 
                 use_llm=False, llm_provider="openai", llm_model=None, llm_api_key=None):
    """
    Main function to scrape leads, returning a DataFrame.
    """
    print(f"--- Auto Transport Lead Scraper PoC ---")
    print(f"Looking for leads from last {last_days} days...")
    if use_llm:
        print(f"LLM Enrichment Enabled: {llm_provider} ({llm_model or 'default'})")
    
    all_leads = []
    
    for sub in subreddits:
        print(f"Scanning r/{sub}...")
        posts = fetch_reddit_posts(sub)
        print(f"  Fetched {len(posts)} raw posts.")
        
        sub_leads = 0
        for post in posts:
            post_data = post.get("data", {})
            lead = process_post(post_data, keywords, last_days)
            
            if lead:
                # LLM Enrichment Step
                if use_llm and enrich_post_with_llm:
                    # Enforce API key check
                    if llm_api_key:
                        lead = enrich_post_with_llm(lead, provider=llm_provider, model=llm_model, api_key=llm_api_key)
                        
                        # Filter out if LLM says it's not a lead
                        if not lead.get("is_relevant", True):
                            continue
                    else:
                        print("Warning: LLM enabled but no API key provided. Skipping enrichment.")

                all_leads.append(lead)
                sub_leads += 1
                
        print(f"  Extracted {sub_leads} relevant leads.")
        time.sleep(2) # Be nice to API

    if all_leads:
        df = pd.DataFrame(all_leads)
        
        # Reorder columns
        cols = ["posting_date", "origin_state", "destination_state", "car_details", "phone", "email", "source_url", "post_text"]
        for c in cols:
            if c not in df.columns:
                df[c] = None
        df = df[cols]
        return df
    else:
        return pd.DataFrame()

def main():
    # Read env vars for defaults
    openai_key = os.environ.get("OPENAI_API_KEY")
    gemini_key = os.environ.get("GEMINI_API_KEY")
    
    # Simple CLI logic to prefer one if available
    use_llm = False
    provider = "openai"
    api_key = None
    
    if openai_key:
        use_llm = True
        provider = "openai"
        api_key = openai_key
    elif gemini_key:
        use_llm = True
        provider = "gemini"
        api_key = gemini_key
        
    # Check if user explicitly disabled via env var for testing?
    # For now, just use what we have.
    
    df = scrape_leads(
        use_llm=use_llm,
        llm_provider=provider,
        llm_api_key=api_key
    )
    
    if not df.empty:
        filename = "leads_auto_transport_poc.csv"
        # Truncate post_text for CSV readability if desired, or keep full.
        # Let's keep full in CSV as requested "full cleaned body".
        df.to_csv(filename, index=False)
        print(f"\nSuccess! {len(df)} leads saved to {filename}")
        print("\nSample Output:")
        print(df[["posting_date", "origin_state", "destination_state", "car_details"]].head().to_string(index=False))
    else:
        print("\nNo leads found. Try increasing LAST_DAYS or adding more keywords.")

if __name__ == "__main__":
    main()
