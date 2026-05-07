import re

# Simple heuristic knowledge base for Password Categories
CATEGORY_KEYWORDS = {
    "Finance": [
        r"\bbank\b", r"\bsbi\b", r"\bhdfc\b", r"\bicici\b", r"\baxis\b", r"\bpaypal\b", 
        r"\bpaytm\b", r"\bwallet\b", r"\bfinance\b", r"\bcard\b", r"\bcredit\b", 
        r"\binvest", r"\bmutual\b", r"\bkotak\b", r"\bchase\b", r"\bwells\b", r"\bupi\b"
    ],
    "Social Media": [
        r"\bfacebook\b", r"\binstagram\b", r"\btwitter\b", r"\blinkedin\b", r"\bsnapchat\b",
        r"\bpinterest\b", r"\breddit\b", r"\btiktok\b", r"\bwhatsapp\b", r"\bdiscord\b", 
        r"\btelegram\b", r"\btinder\b", r"\bbumble\b", r"\bx\.com\b"
    ],
    "Shopping": [
        r"\bamazon\b", r"\bflipkart\b", r"\bmyntra\b", r"\bshop\b", r"\bebay\b", 
        r"\baliexpress\b", r"\balibaba\b", r"\bmeesho\b", r"\bnykaa\b", r"\bstore\b", 
        r"\bcart\b", r"\bzomato\b", r"\bswiggy\b"
    ],
    "Entertainment": [
        r"\bnetflix\b", r"\bprime\b", r"\bspotify\b", r"\bhotstar\b", r"\bdisney\b", 
        r"\byoutube\b", r"\bhulu\b", r"\btwitch\b", r"\bsonyliv\b", r"\bzee5\b", 
        r"\bjiocinema\b", r"\bgame", r"\bsteam\b", r"\bepic\b", r"\bplaystation\b"
    ],
    "Education": [
        r"\budemy\b", r"\bcoursera\b", r"\bschool\b", r"\bcollege\b", r"\buniversity\b", 
        r"\bedx\b", r"\bbyju\b", r"\bvedantu\b", r"\bacademy\b", r"\bstudent\b", 
        r"\blearn\b"
    ],
    "Work": [
        r"\bslack\b", r"\bgithub\b", r"\bgitlab\b", r"\bbitbucket\b", r"\baws\b", 
        r"\bazure\b", r"\bcloudflare\b", r"\bjira\b", r"\batlassian\b", r"\bnotion\b", 
        r"\boffice365\b", r"\badmin\b", r"\bcpanel\b"
    ]
}

def predict_category(service: str, url: str = "") -> str:
    """
    Predicts the category of a password entry based on its service name and URL.
    Returns the predicted category name, or None if no confident match.
    """
    if not service and not url:
        return None
        
    combined_text = f"{service} {url}".lower()
    
    # Calculate match scores for each category
    scores = {cat: 0 for cat in CATEGORY_KEYWORDS}
    
    for category, patterns in CATEGORY_KEYWORDS.items():
        for pattern in patterns:
            # We use search to find if the pattern exists
            matches = len(re.findall(pattern, combined_text))
            if matches > 0:
                # Give higher weight to matches in the service name itself
                service_matches = len(re.findall(pattern, service.lower()))
                scores[category] += (matches * 1) + (service_matches * 2)
                
    # Find the category with the highest score
    best_category = max(scores, key=scores.get)
    
    if scores[best_category] > 0:
        return best_category
        
    return None
