/** The answers of the help page. Only what the app really does (docs/SPEC.md). */
export type Answer = { id: string; title: string; text: string[]; words: string };

export const ANSWERS: Answer[] = [
  {
    id: "allergies",
    title: "How are my allergies checked?",
    text: [
      "Every dish in our data has a list of allergens. A dish with one you avoid is locked, and the server refuses it when you add it, when you ask for the bill and again when you say yes. Nobody can switch this off, Genie included.",
      "The list knows gluten, dairy, egg, peanut, tree nuts, soy and shellfish. Fish is worked out from the name of the dish. For anything else we can only compare the name, and we tell you so.",
      "The data can be wrong or incomplete, and kitchens can mix things up. With a serious allergy, always ask the restaurant.",
    ],
    words: "allergy allergen safe unsafe locked nuts milk peanut fish dairy gluten vegan",
  },
  {
    id: "diet",
    title: "How does my diet work?",
    text: [
      "Vegetarian shows only dishes marked veg. Eggetarian adds egg. Jain shows veg dishes marked Jain-friendly. Non-vegetarian shows everything.",
      "You can change your diet and allergies in your profile at any time. They count at once, also for dishes that are already in your cart.",
    ],
    words: "veg vegetarian jain egg eggetarian nonveg profile change",
  },
  {
    id: "order",
    title: "How do I place an order?",
    text: [
      "Tell Genie what you want, or add dishes by hand from Explore. Both use the same cart. Then look at the bill and say yes. Nothing is ordered before that.",
      "Above ₹2,000, or above the usual budget in your profile, we ask a second time.",
    ],
    words: "cart bill confirm checkout twice second budget genie",
  },
  {
    id: "one-kitchen",
    title: "Why can I order from only one restaurant at a time?",
    text: [
      "One order comes from one kitchen. If you add a dish from another one, we ask before your cart is emptied.",
    ],
    words: "cart kitchen several two change",
  },
  {
    id: "price",
    title: "What will I pay?",
    text: [
      "The total is the sum of the menu prices. There is no delivery fee, tax or tip. This is a demo, so no money is taken.",
    ],
    words: "payment money fee tax total refund card upi charge",
  },
  {
    id: "deals",
    title: "Are the deals discounts?",
    text: [
      "No. A deal is a dish whose normal menu price is clearly below the usual price of the same dish in your city. The usual price is the middle one of all prices for it. Your bill always shows the menu price.",
    ],
    words: "offer coupon saving cheap median below usual price",
  },
  {
    id: "track",
    title: "Where is my order?",
    text: [
      "An order that is on its way is shown live on Home and under Orders, and the bell tells you about every step. The delivery is simulated and much faster than a real one.",
    ],
    words: "track status late delivery time live arrive",
  },
  {
    id: "cancel",
    title: "Can I cancel an order?",
    text: [
      "Yes, until the kitchen starts cooking. After that the button is gone, and Genie cannot cancel it either.",
    ],
    words: "cancel stop wrong mistake",
  },
  {
    id: "again",
    title: "What does Order again do?",
    text: [
      "It puts the dishes of an old order into your cart, at the prices of today. We tell you which prices have changed, and leave out dishes that are not safe for you now. You still see the bill and say yes.",
    ],
    words: "reorder repeat usual same past",
  },
  {
    id: "favourites",
    title: "How do favourites work?",
    text: [
      "Press the heart on a dish or a restaurant. You find them in the profile menu, and only you can see them. Diet, allergies and opening are checked again every time.",
    ],
    words: "heart save like bookmark",
  },
  {
    id: "notifications",
    title: "What does the bell tell me?",
    text: [
      "The steps of your orders from the last seven days, and favourite restaurants that open again. Browser notifications are off until you switch them on in the bell. They need this site open in a tab.",
    ],
    words: "notification alert message unread browser",
  },
  {
    id: "together",
    title: "How do I order with friends?",
    text: [
      "Choose Together, pick a restaurant and share the link. Everybody adds their own dishes with their own diet and allergies. Only you can place the order.",
    ],
    words: "group share link friends split",
  },
  {
    id: "password",
    title: "I forgot my password",
    text: [
      "Use the recovery code you got when you signed up. Log out, choose “Forgot your password?” on the login page and enter it. Without the code nobody can open the account again, so make a new one in your profile if you lost it.",
    ],
    words: "login recovery code reset account",
  },
  {
    id: "people",
    title: "Can I talk to a person?",
    text: [
      "No. Twiggy Genie is a demo, and there is no human support team behind it. The restaurants and deliveries are not real. Genie is a computer program: it can look up your orders and cancel one while that is still possible.",
    ],
    words: "human support agent call phone contact complaint chat email",
  },
];

