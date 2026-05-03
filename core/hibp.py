import hashlib
import urllib.request
import urllib.error

def check_hibp_pwned(password: str) -> int:
    """
    Check if a password has been pwned using HaveIBeenPwned API (k-anonymity).
    Uses built-in urllib to avoid 'requests' dependency.
    Returns the number of times it was found in breaches.
    0 means not found.
    """
    try:
        # 1. SHA-1 hash of the password
        sha1_hash = hashlib.sha1(password.encode('utf-8')).hexdigest().upper()
        prefix = sha1_hash[:5]
        suffix = sha1_hash[5:]

        # 2. Query HIBP API with prefix
        url = f"https://api.pwnedpasswords.com/range/{prefix}"
        
        # Add User-Agent as required by some APIs
        req = urllib.request.Request(url, headers={'User-Agent': 'PasswordVault-App'})
        
        with urllib.request.urlopen(req, timeout=5) as response:
            if response.status != 200:
                return 0
            
            # Read and decode response
            content = response.read().decode('utf-8')

            # 3. Check for suffix in response
            # Response format is "SUFFIX:COUNT" per line
            for line in content.splitlines():
                parts = line.split(':')
                if len(parts) == 2:
                    h, count = parts
                    if h == suffix:
                        return int(count)

        return 0
    except urllib.error.URLError as e:
        # DNS or Network issues - return -1 to signal "Internet Error"
        return -1
    except Exception:
        # Other errors (timeout, etc.)
        return 0
