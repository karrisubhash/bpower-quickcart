import { createContext, useContext, useEffect, useMemo, useState } from "react";

// The cart lives in the browser (localStorage) until checkout; the server re-checks price and
// stock at checkout, so a stale cart can never buy something cheaper or out of stock.
const KEY = "qc_cart";
const CartContext = createContext(null);
export const useCart = () => useContext(CartContext);

const load = () => {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || [];
  } catch {
    return [];
  }
};

export function CartProvider({ children }) {
  const [lines, setLines] = useState(load);

  useEffect(() => localStorage.setItem(KEY, JSON.stringify(lines)), [lines]);

  const value = useMemo(() => {
    const clamp = (product, qty) => Math.max(1, Math.min(qty, product.stock, 100));
    return {
      lines,
      count: lines.reduce((n, l) => n + l.quantity, 0),
      total: lines.reduce((sum, l) => sum + l.product.price * l.quantity, 0),
      add: (product, qty = 1) =>
        setLines((cur) => {
          const found = cur.find((l) => l.product.id === product.id);
          if (found) return cur.map((l) => (l === found ? { product, quantity: clamp(product, l.quantity + qty) } : l));
          return [...cur, { product, quantity: clamp(product, qty) }];
        }),
      setQuantity: (id, qty) =>
        setLines((cur) => cur.map((l) => (l.product.id === id ? { ...l, quantity: clamp(l.product, qty) } : l))),
      remove: (id) => setLines((cur) => cur.filter((l) => l.product.id !== id)),
      clear: () => setLines([]),
    };
  }, [lines]);

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}
