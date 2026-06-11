from openai import AsyncOpenAI
from app.core.config import settings
from app.schemas.alert_schema import AnomalyAlert
import structlog

logger = structlog.get_logger()
client = AsyncOpenAI(api_key=settings.openai_api_key)


SYSTEM_PROMPT = """You are an expert SRE (Site Reliability Engineer) analyzing application logs.
You receive anomaly alerts with sample log messages and provide:
1. A concise human-readable summary (2-3 sentences)
2. Likely root cause
3. Suggested immediate action

Be specific, technical, and actionable. No fluff."""


async def enrich_alert_with_llm(alert: AnomalyAlert) -> AnomalyAlert:
    """
    GPT-4o se anomaly alert ko human-readable summary se enrich karo.
    
    Yeh 'agentic touch' hai — AI autonomously decide karta hai
    kya hua aur kya karna chahiye.
    """
    if not settings.openai_api_key:
        alert.summary = "LLM enrichment disabled (no API key)"
        return alert
    
    # Context prepare karo
    samples_text = "\n".join(
        f"- {msg}" for msg in alert.sample_messages
    )
    
    user_prompt = f"""
Anomaly Alert Details:
- Service: {alert.source}
- Severity: {alert.severity.upper()}
- Anomaly Score: {alert.anomaly_score:.2f}/1.0
- Affected Logs: {alert.log_count} in last {alert.time_window_minutes} minutes

Sample Anomalous Log Messages:
{samples_text}

Provide:
1. SUMMARY: What is happening?
2. ROOT_CAUSE: Most likely cause?
3. ACTION: What should the engineer do right now?

Format your response as:
SUMMARY: <text>
ROOT_CAUSE: <text>
ACTION: <text>
"""
    
    try:
        response = await client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            max_tokens=400,
            temperature=0.1,  # low temp = consistent, factual output
        )
        
        raw = response.choices[0].message.content.strip()
        
        # Parse structured response
        lines = raw.split("\n")
        summary_lines = []
        action_lines = []
        
        current_section = None
        for line in lines:
            if line.startswith("SUMMARY:"): 
                current_section = "summary"
                summary_lines.append(line.replace("SUMMARY:", "").strip())
            elif line.startswith("ROOT_CAUSE:"):
                current_section = "root_cause"
                summary_lines.append("Root cause: " + line.replace("ROOT_CAUSE:", "").strip())
            elif line.startswith("ACTION:"):
                current_section = "action"
                action_lines.append(line.replace("ACTION:", "").strip())
            elif line.strip() and current_section == "summary":
                summary_lines.append(line.strip())
            elif line.strip() and current_section == "action":
                action_lines.append(line.strip())
        
        alert.summary = " ".join(summary_lines)
        alert.suggested_action = " ".join(action_lines)
        
        logger.info("Alert enriched with LLM", source=alert.source)
        
    except Exception as e:
        logger.error("LLM enrichment failed", error=str(e))
        alert.summary = f"Auto-detected anomaly in {alert.source}. {alert.log_count} unusual log entries found."
        alert.suggested_action = "Investigate logs manually."
    
    return alert
