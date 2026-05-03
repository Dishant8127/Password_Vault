const SERVER_URL = 'http://127.0.0.1:54321';

document.addEventListener('DOMContentLoaded', async () => {
  const statusEl = document.getElementById('status');
  const listEl = document.getElementById('credentials-list');

  try {
    // Check if vault is unlocked
    const statusRes = await fetch(`${SERVER_URL}/status`);
    const statusData = await statusRes.json();

    if (statusData.status === 'locked') {
      statusEl.innerHTML = '<div class="locked-msg">🔒 Vault is locked.<br>Please unlock the PasswordVault app.</div>';
      return;
    }

    // Get current tab URL
    let [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (!tab || !tab.url) {
      statusEl.textContent = 'Could not read current URL.';
      return;
    }

    statusEl.textContent = 'Searching vault for: ' + new URL(tab.url).hostname;

    // Fetch credentials
    const reqRes = await fetch(`${SERVER_URL}/api/get-credentials`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url: tab.url })
    });

    if (!reqRes.ok) {
      throw new Error('Vault access denied or server error.');
    }

    const reqData = await reqRes.json();
    const creds = reqData.credentials || [];

    if (creds.length === 0) {
      statusEl.textContent = 'No matching passwords found for this site.';
      return;
    }

    statusEl.textContent = `Found ${creds.length} matching account(s).`;

    // Render cards
    creds.forEach(cred => {
      const card = document.createElement('div');
      card.className = 'cred-card';
      
      const title = document.createElement('div');
      title.className = 'cred-title';
      title.textContent = cred.service || 'Unknown Service';
      
      const login = document.createElement('div');
      login.className = 'cred-login';
      login.textContent = cred.login || 'No Username';

      const btn = document.createElement('button');
      btn.className = 'btn';
      btn.textContent = 'Auto-Fill';
      btn.onclick = () => fillCredentials(tab.id, cred.login, cred.password);

      card.appendChild(title);
      card.appendChild(login);
      card.appendChild(btn);
      listEl.appendChild(card);
    });

  } catch (err) {
    statusEl.innerHTML = '<div class="locked-msg">❌ Cannot connect to local vault.<br>Make sure PasswordVault is running.</div>';
    console.error(err);
  }
});

function fillCredentials(tabId, username, password) {
  chrome.scripting.executeScript({
    target: { tabId: tabId },
    func: (user, pass) => {
      // Very basic auto-fill heuristic
      const inputs = Array.from(document.querySelectorAll('input'));
      
      let userField = null;
      let passField = null;

      // Find password field first
      for (const input of inputs) {
        if (input.type && input.type.toLowerCase() === 'password') {
          passField = input;
          break;
        }
      }

      // Find text/email field before password field
      if (passField) {
        for (const input of inputs) {
          if (input === passField) break;
          const type = (input.type || '').toLowerCase();
          if (type === 'text' || type === 'email' || type === '') {
            userField = input;
            // Keep looking to find the closest one to the password field
          }
        }
      } else {
        // Just try to find likely username field if no password field
        userField = document.querySelector('input[type="email"], input[type="text"], input[name*="user"], input[name*="login"]');
      }

      if (userField) {
        userField.value = user;
        userField.dispatchEvent(new Event('input', { bubbles: true }));
        userField.dispatchEvent(new Event('change', { bubbles: true }));
      }

      if (passField) {
        passField.value = pass;
        passField.dispatchEvent(new Event('input', { bubbles: true }));
        passField.dispatchEvent(new Event('change', { bubbles: true }));
      }
    },
    args: [username, password]
  });
  window.close(); // Close popup
}
