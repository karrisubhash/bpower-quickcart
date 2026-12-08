import { useState } from "react";
import { api } from "../api";
import { Badge, Empty, ErrorBox, Img, Loading, Notice, StatusBadge, Tabs } from "../components";
import { money, shortDate } from "../format";
import { useAction, useFetch, useTitle } from "../hooks";

function Overview({ stats }) {
  const cards = [
    ["Customers", stats.customers],
    ["Vendors", `${stats.vendors_total} (${stats.vendors_pending} pending)`],
    ["Products", stats.products],
    ["Orders", stats.orders],
    ["Gross sales", money(stats.gross_sales)],
    ["Platform commission", money(stats.platform_commission)],
  ];
  return (
    <div className="stats">
      {cards.map(([label, value]) => (
        <div className="card stat" key={label}>
          <span className="muted small">{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
    </div>
  );
}

function VendorRow({ v, onChanged }) {
  const [rate, setRate] = useState(v.commission_rate);
  const act = useAction();
  const call = async (fn) => {
    if (await act.run(fn)) onChanged();
  };
  return (
    <tr>
      <td><strong>{v.shop_name}</strong><br /><span className="small muted">{v.description}</span></td>
      <td>{v.owner_name}<br /><span className="small muted">{v.owner_email}</span></td>
      <td>{v.product_count}</td>
      <td><StatusBadge status={v.status} /></td>
      <td>
        <span className="rate">
          <input className="num" type="number" min="0" max="60" step="0.5" value={rate} onChange={(e) => setRate(e.target.value)} aria-label={`Commission rate for ${v.shop_name}`} /> %
          <button className="btn btn-small" disabled={act.busy || Number(rate) === v.commission_rate}
            onClick={() => call(() => api(`/api/admin/vendors/${v.id}/commission`, { method: "PATCH", body: { commission_rate: Number(rate) } }))}>
            Save
          </button>
        </span>
        {act.error && <div className="small error-text">{act.error}</div>}
      </td>
      <td className="actions">
        <button className="btn btn-small btn-primary" disabled={act.busy || v.status === "approved"} onClick={() => call(() => api(`/api/admin/vendors/${v.id}/approve`, { method: "POST" }))}>Approve</button>
        <button className="btn btn-small btn-danger" disabled={act.busy || v.status === "rejected"} onClick={() => call(() => api(`/api/admin/vendors/${v.id}/reject`, { method: "POST" }))}>Reject</button>
      </td>
    </tr>
  );
}

function VendorsTab({ onChanged }) {
  const { data, error, loading, reload } = useFetch(() => api("/api/admin/vendors"), []);
  return (
    <>
      <p className="muted small">New vendors start as <em>pending</em> and cannot sell until approved. The commission rate applies to future orders.</p>
      <ErrorBox message={error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data && (
        <div className="card table-wrap">
          <table className="table">
            <thead><tr><th>Shop</th><th>Owner</th><th>Products</th><th>Status</th><th>Commission</th><th></th></tr></thead>
            <tbody>
              {data.map((v) => <VendorRow key={v.id} v={v} onChanged={() => { reload(); onChanged(); }} />)}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function ProductsTab() {
  const { data, error, loading, reload } = useFetch(() => api("/api/admin/products"), []);
  const act = useAction();
  const [msg, setMsg] = useState("");
  // `params` drops `false`, so send the flag in the URL ourselves for the hide action
  const setActive = async (p, value) => {
    if (await act.run(() => api(`/api/admin/products/${p.id}/active?is_active=${value}`, { method: "PATCH" }))) reload();
  };
  const remove = async (p) => {
    if (!window.confirm(`Delete "${p.name}"?`)) return;
    const res = await act.run(() => api(`/api/admin/products/${p.id}`, { method: "DELETE" }));
    if (res) { setMsg(res.archived ? `"${p.name}" has orders, so it was archived instead.` : "Deleted."); reload(); }
  };
  return (
    <>
      <Notice tone="success">{msg}</Notice>
      <ErrorBox message={error || act.error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data && (
        <div className="card table-wrap">
          <table className="table">
            <thead><tr><th></th><th>Product</th><th>Vendor</th><th>Category</th><th>Price</th><th>Stock</th><th>Visibility</th><th></th></tr></thead>
            <tbody>
              {data.map((p) => (
                <tr key={p.id}>
                  <td><Img src={p.image_url} alt="" className="thumb small-thumb" /></td>
                  <td>{p.name}</td><td>{p.vendor_name}</td><td>{p.category_name}</td><td>{money(p.price)}</td><td>{p.stock}</td>
                  <td>{p.is_active ? <Badge tone="green">Listed</Badge> : <Badge tone="gray">Hidden</Badge>}</td>
                  <td className="actions">
                    <button className="btn btn-small" disabled={act.busy} onClick={() => setActive(p, !p.is_active)}>{p.is_active ? "Hide" : "Show"}</button>
                    <button className="btn btn-small btn-danger" disabled={act.busy} onClick={() => remove(p)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function CategoriesTab() {
  const { data, error, loading, reload } = useFetch(() => api("/api/categories"), []);
  const [name, setName] = useState("");
  const act = useAction();

  const add = async (e) => {
    e.preventDefault();
    if (await act.run(() => api("/api/admin/categories", { method: "POST", body: { name } }))) { setName(""); reload(); }
  };
  const rename = async (c) => {
    const next = window.prompt("New name for this category", c.name);
    if (next && next.trim() && next.trim() !== c.name && (await act.run(() => api(`/api/admin/categories/${c.id}`, { method: "PUT", body: { name: next.trim() } })))) reload();
  };
  const remove = async (c) => {
    if (window.confirm(`Delete category "${c.name}"?`) && (await act.run(() => api(`/api/admin/categories/${c.id}`, { method: "DELETE" })))) reload();
  };

  return (
    <>
      <form className="toolbar" onSubmit={add}>
        <input placeholder="New category name" required minLength={2} maxLength={80} value={name} onChange={(e) => setName(e.target.value)} aria-label="New category name" />
        <button className="btn btn-primary" disabled={act.busy}>Add category</button>
      </form>
      <ErrorBox message={error || act.error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data && (
        <div className="card table-wrap">
          <table className="table">
            <thead><tr><th>Name</th><th>Slug</th><th></th></tr></thead>
            <tbody>
              {data.map((c) => (
                <tr key={c.id}>
                  <td>{c.name}</td><td className="muted">{c.slug}</td>
                  <td className="actions">
                    <button className="btn btn-small" disabled={act.busy} onClick={() => rename(c)}>Rename</button>
                    <button className="btn btn-small btn-danger" disabled={act.busy} onClick={() => remove(c)}>Delete</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

function OrdersTab() {
  const { data, error, loading, reload } = useFetch(() => api("/api/admin/orders"), []);
  return (
    <>
      <ErrorBox message={error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data?.length === 0 && <Empty>No orders yet.</Empty>}
      {data?.map((o) => (
        <article className="card order" key={o.id}>
          <header className="order-head">
            <div><strong>Order #{o.id}</strong> <span className="muted small">· {o.customer_name} · {shortDate(o.created_at)}</span></div>
            <div className="row-gap"><StatusBadge status={o.status} /><strong>{money(o.total_amount)}</strong></div>
          </header>
          <table className="table compact">
            <thead><tr><th>Item</th><th>Vendor</th><th>Qty</th><th>Amount</th><th>Status</th></tr></thead>
            <tbody>
              {o.items.map((i) => (
                <tr key={i.id}><td>{i.product_name}</td><td>{i.vendor_name}</td><td>{i.quantity}</td><td>{money(i.line_total)}</td><td><StatusBadge status={i.status} /></td></tr>
              ))}
            </tbody>
          </table>
          {o.payment && <footer className="order-foot small muted">Payment: {o.payment.method} · <StatusBadge status={o.payment.status} /></footer>}
        </article>
      ))}
    </>
  );
}

function PayoutsTab() {
  const { data, error, loading, reload } = useFetch(() => api("/api/admin/commissions"), []);
  const act = useAction();
  const [result, setResult] = useState(null);
  const run = async () => {
    const res = await act.run(() => api("/api/admin/settlements/run", { method: "POST" }));
    if (res) { setResult(res); reload(); }
  };
  return (
    <>
      <div className="toolbar">
        <p className="muted small grow">
          Each order is split per vendor: <strong>commission = vendor's gross × rate</strong>, payout = gross − commission. Settlement marks
          payouts as paid once a vendor's items in the order are all delivered.
        </p>
        <button className="btn btn-primary" disabled={act.busy} onClick={run}>{act.busy ? "Settling…" : "Run settlement"}</button>
      </div>
      {result && (
        <Notice tone="success">
          Settled {result.settled_count} payout{result.settled_count === 1 ? "" : "s"}: vendors receive {money(result.total_vendor_payout)}, platform keeps {money(result.total_commission)}.
        </Notice>
      )}
      <ErrorBox message={error || act.error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data?.length === 0 && <Empty>No commissions yet — they are created at checkout.</Empty>}
      {data?.length > 0 && (
        <div className="card table-wrap">
          <table className="table">
            <thead><tr><th>Order</th><th>Vendor</th><th>Gross</th><th>Rate</th><th>Commission</th><th>Vendor payout</th><th>Settlement</th></tr></thead>
            <tbody>
              {data.map((c) => (
                <tr key={c.id}>
                  <td>#{c.order_id}</td><td>{c.vendor_name}</td><td>{money(c.gross_amount)}</td><td>{c.commission_rate}%</td>
                  <td>{money(c.commission_amount)}</td><td>{money(c.vendor_payout)}</td><td><StatusBadge status={c.settlement_status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export default function AdminDashboard() {
  useTitle("Admin");
  const [tab, setTab] = useState("overview");
  const stats = useFetch(() => api("/api/admin/stats"), []);
  return (
    <>
      <h1>Admin dashboard</h1>
      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[
          { id: "overview", label: "Overview" },
          { id: "vendors", label: "Vendors", badge: stats.data?.vendors_pending || 0 },
          { id: "products", label: "Products" },
          { id: "categories", label: "Categories" },
          { id: "orders", label: "Orders" },
          { id: "payouts", label: "Commission & payouts" },
        ]}
      />
      <ErrorBox message={stats.error} onRetry={stats.reload} />
      {tab === "overview" && (stats.data ? <Overview stats={stats.data} /> : <Loading />)}
      {tab === "vendors" && <VendorsTab onChanged={stats.reload} />}
      {tab === "products" && <ProductsTab />}
      {tab === "categories" && <CategoriesTab />}
      {tab === "orders" && <OrdersTab />}
      {tab === "payouts" && <PayoutsTab />}
    </>
  );
}
