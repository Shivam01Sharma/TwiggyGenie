"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useReducer,
  useRef,
  useState,
} from "react";
import { call, errorOf, OFFLINE, readEvents, request, RequestFailed } from "@/lib/api";
import {
  type ChatAction,
  chatReducer,
  type ChatState,
  EMPTY,
  loadChat,
  saveChat,
} from "@/lib/chat-state";
import { isFinal, toolInputs, toolSummary } from "@/lib/format";
import { useHydrated } from "@/lib/hydrated";
import type {
  ApiError,
  Cart,
  FeastPlan,
  FoundDish,
  Order,
  Placed,
  Preview,
  Reordered,
  Table,
} from "@/lib/types";
import { LoginFirst } from "./login-first";

type Genie = {
  chat: ChatState;
  streaming: boolean;
  cart: Cart | null;
  cartBusy: boolean;
  cartError: ApiError | null;
  orders: Record<string, Order>;
  send: (text: string, replaceLast?: boolean) => void;
  stop: () => void;
  newChat: () => void;
  setQuantity: (dishId: string, quantity: number) => Promise<void>;
  /** Adds one from a dish card. Another kitchen's cart is only replaced when `replace` is set. */
  addDish: (dish: FoundDish, avoid: string[], replace: boolean) => Promise<AddResult>;
  /** The yes to a bill outside the chat. The backend may answer that it has to ask again. */
  placeOrder: (confirmationId: string) => Promise<Placed>;
  cancelOrder: (id: string) => Promise<void>;
  /** Puts an old order into the cart. Throws CART_NOT_EMPTY unless `replace` is set. */
  reorder: (id: string, replace: boolean) => Promise<Reordered>;
  addFeast: (table: Table, plan: FeastPlan, replace: boolean) => Promise<void>;
  loadOrders: (limit: number) => Promise<Order[]>;
  invalidatePreview: () => void;
  /** Words that wait in the message box of the chat. They are never sent by themselves. */
  prepared: string;
  prepare: (text: string) => void;
  guest: boolean;
  /** Asks a guest to log in before ordering the "cart", or the group order with this id. */
  askLogin: (order: string) => void;
};
export type AddResult = "added" | "conflict" | ApiError;
const Context = createContext<Genie | null>(null);
/** What the server knew when it made the HTML. */
const AS_SENT = { chat: EMPTY, streaming: false, cart: null, cartError: null, orders: {} };

export function useGenie(): Genie {
  const genie = useContext(Context);
  const hydrated = useHydrated();
  if (!genie) throw new Error("useGenie needs GenieProvider");
  return hydrated ? genie : { ...genie, ...AS_SENT };
}

const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/** Opens the chat stream. A turn that was stopped may still be finishing, so 409 is waited out. */
async function openChat(message: string, conversationId: string | null, signal: AbortSignal) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await request("/api/backend/chat", {
        method: "POST",
        json: { message, ...(conversationId && { conversation_id: conversationId }) },
        signal,
      });
    } catch (error) {
      const busy = error instanceof RequestFailed && error.body.code === "CONVERSATION_BUSY";
      if (!busy || attempt === 15) throw error;
      await pause(2000);
      signal.throwIfAborted();
    }
  }
}

/** Follows one order until it is delivered or cancelled. EventSource reconnects by itself. */
function OrderWatcher({ id, onChange }: { id: string; onChange: (order: Order) => void }) {
  useEffect(() => {
    const source = new EventSource(`/api/backend/orders/${id}/events`);
    source.addEventListener("order_status", (e) => onChange(JSON.parse(e.data)));
    source.addEventListener("done", () => source.close());
    return () => source.close();
  }, [id, onChange]);
  return null;
}

