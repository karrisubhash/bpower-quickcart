import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { useCart } from "../cart";
import { Empty, Img } from "../components";
import { money } from "../format";
import { useTitle } from "../hooks";

export default function Cart() {
  useTitle("Cart");
  const { lines, total, setQuantity, remove } = useCart();
  const { user } = useAuth();
  const navigate = useNavigate();

  if (user && user.role !== "customer") return <Empty>Vendor and admin accounts can't place orders.</Empty>;
  if (lines.length === 0) {
    return (
      <Empty>
        <h2>Your cart is empty</h2>
        <Link to="/shop">Browse the marketplace →</Link>
      </Empty>
    );
  }

  // group by vendor so the shopper can see the order will be split between shops
  const vendors = new Set(lines.map((l) => l.product.vendor_id));

  return (
    <>
      <h1>Your cart</h1>
      <div className="cart-layout">
        <div className="card">
          {lines.map(({ product: p, quantity }) => (
            <div className="cart-line" key={p.id}>
              <Img src={p.image_url} alt={p.name} className="thumb" />
              <div className="cart-info">
                <Link to={`/shop/${p.id}`} className="product-name">{p.name}</Link>
                <span className="muted small">Sold by {p.vendor_name} · {money(p.price)} each</span>
              </div>
              <div className="stepper">
                <button className="btn btn-small" onClick={() => setQuantity(p.id, quantity - 1)} disabled={quantity <= 1} aria-label={`Decrease ${p.name}`}>−</button>
                <span aria-live="polite">{quantity}</span>
                <button className="btn btn-small" onClick={() => setQuantity(p.id, quantity + 1)} disabled={quantity >= p.stock} aria-label={`Increase ${p.name}`}>+</button>
              </div>
              <strong className="line-total">{money(p.price * quantity)}</strong>
              <button className="btn btn-small btn-ghost" onClick={() => remove(p.id)} aria-label={`Remove ${p.name}`}>✕</button>
            </div>
          ))}
        </div>
        <aside className="card summary">
          <h3>Order summary</h3>
          <div className="summary-row"><span>Items</span><span>{lines.reduce((n, l) => n + l.quantity, 0)}</span></div>
          <div className="summary-row total"><span>Total</span><strong>{money(total)}</strong></div>
          {vendors.size > 1 && <p className="muted small">This cart has items from {vendors.size} vendors; each ships separately.</p>}
          <button className="btn btn-primary btn-block" onClick={() => navigate(user ? "/checkout" : "/login", { state: { from: "/checkout" } })}>
            {user ? "Proceed to checkout" : "Log in to check out"}
          </button>
        </aside>
      </div>
    </>
  );
}
