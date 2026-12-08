import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { useCart } from "../cart";
import { Badge, ErrorBox, Img, Loading } from "../components";
import { money } from "../format";
import { useFetch, useTitle } from "../hooks";

export default function ProductDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const cart = useCart();
  const [qty, setQty] = useState(1);
  const [added, setAdded] = useState(false);
  const { data: p, error, loading, reload } = useFetch(() => api(`/api/products/${id}`), [id]);
  useTitle(p?.name);

  if (loading && !p) return <Loading />;
  if (error) {
    return (
      <>
        <ErrorBox message={error} onRetry={reload} />
        <Link to="/shop">← Back to the marketplace</Link>
      </>
    );
  }
  const canBuy = !user || user.role === "customer";
  const max = Math.min(p.stock, 100);

  return (
    <>
      <Link to="/shop" className="small">← Back to the marketplace</Link>
      <div className="detail card">
        <Img src={p.image_url} alt={p.name} className="detail-img" />
        <div className="detail-body">
          <span className="muted small">{p.category_name} · sold by <strong>{p.vendor_name}</strong></span>
          <h1>{p.name}</h1>
          <p className="detail-price">{money(p.price)}</p>
          <p>{p.description || "No description provided."}</p>
          <p>
            {p.in_stock ? (p.stock <= 5 ? <Badge tone="amber">Only {p.stock} left</Badge> : <Badge tone="green">In stock ({p.stock})</Badge>) : <Badge tone="red">Out of stock</Badge>}
          </p>
          {canBuy ? (
            <div className="buy-row">
              <label className="qty">
                Qty
                <input type="number" min="1" max={max} value={qty} disabled={!p.in_stock} onChange={(e) => setQty(Math.max(1, Math.min(max, Number(e.target.value) || 1)))} />
              </label>
              <button
                className="btn btn-primary"
                disabled={!p.in_stock}
                onClick={() => {
                  cart.add(p, qty);
                  setAdded(true);
                }}
              >
                Add to cart
              </button>
              {added && (
                <button className="btn" onClick={() => navigate("/cart")}>
                  View cart →
                </button>
              )}
            </div>
          ) : (
            <p className="muted small">Log in with a customer account to buy.</p>
          )}
        </div>
      </div>
    </>
  );
}
