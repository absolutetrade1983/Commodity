from openai import OpenAI
from config import NVIDIA_API_KEY, NVIDIA_MODEL

def explain_market(snapshot, levels, instrument, timeframe, price_action=None, oi_analysis=None, iv_analysis=None, news_items=None):
    if not NVIDIA_API_KEY:
        raise RuntimeError("NVIDIA_API_KEY is missing in Streamlit Secrets.")
    client = OpenAI(api_key=NVIDIA_API_KEY, base_url="https://integrate.api.nvidia.com/v1")
    prompt = f"""
Analyze this MCX commodity market for educational, read-only purposes.
Instrument: {instrument}; candle timeframe: {timeframe} minutes.
Technical snapshot: {snapshot}
Reference levels: {levels}
Price action: {price_action or "Not supplied"}
Open interest analysis: {oi_analysis or "Not supplied"}
Options IV analysis: {iv_analysis or "Not supplied"}
Recent news items (titles and publishers supplied by feed; do not add stories): {news_items or "No news supplied"}
Explain trend, structure, momentum, OI positioning, IV context, news risks, and what would invalidate the bias.
Do not invent news, prices, OI, IV, order flow, or certainty. Explicitly label missing data as unavailable.
Do not treat PCR, OI buildup, IV, or a headline alone as a trade signal. If evidence conflicts, say WAIT / mixed.
Return concise plain text. These are futures-derived reference levels, not physical spot quotes.
"""
    response = client.chat.completions.create(
        model=NVIDIA_MODEL,
        messages=[
            {"role": "system", "content": "You are a cautious MCX commodity analyst. Use only supplied evidence. Never guarantee profits or invent missing market/news data."},
            {"role": "user", "content": prompt}
        ],
        temperature=0.2,
        max_tokens=1000,
    )
    return response.choices[0].message.content or "No AI commentary returned."
