"""Consistent display names for vault service labels."""

_BRAND_NAMES = {
    "instagram": "Instagram", "linkedin": "LinkedIn", "youtube": "YouTube",
    "github": "GitHub", "gitlab": "GitLab", "paypal": "PayPal",
    "whatsapp": "WhatsApp", "ios": "iOS", "macos": "macOS",
    "icloud": "iCloud", "netflix": "Netflix", "spotify": "Spotify",
    "facebook": "Facebook", "twitter": "Twitter", "tiktok": "TikTok",
    "amazon": "Amazon", "gmail": "Gmail", "outlook": "Outlook",
    "discord": "Discord", "slack": "Slack", "reddit": "Reddit",
    "snapchat": "Snapchat", "twitch": "Twitch", "dropbox": "Dropbox",
    "microsoft": "Microsoft", "google": "Google", "apple": "Apple",
    "pinterest": "Pinterest", "tumblr": "Tumblr", "shopify": "Shopify",
    "zoom": "Zoom", "wordpress": "WordPress", "ebay": "eBay",
    "stackoverflow": "Stack Overflow", "bitbucket": "Bitbucket",
    "heroku": "Heroku", "digitalocean": "DigitalOcean",
}


def format_service_name(name: str) -> str:
    """Return a readable service name while preserving common brand casing."""
    if not name:
        return name
    normalized = name.strip()
    key = normalized.lower().replace(" ", "")
    if key in _BRAND_NAMES:
        return _BRAND_NAMES[key]
    return " ".join(part.capitalize() for part in normalized.split())