export function GenieProvider({
  userId,
  guest,
  children,
}: {
  userId: string;
  guest: boolean;
  children: React.ReactNode;
}) {
  const [chat, dispatch] = useReducer(chatReducer, EMPTY);
  const [cart, setCart] = useState<Cart | null>(null);
  const [cartBusy, setCartBusy] = useState(false);
  const [cartError, setCartError] = useState<ApiError | null>(null);
  const [orders, setOrders] = useState<Record<string, Order>>({});
  const [prepared, prepare] = useState("");
  const [toOrder, askLogin] = useState<string | null>(null);
  const known = useRef(new Set<string>()); // order ids seen so far
  const running = useRef<AbortController | null>(null);
  const loaded = useRef(false);
  const streaming = chat.messages.at(-1)?.role === "genie" && lastStatus(chat) === "streaming";

  const keepOrders = useCallback((list: Order[]) => {
    for (const order of list) known.current.add(order.id);
    setOrders((old) => ({ ...old, ...Object.fromEntries(list.map((o) => [o.id, o])) }));
  }, []);
  const keepOrder = useCallback((order: Order) => keepOrders([order]), [keepOrders]);

  const loadOrders = useCallback(
    (limit: number) =>
      call<Order[]>(`orders?limit=${limit}`).then((list) => {
        keepOrders(list);
        return list;
      }),
    [keepOrders],
  );
  const loadCart = useCallback(
    () =>
      call<Cart>("cart").then(
        (value) => {
          setCart(value);
          setCartError(null);
        },
        (error) => setCartError(errorOf(error)),
      ),
    [],
  );

  useEffect(() => {
    const saved = loadChat(userId);
    if (saved) dispatch({ type: "load", state: saved });
    loaded.current = true;
    void loadCart();
    loadOrders(10).catch(() => {});
  }, [userId, loadCart, loadOrders]);

  useEffect(() => {
    // Not for every token: a finished or freshly asked message is enough.
    if (loaded.current && !(streaming && lastHasContent(chat))) saveChat(userId, chat);
  }, [userId, chat, streaming]);

  /** After a cut-off turn, the backend may still have placed an order. Find it and show it. */
  const recover = useCallback(async () => {
    for (const wait of [500, 4000, 10_000]) {
      await pause(wait);
      if (running.current) return; // the next message is already on its way
      const before = new Set(known.current);
      const list = await loadOrders(3).catch(() => []);
      const missed = list.filter((order) => !before.has(order.id));
      for (const order of missed) dispatch({ type: "order", id: order.id });
      await loadCart();
      if (missed.length) return;
    }
  }, [loadCart, loadOrders]);

  const send = useCallback(
    async (raw: string, replaceLast = false) => {
      const text = raw.trim();
      if (!text || running.current) return;
      const controller = new AbortController();
      running.current = controller;
      dispatch({ type: "ask", text, id: crypto.randomUUID(), replaceLast });
      let finished = false;

      const handle = (event: string, data: unknown) => {
        const action = toAction(event, data);
        if (event === "cart") setCart(data as Cart);
        if (event === "order_status") keepOrder(data as Order);
        if (event === "done") finished = true;
        // A guest can also type the yes. The backend refuses it like the button.
        if (event === "tool_result" && (data as { error?: ApiError }).error?.code === "LOGIN_REQUIRED")
          askLogin("cart");
        if (action) dispatch(action);
      };
      try {
        let response: Response;
        try {
          response = await openChat(text, chat.conversationId, controller.signal);
        } catch (error) {
          const gone = error instanceof RequestFailed && error.status === 404;
          if (!gone || !chat.conversationId) throw error;
          dispatch({ type: "forget" });
          response = await openChat(text, null, controller.signal);
        }
        for await (const { event, data } of readEvents(response)) handle(event, data);
        if (!finished) throw new Error("the stream ended early");
      } catch (error) {
        if (!controller.signal.aborted) {
          const refused = error instanceof RequestFailed;
          dispatch({ type: "problem", error: refused ? error.body : CUT_OFF });
        }
        dispatch({ type: "end", status: "stopped" });
      } finally {
        running.current = null;
      }
      if (finished) void loadCart();
      else void recover();
    },
    [chat.conversationId, keepOrder, loadCart, recover],
  );

  const stop = useCallback(() => running.current?.abort(), []);
  const newChat = useCallback(() => {
    running.current?.abort();
    dispatch({ type: "load", state: EMPTY });
  }, []);
  const invalidatePreview = useCallback(() => dispatch({ type: "stale" }), []);

  const setQuantity = useCallback(async (dishId: string, quantity: number) => {
    setCartBusy(true);
    setCartError(null);
    try {
      const next =
        quantity > 0
          ? await call<Cart>("cart/items", "POST", { dish_id: dishId, quantity, mode: "set" })
          : await call<Cart>(`cart/items/${dishId}`, "DELETE");
      setCart(next);
      dispatch({ type: "stale" });
    } catch (error) {
      setCartError(errorOf(error));
    } finally {
      setCartBusy(false);
    }
  }, []);

  const addDish = useCallback(async (dish: FoundDish, avoid: string[], replace: boolean) => {
    setCartBusy(true);
    setCartError(null);
    try {
      const body = { dish_id: dish.id, quantity: 1, avoid_allergens: avoid, replace_cart: replace };
      setCart(await call<Cart>("cart/items", "POST", body));
      dispatch({ type: "stale" });
      return "added";
    } catch (error) {
      const problem = errorOf(error);
      return problem.code === "RESTAURANT_CONFLICT" ? "conflict" : problem;
    } finally {
      setCartBusy(false);
    }
  }, []);

  const placeOrder = useCallback(
    async (id: string): Promise<Placed> => {
      const before = new Set(known.current);
      try {
        const answer = await call<Placed>("orders", "POST", { confirmation_id: id });
        if (answer.order) keepOrder(answer.order);
        return answer;
      } catch (error) {
        // The order may exist although its answer was lost, or it was placed in another tab.
        const list = await loadOrders(3).catch(() => []);
        const made = errorOf(error).order_id;
        const order = list.find((o) => (made ? o.id === made : !before.has(o.id)));
        if (!order) throw error;
        return { ...NOTHING_TO_ASK, order, total: order.total };
      } finally {
        dispatch({ type: "stale" }); // a bill in the chat was for the same cart
        void loadCart();
      }
    },
    [keepOrder, loadCart, loadOrders],
  );

  const cancelOrder = useCallback(
    async (id: string) => keepOrder(await call<Order>(`orders/${id}/cancel`, "POST")),
    [keepOrder],
  );

  const reorder = useCallback(async (id: string, replace: boolean) => {
    setCartBusy(true);
    try {
      const done = await call<Reordered>(`orders/${id}/reorder`, "POST", {
        replace_cart: replace,
      });
      setCart(done.cart);
      setCartError(null);
      dispatch({ type: "stale" });
      return done;
    } finally {
      setCartBusy(false);
    }
  }, []);

  /** A planned feast into the cart. Throws CART_NOT_EMPTY until `replace` is a yes. */
  const addFeast = useCallback(async (table: Table, plan: FeastPlan, replace: boolean) => {
    setCartBusy(true);
    try {
      setCart(
        await call<Cart>("feasts/cart", "POST", {
          ...table,
          restaurant_id: plan.restaurant.id,
          items: plan.lines.map((line) => ({ dish_id: line.dish.id, quantity: line.quantity })),
          total: plan.total,
          replace_cart: replace,
        }),
      );
      setCartError(null);
      dispatch({ type: "stale" });
    } finally {
      setCartBusy(false);
    }
  }, []);

  const value = useMemo(
    () => ({
      chat,
      streaming,
      cart,
      cartBusy,
      cartError,
      orders,
      send,
      stop,
      newChat,
      setQuantity,
      addDish,
      placeOrder,
      cancelOrder,
      reorder,
      addFeast,
      loadOrders,
      invalidatePreview,
      prepared,
      prepare,
      guest,
      askLogin,
    }),
    [
      chat,
      streaming,
      cart,
      cartBusy,
      cartError,
      orders,
      send,
      stop,
      newChat,
      setQuantity,
      addDish,
      placeOrder,
      cancelOrder,
      reorder,
      addFeast,
      loadOrders,
      invalidatePreview,
      prepared,
      guest,
    ],
  );
  // Browsers allow about six connections per site, so only the newest orders are followed.
  const followed = Object.values(orders)
    .filter((order) => !isFinal(order))
    .sort((a, b) => b.placed_at.localeCompare(a.placed_at))
    .slice(0, 3);
  return (
    <Context.Provider value={value}>
      {followed.map(({ id }) => (
        <OrderWatcher key={id} id={id} onChange={keepOrder} />
      ))}
      {children}
      <LoginFirst order={toOrder} onClose={() => askLogin(null)} />
    </Context.Provider>
  );
}

