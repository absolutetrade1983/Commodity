from openai import OpenAI
from config import NVIDIA_API_KEY, NVIDIA_MODEL

def explain_market(snapshot, levels, instrument, timeframe):
    if not NVIDIA_API_KEY:
        raise RuntimeError("NVIDIA_API_KEY is missing in Streamlit Secrets.")
    client = OpenAI(api_key=NVIDIA_API_KEY, base_url="https://integrate.api.nvidia.com/v1")
    prompt = f"""
Analyze this MCX commodity market snapshot for educational, read-only purposes.
Instrument: {instrument}; candle timeframe: {timeframe} minutes.
Technical snapshot: {snapshot}
Reference levels: {levels}
Explain trend, momentum, risks, and what would invalidate the current bias.
Do not invent news, prices, order flow, or certainty. If bias is WAIT, clearly say no trade.
Return concise plain text. Mention these are futures-derived reference levels, not physical spot.
"""
    response = client.chat.completions.create(
        model=NVIDIA_MODEL,
        messages=[{"role": "system", "content": "You are a cautious commodity market analyst. Never guarantee profits."},
                  {"role": "user", "content": prompt}],
        temperature=0.2,
        max_tokens=700,
    )
    return response.choices[0].message.content or "No AI commentary returned."
