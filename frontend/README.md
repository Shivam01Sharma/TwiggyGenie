# Twiggy Genie web app

Next.js app over the commerce API. It holds no business rules: every price, limit and guardrail comes from the backend.

```powershell
npm install
npm run dev        # http://localhost:3000, expects the backend on http://127.0.0.1:8000
npm run lint
npm run typecheck
npm run build
```

Settings are listed in `.env.example`. The browser never sees the session token: route handlers keep it in an httpOnly cookie and add it to backend calls.
