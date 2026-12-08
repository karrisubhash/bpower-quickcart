import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useCart } from "../cart";
import { Empty, ErrorBox, Field } from "../components";
import { money } from "../format";
import { useAction, useTitle } from "../hooks";

export default function Checkout() {
  useTitle("Checkout");
  const { lines, total, clear } = useCart();
  const navigate = useNavigate();
  const [address, setAddress] = useState("");
  const [method, setMethod] = useState("cod");
  const { run, busy, error } = useAction();

  if (lines.length === 0) {
    return (
      <Empty>
        <h2>Nothing to check out</h2>
        <Link to="/shop">Browse the marketplace →</Link>
      </Empty>
    );
  }

  const submit = async (e) => {
    e.preventDefault();
    const order = await run(() =>
      api("/api/orders/checkout", {
        method: "POST",
        body: {
          items: lines.map((l) => ({ product_id: l.product.id, quantity: l.quantity })),
          shipping_address: address.trim(),
          payment_method: method,
        },
      }),
    );
    if (order) {
      clear();
      navigate("/orders", { state: { placed: order.id } });
    }
  };

  return (
    <>
      <h1>Checkout</h1>
      <form className="cart-layout" onSubmit={submit}>
        <div className="card form">
          <h3>Delivery address</h3>
          <Field label="Full address" hint="House / street / city / PIN code">
            <textarea required minLength={8} maxLength={500} rows={4} value={address} onChange={(e) => setAddress(e.target.value)} placeholder="e.g. 12-4-56, Beach Road, Visakhapatnam 530003" />
          </Field>
          <h3>Payment</h3>
          <label className="radio">
            <input type="radio" name="pay" checked={method === "cod"} onChange={() => setMethod("cod")} /> Cash on delivery
          </label>
          <label className="radio">
            <input type="radio" name="pay" checked={method === "mock_card"} onChange={() => setMethod("mock_card")} /> Card (demo gateway — no real charge)
          </label>
          <ErrorBox message={error} />
        </div>
        <aside className="card summary">
          <h3>Summary</h3>
          {lines.map(({ product: p, quantity }) => (
            <div className="summary-row" key={p.id}>
              <span>{p.name} × {quantity}</span>
              <span>{money(p.price * quantity)}</span>
            </div>
          ))}
          <div className="summary-row total"><span>Total</span><strong>{money(total)}</strong></div>
          <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Placing order…" : "Place order"}</button>
          <p className="muted small">Prices and stock are re-checked by the server when you place the order.</p>
        </aside>
      </form>
    </>
  );
}
