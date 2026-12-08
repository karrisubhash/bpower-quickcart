import { Link, useLocation } from "react-router-dom";
import { api } from "../api";
import { Empty, ErrorBox, Loading, Notice, StatusBadge } from "../components";
import { money, shortDate } from "../format";
import { useFetch, useTitle } from "../hooks";

export default function Orders() {
  useTitle("My orders");
  const placed = useLocation().state?.placed;
  const { data, error, loading, reload } = useFetch(() => api("/api/orders"), []);

  return (
    <>
      <h1>My orders</h1>
      {placed && <Notice tone="success">Order #{placed} placed. Each vendor will confirm and ship their own items.</Notice>}
      <ErrorBox message={error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data && data.length === 0 && (
        <Empty>
          <p>You haven't ordered anything yet.</p>
          <Link to="/shop">Browse the marketplace →</Link>
        </Empty>
      )}
      {data?.map((o) => (
        <article className="card order" key={o.id}>
          <header className="order-head">
            <div>
              <strong>Order #{o.id}</strong> <span className="muted small">· {shortDate(o.created_at)}</span>
            </div>
            <div className="row-gap">
              <StatusBadge status={o.status} />
              <strong>{money(o.total_amount)}</strong>
            </div>
          </header>
          <table className="table compact">
            <thead>
              <tr><th>Item</th><th>Vendor</th><th>Qty</th><th>Amount</th><th>Status</th></tr>
            </thead>
            <tbody>
              {o.items.map((i) => (
                <tr key={i.id}>
                  <td>{i.product_name}</td>
                  <td>{i.vendor_name}</td>
                  <td>{i.quantity}</td>
                  <td>{money(i.line_total)}</td>
                  <td><StatusBadge status={i.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          <footer className="order-foot small muted">
            Ship to: {o.shipping_address}
            {o.payment && (
              <span>
                {" · "}Payment: {o.payment.method === "cod" ? "cash on delivery" : "card"} <StatusBadge status={o.payment.status} /> <span title="Payment reference">({o.payment.reference})</span>
                {o.payment.refunded_amount > 0 && ` · refunded ${money(o.payment.refunded_amount)}`}
              </span>
            )}
          </footer>
        </article>
      ))}
    </>
  );
}
