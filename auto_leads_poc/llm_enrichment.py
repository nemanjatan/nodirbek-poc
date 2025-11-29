import os
import json
import re

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

try:
    import google.generativeai as genai
except ImportError:
    genai = None

def clean_json_text(text):
    """
    Cleans the response text to extract the JSON part.
    """
    # Find the first '{' and the last '}'
    start = text.find('{')
    end = text.rfind('}')
    if start != -1 and end != -1:
        return text[start:end+1]
    return text

def get_enrichment_prompt(post_text, metadata_str):
    """
    Constructs the prompt for the LLM.
    """
    return f"""
You are an expert data extraction assistant for an auto transport broker.
Your job is to analyze a Reddit post and extract structured lead information.

Input Data:
---
{metadata_str}
Post Content:
"{post_text}"
---

Instructions:
1. Analyze the text to determine if this is a LEGITIMATE lead (someone looking to ship a car).
   - "is_lead": true ONLY if the user is asking to ship/transport a vehicle themselves.
   - "is_lead": false if:
        - It is an ADVERTISEMENT or PROMOTION from a broker/carrier (e.g., "I ship cars", "Free quotes", "I arrange transport").
        - The user is asking about moving household goods but plans to DRIVE their car themselves (e.g., "driving cross country", "towing a trailer").
        - It is a review, a question about companies, a job posting, or spam.
2. Extract the following fields strictly from the text:
   - "origin_state": 2-letter US state code (e.g., "TX", "CA") where the car is coming FROM.
   - "destination_state": 2-letter US state code where the car is going TO.
   - "car_details": The year, make, and model of the car (e.g., "2015 Toyota Camry"). Clean up the text.
   - "full_name": The user's real name if mentioned in the text (rare). Otherwise null. Do NOT use the username unless it looks like a real name signed at the end.
   - "phone_found": Phone number if explicitly present in the text. Format as string.
   - "email_found": Email address if explicitly present in the text.
3. ANTI-HALLUCINATION RULES:
   - Do NOT invent or guess any information.
   - If a field is not present, return null.
   - If origin/destination are not clear US states, return null.
   - Do not infer contact info from external knowledge.
   - Trust the text provided above as the absolute ground truth.

Output Format:
Return ONLY a raw JSON object. Do not include markdown formatting (like ```json ... ```).
{{
  "is_lead": boolean,
  "full_name": string or null,
  "origin_state": string or null,
  "destination_state": string or null,
  "car_details": string or null,
  "phone_found": string or null,
  "email_found": string or null
}}
"""

def enrich_post_with_llm(lead_dict, provider="openai", model=None, api_key=None):
    """
    Enriches a single lead dictionary using the specified LLM provider.
    
    Args:
        lead_dict (dict): The initial lead data (must have 'post_text').
        provider (str): "openai" or "gemini".
        model (str): Model name (e.g., "gpt-4o-mini", "gemini-1.5-flash").
        api_key (str): The API key for the provider.
        
    Returns:
        dict: The updated lead dictionary with LLM-extracted fields.
    """
    if not api_key:
        print(f"[{provider}] No API key provided. Skipping enrichment.")
        return lead_dict

    post_text = lead_dict.get("post_text", "")
    # Metadata string for context
    metadata_parts = []
    if lead_dict.get("posting_date"):
        metadata_parts.append(f"Posted: {lead_dict['posting_date']}")
    if lead_dict.get("source_subreddit"):
        metadata_parts.append(f"Subreddit: {lead_dict['source_subreddit']}")
    if lead_dict.get("full_name"): # Extracted username fallback
        metadata_parts.append(f"Author Username: {lead_dict['full_name']}")
    
    metadata_str = "\n".join(metadata_parts)
    prompt = get_enrichment_prompt(post_text, metadata_str)

    extracted_data = {}

    try:
        if provider == "openai":
            if not OpenAI:
                print("OpenAI library not installed.")
                return lead_dict
            
            client = OpenAI(api_key=api_key)
            # Use default if model not provided
            model_to_use = model if model else "gpt-4o-mini"
            
            completion = client.chat.completions.create(
                model=model_to_use,
                messages=[
                    {"role": "system", "content": "You are a helpful data extraction assistant."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.0
            )
            content = completion.choices[0].message.content
            
        elif provider == "gemini":
            if not genai:
                print("Google Generative AI library not installed.")
                return lead_dict
            
            genai.configure(api_key=api_key)
            model_to_use = model if model else "gemini-1.5-flash"
            gemini_model = genai.GenerativeModel(model_to_use)
            
            response = gemini_model.generate_content(prompt)
            content = response.text
            
        else:
            print(f"Unknown provider: {provider}")
            return lead_dict

        # Parse JSON
        cleaned_json = clean_json_text(content)
        extracted_data = json.loads(cleaned_json)

    except Exception as e:
        print(f"LLM Enrichment Error ({provider}): {e}")
        return lead_dict

    # Merge logic
    # We only update if the LLM found something non-null, or we rely on the LLM's classification
    
    # 1. Check is_lead
    is_lead = extracted_data.get("is_lead", True)
    if not is_lead:
        # Mark as not a lead, but we return the dict. The caller should filter it out.
        lead_dict["is_relevant"] = False
    else:
        lead_dict["is_relevant"] = True

    # 2. Update fields if LLM returned a value (prefer LLM over regex if LLM is confident, 
    # but for safety, maybe we prioritize non-null LLM results)
    
    # Helper to update if new value is better
    def update_if_present(key, new_val):
        if new_val and new_val != "null":
            lead_dict[key] = new_val

    update_if_present("origin_state", extracted_data.get("origin_state"))
    update_if_present("destination_state", extracted_data.get("destination_state"))
    update_if_present("car_details", extracted_data.get("car_details"))
    
    # For name, phone, email, we might have regex results already.
    # If LLM found specific contact info, we can append or replace. 
    # Let's replace if LLM found something distinct, otherwise keep regex.
    # Actually, the prompt says "phone_found".
    
    llm_phone = extracted_data.get("phone_found")
    if llm_phone:
        lead_dict["phone"] = llm_phone
        
    llm_email = extracted_data.get("email_found")
    if llm_email:
        lead_dict["email"] = llm_email

    llm_name = extracted_data.get("full_name")
    # If LLM found a real name, use it. Otherwise keep the username (which is usually in full_name initially).
    # The scraper currently puts author in "full_name".
    # Let's see if LLM returned a real name distinct from username.
    # If LLM returned null, keep existing.
    if llm_name:
        lead_dict["full_name"] = llm_name

    return lead_dict

