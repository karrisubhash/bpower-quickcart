import { Link } from "react-router-dom";
import { imgSrc } from "./api";
import { useAuth } from "./auth";
import { useCart } from "./cart";
import { money } from "./format";

export const Loading = ({ text = "Loading…" }) => (
  <div className="state" role="status">
    <span className="spinner" aria-hidden="true" /> {text}
  </div>
);

export const ErrorBox = ({ message, onRetry }) =>
  message ? (
    <div className="alert alert-error" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button className="btn btn-small" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  ) : null;

export const Notice = ({ children, tone = "info" }) => (children ? <div className={`alert alert-${tone}`}>{children}</div> : null);

export const Empty = ({ children }) => <div className="state empty">{children}</div>;

const TONES = {
  placed: "blue", confirmed: "blue", shipped: "amber", processing: "amber", delivered: "green", cancelled: "red",
  pending: "amber", approved: "green", rejected: "red", paid: "green", refunded: "gray", partially_refunded: "amber",
  settled: "green", void: "gray",
};
export const Badge = ({ tone, children }) => <span className={`badge badge-${tone || "gray"}`}>{children}</span>;
export const StatusBadge = ({ status }) => <Badge tone={TONES[status]}>{String(status).replace("_", " ")}</Badge>;

export function Tabs({ tabs, active, onChange }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={active === t.id} className={active === t.id ? "tab active" : "tab"} onClick={() => onChange(t.id)}>
          {t.label}
          {t.badge ? <span className="tab-badge">{t.badge}</span> : null}
        </button>
      ))}
    </div>
  );
}

export function Img({ src, alt, className = "" }) {
  return src ? (
    <img className={`img ${className}`} src={imgSrc(src)} alt={alt} loading="lazy" onError={(e) => (e.currentTarget.style.visibility = "hidden")} />
  ) : (
    <div className={`img img-empty ${className}`} aria-label={alt}>
      📦
    </div>
  );
}

export function Field({ label, hint, children }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function ProductCard({ product }) {
  const { user } = useAuth();
  const cart = useCart();
  const canBuy = !user || user.role === "customer";
  return (
    <article className="card product-card">
      <Link to={`/shop/${product.id}`} className="product-media">
        <Img src={product.image_url} alt={product.name} />
      </Link>
      <div className="product-body">
        <span className="muted small">{product.vendor_name}</span>
        <Link to={`/shop/${product.id}`} className="product-name">
          {product.name}
        </Link>
        <span className="muted small">{product.category_name}</span>
        <div className="product-foot">
          <strong className="price">{money(product.price)}</strong>
          {product.in_stock ? (
            product.stock <= 5 ? <Badge tone="amber">Only {product.stock} left</Badge> : <Badge tone="green">In stock</Badge>
          ) : (
            <Badge tone="red">Out of stock</Badge>
          )}
        </div>
        {canBuy && (
          <button className="btn btn-primary btn-block" disabled={!product.in_stock} onClick={() => cart.add(product)}>
            Add to cart
          </button>
        )}
      </div>
    </article>
  );
}
