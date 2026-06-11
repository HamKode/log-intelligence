import httpx
from app.core.config import settings
from app.schemas.alert_schema import AnomalyAlert
import structlog

logger = structlog.get_logger()

SEVERITY_COLORS = {
    "low": "#36a64f",       # green
    "medium": "#ff9900",    # orange
    "high": "#e01e5a",      # red
    "critical": "#7c1e3b",  # dark red
}

SEVERITY_EMOJI = {
    "low": "🟡",
    "medium": "🟠",
    "high": "🔴",
    "critical": "💀",
}


async def send_slack_alert(alert: AnomalyAlert, channel: str = "#alerts"):
    """Slack mein formatted anomaly alert bhejo"""
    
    if not settings.slack_bot_token:
        logger.warning("Slack token not configured")
        return False
    
    emoji = SEVERITY_EMOJI.get(alert.severity, "⚠️")
    color = SEVERITY_COLORS.get(alert.severity, "#ff9900")
    
    # Slack Block Kit format (modern, rich formatting)
    payload = {
        "channel": channel,
        "text": f"{emoji} Anomaly detected in `{alert.source}`",
        "attachments": [
            {
                "color": color,
                "blocks": [
                    {
                        "type": "header",
                        "text": {
                            "type": "plain_text",
                            "text": f"{emoji} {alert.severity.upper()} Alert: {alert.source}",
                        }
                    },
                    {
                        "type": "section",
                        "fields": [
                            {"type": "mrkdwn", "text": f"*Service:*\n`{alert.source}`"},
                            {"type": "mrkdwn", "text": f"*Severity:*\n{alert.severity.upper()}"},
                            {"type": "mrkdwn", "text": f"*Anomaly Score:*\n{alert.anomaly_score:.2f}/1.0"},
                            {"type": "mrkdwn", "text": f"*Affected Logs:*\n{alert.log_count} entries"},
                        ]
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": f"*Analysis:*\n{alert.summary or 'Processing...'}",
                        }
                    },
                ]
            }
        ]
    }
    
    # Suggested action add karo
    if alert.suggested_action:
        payload["attachments"][0]["blocks"].append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Suggested Action:*\n{alert.suggested_action}",
            }
        })
    
    # Sample logs add karo
    if alert.sample_messages:
        samples = "\n".join(f"• {msg[:100]}" for msg in alert.sample_messages[:3])
        payload["attachments"][0]["blocks"].append({
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Sample Logs:*\n```{samples}```",
            }
        })
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://slack.com/api/chat.postMessage",
                headers={"Authorization": f"Bearer {settings.slack_bot_token}"},
                json=payload,
                timeout=10.0,
            )
            data = response.json()
            if data.get("ok"):
                logger.info("Slack alert sent", channel=channel, alert_id=alert.alert_id)
                return True
            else:
                logger.error("Slack error", error=data.get("error"))
                return False
    except Exception as e:
        logger.error("Slack send failed", error=str(e))
        return False
