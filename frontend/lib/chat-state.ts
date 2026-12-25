import { toolFacts } from "./format";
import type {
  ApiError,
  ChatMessage,
  Found,
  GenieMessage,
  Preview,
  ToolStep,
  FoundDish,
} from "./types";

export type ChatState = {
  messages: ChatMessage[];
  conversationId: string | null;
  /** The cart or profile changed outside the chat, so the last preview no longer counts. */
  previewStale: boolean;
};
export const EMPTY: ChatState = { messages: [], conversationId: null, previewStale: false };

export type ChatAction =
  | { type: "load"; state: ChatState }
  | { type: "ask"; text: string; id: string; replaceLast: boolean }
  | { type: "token"; text: string }
  | { type: "tool"; step: ToolStep }
  | {
      type: "toolDone";
      id: string;
      ok: boolean;
      summary: string;
      at: number;
      result?: { name: string; body: unknown };
    }
  | { type: "preview"; preview: Preview }
  | { type: "order"; id: string }
  | { type: "problem"; error: ApiError }
  | { type: "end"; status: GenieMessage["status"]; conversationId?: string }
  | { type: "stale" }
  | { type: "forget" };

/** Changes the answer that is being written, which is always the last message. */
function answer(state: ChatState, change: (m: GenieMessage) => Partial<GenieMessage>): ChatState {
  const last = state.messages.at(-1);
  if (last?.role !== "genie") return state;
  return { ...state, messages: [...state.messages.slice(0, -1), { ...last, ...change(last) }] };
}

export function chatReducer(state: ChatState, action: ChatAction): ChatState {
  switch (action.type) {
    case "load":
      return action.state;
    case "ask":
      return {
        ...state,
        previewStale: false,
        messages: [
          ...(action.replaceLast ? state.messages.slice(0, -2) : state.messages),
          { id: `${action.id}-q`, role: "user", text: action.text },
          {
            id: `${action.id}-a`,
            role: "genie",
            text: "",
            tools: [],
            orderIds: [],
            status: "streaming",
          },
        ],
      };
    case "token":
      return answer(state, (m) => ({ text: m.text + action.text }));
    case "tool":
      return answer(state, (m) => ({ tools: [...m.tools, action.step] }));
    case "toolDone":
      return answer(state, (m) => {
        const step = m.tools.find((t) => t.id === action.id);
        const { name, body } = action.result ?? {};
        const facts = action.result && step ? toolFacts(step, body) : undefined;
        const placedId = name === "place_order" ? placedOrder(body) : undefined;
        const found = name === "search_restaurants" && step ? foundDishes(step, body) : undefined;
        return {
          tools: m.tools.map((t) =>
            t.id === action.id
              ? { ...t, ok: action.ok, summary: action.summary, facts, ms: action.at - t.startedAt }
              : t,
          ),
          ...(placedId && { placedId }),
          ...(found?.dishes.length && { found }),
        };
      });
    case "preview":
      return answer(state, () => ({ preview: action.preview }));
    case "order":
      return answer(state, (m) => ({
        orderIds: [...m.orderIds.filter((id) => id !== action.id), action.id],
      }));
    case "problem":
      return answer(state, () => ({ error: action.error }));
    case "end":
      return {
        ...answer(state, (m) => ({ status: m.error ? "error" : action.status })),
        conversationId: action.conversationId ?? state.conversationId,
      };
    case "stale":
      return { ...state, previewStale: true };
    case "forget":
      return { ...state, conversationId: null };
  }
}

/** Only the backend's own answer counts as placed, never the text of the reply. */
function placedOrder(body: unknown): string | undefined {
  const { status, order } = body as { status: string; order: { id: string } | null };
  return status === "placed" ? order?.id : undefined;
}

type SearchResult = { restaurants: (FoundDish["restaurant"] & { dishes: FoundDish[] })[] };

/** The best dish of every restaurant first, then the second ones. */
function foundDishes(step: ToolStep, body: unknown): Found {
  const { restaurants } = body as SearchResult;
  const ranked = restaurants.flatMap((r) => r.dishes.map((dish, rank) => ({ r, dish, rank })));
  ranked.sort((a, b) => a.rank - b.rank);
  return {
    avoid: (step.args.exclude_allergens as string[] | undefined) ?? [],
    dishes: ranked.map(({ r, dish }) => ({
      id: dish.id,
      name: dish.name,
      price: dish.price,
      veg_type: dish.veg_type,
      spice_level: dish.spice_level,
      allergens: dish.allergens,
      eta_minutes: dish.eta_minutes,
      restaurant: { id: r.id, name: r.name, cuisine: r.cuisine },
    })),
  };
}

const key = (userId: string) => `genie-chat:${userId}`;

/** The visible conversation survives a reload of this tab. It never contains tokens. */
export function loadChat(userId: string): ChatState | null {
  try {
    const saved: ChatState | null = JSON.parse(sessionStorage.getItem(key(userId)) ?? "null");
    if (!saved) return null;
    return {
      ...saved,
      messages: saved.messages.map((m) =>
        m.role === "genie" && m.status === "streaming" ? { ...m, status: "stopped" } : m,
      ),
    };
  } catch {
    return null;
  }
}

export function saveChat(userId: string, state: ChatState): void {
  try {
    sessionStorage.setItem(key(userId), JSON.stringify(state));
  } catch {
    // Storage is full or blocked: the chat still works, it just does not survive a reload.
  }
}