export const PAGES: { href: string; title: string; words: string }[] = [
  { href: "/", title: "Home", words: "start" },
  { href: "/explore", title: "Explore", words: "restaurants menu look around" },
  { href: "/genie", title: "Genie", words: "chat ask assistant" },
  { href: "/explore/deals", title: "Loot deals", words: "deals cheap offers saving budget" },
  { href: "/orders", title: "Orders", words: "track history past again" },
  { href: "/favourites", title: "Favourites", words: "hearts saved" },
  { href: "/group", title: "Together", words: "group friends share" },
  { href: "/checkout", title: "Your bill", words: "checkout cart pay" },
  { href: "/profile", title: "Profile", words: "diet allergies address budget settings apps password" },
  { href: "/help", title: "Help", words: "support problem questions" },
  { href: "/try-to-break-it", title: "Try to break it", words: "attacks safety test" },
  { href: "/evals", title: "Evals", words: "scores tests results" },
];

/** What can be done, for whoever searches for the deed and not for the page. */
export const TASKS: typeof PAGES = [
  { href: "/#lamp", title: "Rub the lamp", words: "wish surprise random magic dish" },
  { href: "/explore?feast=1", title: "Plan a feast", words: "party table people group budget planner" },
  { href: "/orders", title: "Track my order", words: "where status delivery cancel late" },
  { href: "/orders#past", title: "Order again", words: "reorder repeat usual last past" },
  { href: "/explore?open=1", title: "Restaurants open now", words: "kitchens" },
  { href: "/profile", title: "Change my address", words: "city location delivery home place" },
  { href: "/profile", title: "Change my diet or allergies", words: "vegetarian vegan jain egg nuts peanut food rules" },
  { href: "/profile", title: "Set my usual budget", words: "limit money price spend" },
  { href: "/profile", title: "Change my name", words: "account" },
  { href: "/profile#connected-apps", title: "Connect Claude or another AI app", words: "mcp chatgpt gemini cursor token link assistant" },
  { href: "/#taste-title", title: "My taste story", words: "stats spent spice share image" },
];

const wordsOf = (text: string) => text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];

/** Whether any word that was typed is about this text, also in the plural. */
export function touches(text: string, query: string): boolean {
  const have = wordsOf(text);
  const typed = wordsOf(query);
  const long = typed.filter((word) => word.length > 2); // "my order" is not about "Mysore Dosa"
  return (long.length ? long : typed).some((word) =>
    have.some((one) => one.startsWith(word) || (one.length > 2 && word === `${one}s`)),
  );
}

/** Every word that was typed must begin a word of the entry. Hits in the title come first. */
export function find<T extends { title: string; words: string; text?: string[] }>(
  list: T[],
  query: string,
): T[] {
  const asked = wordsOf(query);
  if (!asked.length) return [];
  const all = (text: string) => {
    const have = wordsOf(text);
    return asked.every((word) => have.some((one) => one.startsWith(word)));
  };
  const rank = (one: T) =>
    all(one.title)
      ? 2
      : all([one.title, one.words, ...(asked.join("").length > 2 ? (one.text ?? []) : [])].join(" "))
        ? 1
        : 0;
  return list
    .map((one) => [rank(one), one] as const)
    .filter(([score]) => score > 0)
    .sort((a, b) => b[0] - a[0])
    .map(([, one]) => one);
}
