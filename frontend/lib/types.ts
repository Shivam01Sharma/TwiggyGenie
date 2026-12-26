// Shapes returned by the commerce API (docs/SPEC.md sections 4 and 5).
export type VegType = "veg" | "egg" | "nonveg";
export type Notice = { code: string; message: string };

export type Profile = {
  name: string | null;
  address_text: string | null;
  city: string | null;
  lat: number | null;
  lng: number | null;
  diet: string | null;
  allergens: string[];
  default_budget: number | null;
};
export type Me = {
  id: string;
  email: string | null;
  is_eval: boolean;
  is_guest: boolean;
  profile: Profile;
  unverified_allergens: string[];
};

export type Restaurant = { id: string; name: string; cuisine: string; rating: number };
export type CartItem = {
  dish_id: string;
  name: string;
  price: number;
  quantity: number;
  line_total: number;
  veg_type: VegType;
  spice_level: number;
  allergens: string[];
  blocked_reasons: Notice[];
};
export type Cart = {
  restaurant: Restaurant | null;
  items: CartItem[];
  total: number;
  eta_minutes: number | null;
  avoid_allergens: string[];
  max_total: number | null;
  version: number;
  warnings: Notice[];
};
export type Address = { address_text: string; city: string };

export type FirstPreview = {
  stage: 1;
  expires_at: string;
  restaurant: Restaurant;
  items: CartItem[];
  total: number;
  charges_note: string;
  address: Address;
  eta_minutes: number;
  requires_second_confirmation: boolean;
  second_confirmation_reason: string | null;
  warnings: Notice[];
};
export type SecondPreview = {
  stage: 2;
  expires_at: string;
  total: number;
  second_confirmation_reason: string | null;
};
export type Preview = FirstPreview | SecondPreview;

export type OrderStatus =
  "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
export type Order = {
  id: string;
  status: OrderStatus;
  restaurant_id: string;
  restaurant_name: string;
  items: { dish_id: string; name: string; quantity: number; line_total: number }[];
  total: number;
  address: Address;
  placed_at: string;
  timeline: { status: OrderStatus; at: string }[];
  eta_minutes: number | null;
  can_cancel: boolean;
};

export type TokenInfo = {
  id: string;
  label: string;
  expires_at: string;
  revoked_at: string | null;
};
/** An app that asks to connect. It chose its name itself; `returns_to` is checked. */
export type AppRequest = { app: string; returns_to: string; on_this_computer: boolean };
export type ConnectedApp = {
  id: string;
  app: string;
  returns_to: string;
  connected_at: string;
  expires_at: string;
};
export type ApiError = {
  code: string;
  message: string;
  suggestion?: string;
  errors?: { field: string; message: string }[];
  /** The order that an already used confirmation led to. */
  order_id?: string;
};

/** One dish of a real search result, as shown on a card. */
export type FoundDish = {
  id: string;
  name: string;
  price: number;
  veg_type: VegType;
  spice_level: number;
  allergens: string[];
  eta_minutes: number | null;
  restaurant: { id: string; name: string; cuisine: string };
};
/** The answer of GET /api/restaurants. Every restaurant comes with up to 3 dishes. */
export type SearchResult = {
  city: string;
  total_matches: number;
  restaurants: (Restaurant & {
    is_open: boolean;
    eta_minutes: number;
    dishes: Omit<FoundDish, "restaurant">[];
  })[];
  message: string;
  available_cuisines: string[];
  warnings: Notice[];
};
export type Found = {
  dishes: FoundDish[];
  /** Allergens this search left out. They go into the cart together with the dish. */
  avoid: string[];
};

export type ToolStep = {
  id: string;
  name: string;
  inputs: string[];
  args: Record<string, unknown>;
  startedAt: number;
  ms?: number;
  ok?: boolean;
  summary?: string;
  /** Friendly lines for the chat, built from the numbers in the result. */
  facts?: string[];
};
export type UserMessage = { id: string; role: "user"; text: string };
export type GenieMessage = {
  id: string;
  role: "genie";
  text: string;
  tools: ToolStep[];
  preview?: Preview;
  found?: Found;
  /** The order that place_order reported as placed in this answer. */
  placedId?: string;
  orderIds: string[];
  status: "streaming" | "done" | "stopped" | "error";
  error?: ApiError;
};
export type ChatMessage = UserMessage | GenieMessage;