const NOTHING_TO_ASK = {
  status: "placed",
  confirmation_id: null,
  expires_at: null,
  second_confirmation_reason: null,
} as const;

const CUT_OFF: ApiError = {
  code: "CUT_OFF",
  message: "The connection to Genie was lost.",
  suggestion: OFFLINE.suggestion,
};

function lastStatus(chat: ChatState) {
  const last = chat.messages.at(-1);
  return last?.role === "genie" ? last.status : null;
}
function lastHasContent(chat: ChatState) {
  const last = chat.messages.at(-1);
  return last?.role === "genie" && (last.text !== "" || last.tools.length > 0);
}

function toAction(event: string, data: unknown): ChatAction | null {
  switch (event) {
    case "token":
      return { type: "token", text: (data as { text: string }).text };
    case "tool_call": {
      const {
        id,
        name,
        arguments: args,
      } = data as {
        id: string;
        name: string;
        arguments: Record<string, unknown>;
      };
      return {
        type: "tool",
        step: { id, name, args, inputs: toolInputs(args), startedAt: Date.now() },
      };
    }
    case "tool_result": {
      const { id, name, ok, result, error } = data as {
        id: string;
        name: string;
        ok: boolean;
        result?: unknown;
        error?: ApiError;
      };
      const summary = ok ? toolSummary(name, result) : (error?.message ?? "Failed");
      const at = Date.now();
      return {
        type: "toolDone",
        id,
        ok,
        summary,
        at,
        ...(ok && { result: { name, body: result } }),
      };
    }
    case "preview":
      return { type: "preview", preview: slim(data as Preview) };
    case "order_status":
      return { type: "order", id: (data as Order).id };
    case "error":
      return { type: "problem", error: data as ApiError };
    case "done":
      return {
        type: "end",
        status: "done",
        conversationId: (data as { conversation_id: string }).conversation_id,
      };
    default:
      return null;
  }
}

/** The page has no use for the confirmation id, so it is not kept. */
function slim(preview: Preview): Preview {
  const copy: Record<string, unknown> = { ...preview };
  delete copy.confirmation_id;
  return copy as unknown as Preview;
}
