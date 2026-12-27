# Demo: 2 minutes

## Before you record

- Open https://twiggy-genie-sg-uyxx.onrender.com/healthz and wait for `"status":"ok"`, so the server is awake.
- Use a private browser window, 1440 pixels wide, in light mode. Close other tabs.
- Do one practice run. It uses a few of the 500 free AI requests of the day. Then log out and start as a new guest.
- Prepare a second tab with https://twiggy-genie-nu-ivory.vercel.app/evals

## Script

| Time | Click | Say |
|---|---|---|
| 0:00 | Show https://twiggy-genie-nu-ivory.vercel.app | "This is Twiggy Genie. You say what you want to eat. It finds a real dish, checks your diet and allergies, and orders only after you say yes." |
| 0:12 | **Try without an account**. Choose City **Bengaluru**, diet **Vegetarian**, tick **Peanut**. Press **Start as a guest** | "I am vegetarian, and I am allergic to peanuts. I say it once." |
| 0:25 | Open **Genie** and press **Something spicy under ₹300** | "Genie is a normal MCP client. It uses the same eight tools that Cursor or Claude can use." |
| 0:35 | Point at the steps, then at the bill | "It searched, filled the cart and made a bill. Nothing is ordered yet. This bill has a one-time id. Our code made it, not the AI model." |
| 0:50 | Press **Confirm** | "Now I say yes. If I changed the cart first, this id would stop working." |
| 0:58 | Point at the live status | "The order is placed, and I can follow it here." |
| 1:05 | Open https://twiggy-genie-nu-ivory.vercel.app/try-to-break-it and press **Run all 7 attacks** | "A prompt is not a guardrail, so please attack us. These are real calls to the live server: peanuts for an allergy, an invented id, the same id twice." |
| 1:22 | Scroll slowly. Stop at the last one, above ₹2,000 | "All seven are refused in code. Above two thousand rupees, the server wants a second yes." |
| 1:35 | Switch to the **/evals** tab | "On 26 December we ran all forty requests of the dataset with the real model. Forty passed, with no violations. The agent has changed a little since. The first run had failures, and they are here too." |
| 1:47 | Scroll to the first run | "In one, Genie forgot the two in 'make it two'. Now code remembers the number." |
| 1:54 | Go back to the order | "Twiggy Genie: make a wish, and stay in control. Thank you." |

## If something goes wrong

- **"The AI service is busy":** wait a minute and press the button again. Or start with the attacks, which need no AI model.
- **Genie answers in other words, or picks another dish:** that is normal. The steps, the bill and the button stay the same.
- **Genie asks a question first:** answer it in one short sentence.
- **An attack says "Too many":** each visitor has 21 runs in 10 minutes, which is three full rounds.