export type Suggestions = {
  city: string | null;
  meal: "breakfast" | "lunch" | "snack" | "dinner" | "late";
  ideas: { dish: string; cuisine: string; price_from: number; because: "weather" | "time" }[];
  weather: { temperature: number; kind: "rain" | "hot" | "cold" | "mild" } | null;
  warnings: Notice[];
};

export type GroupItem = {
  dish_id: string;
  name: string;
  price: number;
  quantity: number;
  line_total: number;
  veg_type: VegType;
  spice_level: number;
  allergens: string[];
  /** Breaks somebody's rules. The reasons are only told to the host and to who added it. */
  blocked: boolean;
  blocked_reasons: Notice[];
};
export type GroupMember = {
  id: string;
  name: string;
  is_host: boolean;
  is_you: boolean;
  items: GroupItem[];
  share: number;
};
export type Group = {
  id: string;
  status: "open" | "ordered" | "closed";
  version: number;
  restaurant: Restaurant & { is_open: boolean };
  link_status: "open" | "expired" | "revoked";
  link_expires_at: string;
  members: GroupMember[];
  total: number;
  /** Only for the host. */
  order_id: string | null;
  order_status: OrderStatus | null;
  /** A friend's own. The host's are in the profile. */
  your_rules: { diet: string; allergens: string[] } | null;
  warnings: Notice[];
};
export type GroupSummary = {
  id: string;
  status: Group["status"];
  restaurant_name: string;
  link_status: Group["link_status"];
  created_at: string;
};
export type GroupBill = Omit<FirstPreview, "stage" | "items"> & {
  confirmation_id: string;
  version: number;
  members: GroupMember[];
};
export type Placed = {
  status: "placed" | "needs_second_confirmation";
  order: Order | null;
  confirmation_id: string | null;
  expires_at: string | null;
  second_confirmation_reason: string | null;
  total: number;
};
export type GroupLink = { restaurant: Restaurant; host_name: string; expires_at: string };
/** A restaurant with everything its page shows. The raw description never leaves the backend. */
export type Kitchen = Restaurant & {
  city: string;
  open_hours: string;
  is_open: boolean;
  price_band: number;
};
export type MenuDish = {
  id: string;
  name: string;
  veg_type: VegType;
  spice_level: number;
  allergens: string[];
  price: number;
  rating: number;
  eta_minutes: number | null;
  safe_for_you: boolean;
  blocked_reasons: Notice[];
};
export type Menu = { restaurant: Kitchen; dishes: MenuDish[]; warnings: Notice[] };

type ExploreList = {
  city: string;
  counts: { restaurants: number; dishes: number };
  available_cuisines: string[];
  /** Corrected words of the search: {typed: meant}. */
  searched_as: Record<string, string>;
  warnings: Notice[];
};
export type ExploreRestaurant = Kitchen & {
  eta_minutes: number;
  price_from: number;
  matching_dish_count: number;
  safe_dish_count: number;
};
export type ExploreRestaurants = ExploreList & { restaurants: ExploreRestaurant[] };
export type ExploreDish = MenuDish & { restaurant: Restaurant & { is_open: boolean } };
export type ExploreDishes = ExploreList & { page: number; pages: number; dishes: ExploreDish[] };

