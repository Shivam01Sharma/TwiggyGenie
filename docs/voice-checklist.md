# Voice checklist

Automated checks use a stand-in for the browser's speech service, so these need a person, a microphone and
speakers. Use Chrome or Edge, on `http://localhost:3000` or the https site.

1. Press the microphone. The browser asks for permission, then "Listening. Speak now" appears.
2. Say "masala dosa under three hundred". The words appear in the box and nothing is sent.
3. Correct a word by hand, then press Send. "Thinking" appears.
4. The answer is read aloud, "Genie is speaking" shows, and prices are read as rupees.
5. Press Stop speaking. The voice stops at once.
6. When the bill is shown, press the microphone and say "yes", then Send. One order is placed.
7. With a new bill, say "yes but make it two". No order is placed until you agree to the new bill.
8. Choose Hindi and say "haan kar do" for a bill. It is written in Hindi letters and places the order.
9. Press Mute replies, ask something by voice, and reload the page. It stays silent.
10. Press the microphone while Genie is speaking. Genie goes quiet before it listens.
11. Block the microphone in the site settings and press it. A message says how to allow it.
12. Open the site in Firefox and press the microphone. A message says it is not supported. Typing works.
13. On a phone, repeat 1 to 6 in Chrome (Android) or Safari (iPhone).
