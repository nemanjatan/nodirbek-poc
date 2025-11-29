# Auto Transport Lead Scraper PoC

This tool scrapes Reddit for "live" auto transport leads (users asking to ship cars). It includes a Python script for command-line usage and a Streamlit web app for a friendly UI.

## Features
- **Live Leads**: Scrapes `r/AutoTransport` and `r/moving` for recent posts.
- **Smart Extraction**: Extracts origin/destination states, car details, and contact info using regex heuristics.
- **LLM Enrichment**: Optional integration with OpenAI or Gemini to improve extraction accuracy, normalize data, and filter out irrelevant posts.
- **Configurable**: Adjust keywords and lookback window (default 6 days).
- **Export**: Save leads to CSV.

## Installation

1.  **Prerequisites**: Python 3.7+
2.  **Install Dependencies**:
    ```bash
    pip3 install pandas requests streamlit
    ```
3.  **Optional (for LLM Enrichment)**:
    ```bash
    pip3 install openai google-generativeai
    ```

## Usage

### Option 1: Web UI (Recommended)
Run the Streamlit app for an interactive experience:
```bash
streamlit run auto_leads_poc/app.py
```
- Use the sidebar to configure keywords and recency.
- Enable **"Use LLM Enrichment"** to refine results using AI.
- Click "Scrape Leads" to fetch data.
- Download the results as a CSV.

### Option 2: Command Line
Run the scraper directly:
```bash
python3 auto_leads_poc/scraper.py
```
- This will use default settings (6 days lookback) and save `leads_auto_transport_poc.csv` in the current directory.
- To use LLM enrichment via CLI, set the environment variables:
  ```bash
  OPENAI_API_KEY=sk-... python3 auto_leads_poc/scraper.py
  ```

## Configuration
- **Keywords & Recency**: Can be modified in `auto_leads_poc/scraper.py` or via the Streamlit sidebar.
- **LLM API Keys**:
  - `OPENAI_API_KEY`: For OpenAI models (default: `gpt-4o-mini`).
  - `GEMINI_API_KEY`: For Google Gemini models (default: `gemini-1.5-flash`).

## Deployment on Railway

This app can be deployed on Railway with minimal configuration.

### Prerequisites
1. A [Railway](https://railway.app) account
2. Your project pushed to a Git repository (GitHub, GitLab, or Bitbucket)

### Deployment Steps

1. **Install Railway CLI** (optional, for local setup):
   ```bash
   npm i -g @railway/cli
   ```

2. **Deploy via Railway Dashboard**:
   - Go to [railway.app](https://railway.app) and create a new project
   - Click "New Project" → "Deploy from GitHub repo"
   - Select your repository
   - Railway will automatically detect it's a Python/Streamlit app

3. **Set Environment Variables** (if using LLM enrichment):
   - In your Railway project, go to "Variables"
   - Add `OPENAI_API_KEY` or `GEMINI_API_KEY` if you want to use LLM enrichment
   - These are optional - the app works without them

4. **Deploy**:
   - Railway will automatically build and deploy your app
   - The deployment uses the `Procfile` and `requirements.txt` in the root directory
   - Your app will be available at a Railway-provided URL

### Files for Deployment
- `requirements.txt`: Python dependencies
- `Procfile`: Tells Railway how to run the Streamlit app
- `railway.json`: Railway-specific configuration (optional)

### Notes
- The app will be publicly accessible at the Railway URL
- Environment variables set in Railway will be available to your app
- Railway automatically handles HTTPS and provides a custom domain

## Disclaimer
This is a Proof of Concept (PoC). Extraction accuracy depends on the unstructured text content of posts. Respect Reddit's API terms and rate limits.
The LLM integration is designed to reduce hallucinations by strictly grounding extraction in the post text, but always verify important details.