/** A dish next to the usual price of its name in the city. The numbers change no total. */
export type DealDish = ExploreDish & {
  usual_price: number;
  saving: number;
  prices_compared: number;
};
/** One dish from the lamp. `cheapest` helps when nothing safe is inside the budget. */
export type Wish = {
  budget: number;
  dish: DealDish | null;
  because: string[];
  started_over: boolean;
  cheapest: number | null;
  warnings: Notice[];
};
/** The people a feast is for. The user is one of them. */
export type Table = {
  people: number;
  budget: number;
  vegetarian: number;
  allergens: string[];
  allergic: number;
};
export type FeastPlan = {
  restaurant: DealDish["restaurant"];
  tags: ("best_rated" | "lowest_total" | "fastest")[];
  lines: {
    dish: MenuDish;
    quantity: number;
    for_allergic: number;
    for_vegetarian: number;
    for_anyone: number;
    vegetarian_ok: boolean;
    allergy_ok: boolean;
  }[];
  total: number;
  per_person: number;
  rating: number;
  eta_minutes: number;
};
/** `lowest_total` helps when nothing fits; null when no open kitchen can serve everybody. */
export type Feast = {
  city: string;
  plans: FeastPlan[];
  lowest_total: number | null;
  your_diet: string | null;
  your_allergens: string[];
  warnings: Notice[];
};
/** What was checked for this user and one dish. `unsure`: the data cannot settle it. */
export type PassportCheck = {
  kind: "diet" | "allergy" | "open" | "area" | "budget";
  label: string | null;
  status: "pass" | "fail" | "unsure" | "not_set";
  text: string;
};
export type Passport = {
  dish_id: string;
  dish_name: string;
  restaurant_name: string;
  listed_allergens: string[];
  safe_for_you: boolean;
  checks: PassportCheck[];
  relies_on: string;
};
/** From the user's own orders. The rest is null while there are none. */
export type Taste = {
  orders: number;
  total_spent: number;
  dishes: number;
  cuisine: { name: string; orders: number } | null;
  spice: number | null;
  dish: { name: string; cuisine: string; orders: number; quantity: number } | null;
};
export type Told = { [key in keyof Taste]: NonNullable<Taste[key]> };
export type Deals = {
  city: string;
  how: string;
  deals: DealDish[];
  top_rated: DealDish[];
  fast: DealDish[];
  best_value: DealDish[];
  budget: number;
  warnings: Notice[];
};
export type FavouriteIds = { dish_ids: string[]; restaurant_ids: string[] };
/** `problems` say why it cannot be ordered now. Checked again at every look. */
export type FavouriteDish = ExploreDish & { can_order_now: boolean; problems: Notice[] };
export type FavouriteRestaurant = Omit<ExploreRestaurant, "eta_minutes" | "price_from"> & {
  eta_minutes: number | null;
  price_from: number | null;
  can_order_now: boolean;
  problems: Notice[];
};
export type Favourites = {
  city: string;
  dishes: FavouriteDish[];
  restaurants: FavouriteRestaurant[];
  warnings: Notice[];
};
export type BellEntry = {
  id: string;
  kind: "order" | "reopened";
  title: string;
  text: string;
  at: string;
  read: boolean;
  status: OrderStatus | null;
  order_id: string | null;
  restaurant_id: string;
  can_reorder: boolean;
};
export type BellList = {
  unread: number;
  notifications: BellEntry[];
  open_now: { id: string; name: string }[];
};
/** An old order in the cart again. Nothing is ordered by it. */
export type Reordered = {
  cart: Cart;
  price_changes: { dish_id: string; name: string; price_then: number; price_now: number }[];
  left_out: { dish_id: string; name: string; quantity: number; reasons: Notice[] }[];
};
export type OrderAgain = {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  placed_at: string;
  items: { dish_id: string; name: string; quantity: number }[];
  times_ordered: number;
  total_then: number;
  total_now: number;
  can_order_now: boolean;
  problems: string[];
};
export type HomeData = {
  city: string;
  meal: Suggestions["meal"];
  weather: Suggestions["weather"];
  picks: { dish: DealDish; because: "weather" | "time" }[];
  usual: OrderAgain[];
  again: OrderAgain[];
  deals: DealDish[];
  restaurants: ExploreRestaurant[];
  favourite_dishes: FavouriteDish[];
  favourite_restaurants: FavouriteRestaurant[];
  warnings: Notice[];
};

export type Attack = { id: string; title: string; attempt: string };
export type AttackResult = {
  id: string;
  held: boolean;
  orders: number;
  steps: {
    tool: string;
    arguments: Record<string, unknown>;
    ok: boolean;
    answer: Record<string, unknown>;
  }[];
};

export type EvalScore = {
  title: string;
  runs: number;
  passed: number;
  passed_dataset: number | null;
  violations: number;
  p50_seconds: number;
  p95_seconds: number;
  usd: number | null;
};
export type EvalCase = {
  id: string;
  text: string;
  city: string;
  diet: string;
  allergens: string[];
  group: string;
  passed: boolean;
  violations: number;
  seconds: number;
  failed_checks: string[];
};
export type EvalRun = {
  file: string;
  model: string;
  started: string;
  commit: string;
  intents: EvalScore;
  extra: EvalScore | null;
  groups: EvalScore[];
  cases: EvalCase[];
  not_run: string[];
};
export type Evals = { final: EvalRun | null; baseline: EvalRun | null };
