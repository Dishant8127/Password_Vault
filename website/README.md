# Password Vault – product website

React + Vite + TypeScript + Tailwind + three.js (react-three-fiber).

```bash
npm install
npm run dev        # http://localhost:5173
npm run build      # output in dist/
```

## Things to edit
- `src/config/site.ts` – GitHub URL, contact e-mail, footer owner name. Empty values are hidden from the page.
- `src/data/productData.ts` – version, installer size, SHA-256, features, pricing plans, FAQ.
- `public/downloads/` – the installer. After every new build, update `sha256` and `fileSizeFormatted`.
- `public/vault_logo.png` / `vault_bump.jpg` – textures used by the 3D vault (made from the logo).

PowerShell to get the checksum: `Get-FileHash .\Password_Vault_Setup.exe -Algorithm SHA256`
