import streamlit as st
import pandas as pd
import os
from scraper import scrape_leads, KEYWORDS, LAST_DAYS

# Set page config
st.set_page_config(
    page_title="Auto Transport Lead Scraper",
    page_icon="🚛",
    layout="wide"
)

# Title and Description
st.title("🚛 Auto Transport Lead Scraper PoC")
st.markdown("""
This tool scrapes Reddit for **live** auto transport leads.
Adjust the filters in the sidebar and click **Scrape Leads** to start.
""")

# Sidebar Configuration
st.sidebar.header("Configuration")

# 1. Keywords
st.sidebar.subheader("Keywords")
keywords_input = st.sidebar.text_area(
    "Enter keywords (one per line)",
    value="\n".join(KEYWORDS),
    height=150
)
keywords_list = [k.strip() for k in keywords_input.split('\n') if k.strip()]

# 2. Recency
st.sidebar.subheader("Recency")
days_lookback = st.sidebar.slider(
    "Lookback Window (Days)",
    min_value=1,
    max_value=30,
    value=LAST_DAYS
)

# 3. LLM Enrichment
st.sidebar.subheader("Enrichment (Optional)")
use_llm = st.sidebar.checkbox("Use LLM Enrichment", value=False, help="Use AI to better extract details and filter irrelevant posts.")

llm_provider = "openai"
llm_model_name = ""
llm_api_key = None

if use_llm:
    llm_provider = st.sidebar.selectbox("LLM Provider", ["openai", "gemini"])
    
    # Default models
    default_model = "gpt-4o-mini" if llm_provider == "openai" else "gemini-1.5-flash"
    llm_model_name = st.sidebar.text_input("Model Name", value=default_model)
    
    # API Key Handling
    env_var_name = "OPENAI_API_KEY" if llm_provider == "openai" else "GEMINI_API_KEY"
    env_key = os.environ.get(env_var_name)
    
    if env_key:
        st.sidebar.success(f"✅ {env_var_name} found in environment.")
        llm_api_key = env_key
    else:
        llm_api_key = st.sidebar.text_input(f"Enter {llm_provider.title()} API Key", type="password")
        if not llm_api_key:
            st.sidebar.warning(f"Please provide an API key for {llm_provider.title()}.")

# 4. Scrape Button
scrape_btn = st.sidebar.button("🚀 Scrape Leads", type="primary")

# Main Content Area
if scrape_btn:
    with st.spinner(f"Scraping leads from the last {days_lookback} days..."):
        try:
            # Run the scraper
            df = scrape_leads(
                keywords=keywords_list, 
                last_days=days_lookback,
                use_llm=use_llm,
                llm_provider=llm_provider,
                llm_model=llm_model_name,
                llm_api_key=llm_api_key
            )
            
            if not df.empty:
                st.success(f"Found {len(df)} leads!")
                
                # Display Data
                st.subheader("Live Leads")
                st.dataframe(
                    df,
                    column_config={
                        "source_url": st.column_config.LinkColumn("Link"),
                        "posting_date": st.column_config.DatetimeColumn("Posted", format="D MMM, HH:mm"),
                        "post_text": st.column_config.TextColumn("Post Preview", width="medium"),
                    },
                    use_container_width=True,
                    hide_index=True
                )
                
                # Download Button
                csv = df.to_csv(index=False).encode('utf-8')
                st.download_button(
                    label="📥 Download CSV",
                    data=csv,
                    file_name='auto_transport_leads.csv',
                    mime='text/csv',
                )
            else:
                st.warning("No leads found matching your criteria. Try increasing the lookback window or adding more keywords.")
                
        except Exception as e:
            st.error(f"An error occurred: {e}")

else:
    st.info("👈 Configure settings in the sidebar and click 'Scrape Leads' to begin.")

# Footer
st.markdown("---")
st.markdown("*Proof of Concept for Auto Transport Lead Generation*")
