import { useState } from "react";
import { api } from "../api";
import { Badge, Empty, ErrorBox, Field, Img, Loading, Notice, StatusBadge, Tabs } from "../components";
import { money, shortDate } from "../format";
import { useAction, useFetch, useTitle } from "../hooks";

const blank = { name: "", description: "", image_url: "", price: "", category_id: "", quantity: "" };

function ProductForm({ initial, categories, onSaved, onCancel }) {
  const editing = Boolean(initial?.id);
  const [form, setForm] = useState(
    initial
      ? { name: initial.name, description: initial.description, image_url: initial.image_url || "", price: initial.price, category_id: initial.category_id, quantity: initial.stock }
      : blank,
  );
  const { run, busy, error } = useAction();
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });

  const submit = async (e) => {
    e.preventDefault();
    const body = {
      name: form.name.trim(),
      description: form.description.trim(),
      image_url: form.image_url.trim() || null,
      price: Number(form.price),
      category_id: Number(form.category_id),
      quantity: Number(form.quantity),
    };
    const saved = await run(() =>
      editing ? api(`/api/vendor/products/${initial.id}`, { method: "PUT", body }) : api("/api/vendor/products", { method: "POST", body }),
    );
    if (saved) onSaved(editing ? "Product updated." : "Product added.");
  };

  return (
    <form className="card form" onSubmit={submit}>
      <h3>{editing ? "Edit product" : "Add a product"}</h3>
      <div className="form-grid">
        <Field label="Name"><input required minLength={2} maxLength={200} {...bind("name")} /></Field>
        <Field label="Category">
          <select required {...bind("category_id")}>
            <option value="">Select…</option>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </Field>
        <Field label="Price (₹)"><input type="number" required min="0.01" step="0.01" {...bind("price")} /></Field>
        <Field label="Stock quantity"><input type="number" required min="0" step="1" {...bind("quantity")} /></Field>
      </div>
      <Field label="Description"><textarea rows={3} maxLength={4000} {...bind("description")} /></Field>
      <Field label="Image URL (optional)"><input type="url" placeholder="https://…" {...bind("image_url")} /></Field>
      <ErrorBox message={error} />
      <div className="row-gap">
        <button className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

function ProductsTab({ approved }) {
  const products = useFetch(() => api("/api/vendor/products"), []);
  const categories = useFetch(() => api("/api/categories"), []);
  const [editing, setEditing] = useState(null); // null | {} (new) | product
  const [msg, setMsg] = useState("");
  const del = useAction();

  const remove = async (p) => {
    if (!window.confirm(`Delete "${p.name}"?`)) return;
    const res = await del.run(() => api(`/api/vendor/products/${p.id}`, { method: "DELETE" }));
    if (res) {
      setMsg(res.archived ? `"${p.name}" has past orders, so it was archived (hidden) instead of deleted.` : "Product deleted.");
      products.reload();
    }
  };

  if (editing) {
    return (
      <ProductForm
        initial={editing.id ? editing : null}
        categories={categories.data || []}
        onCancel={() => setEditing(null)}
        onSaved={(m) => { setEditing(null); setMsg(m); products.reload(); }}
      />
    );
  }

  return (
    <>
      <div className="toolbar">
        <Notice tone="success">{msg}</Notice>
        <button className="btn btn-primary" disabled={!approved} onClick={() => { setMsg(""); setEditing({}); }}>+ Add product</button>
      </div>
      <ErrorBox message={products.error || del.error} onRetry={products.reload} />
      {products.loading && !products.data && <Loading />}
      {products.data?.length === 0 && <Empty>No products yet. {approved ? "Add your first one!" : "You can add products once your shop is approved."}</Empty>}
      {products.data?.length > 0 && (
        <div className="card table-wrap">
          <table className="table">
            <thead><tr><th></th><th>Product</th><th>Category</th><th>Price</th><th>Stock</th><th>Visibility</th><th></th></tr></thead>
            <tbody>
              {products.data.map((p) => (
                <tr key={p.id}>
                  <td><Img src={p.image_url} alt="" className="thumb small-thumb" /></td>
                  <td>{p.name}</td>
                  <td>{p.category_name}</td>
                  <td>{money(p.price)}</td>
                  <td>{p.stock === 0 ? <Badge tone="red">0</Badge> : p.stock}</td>
                  <td>{p.is_active ? <Badge tone="green">Listed</Badge> : <Badge tone="gray">Archived</Badge>}</td>
                  <td className="actions">
                    <button className="btn btn-small" disabled={!approved} onClick={() => { setMsg(""); setEditing(p); }}>Edit</button>
                    <button className="btn btn-small btn-danger" disabled={!approved || del.busy} onClick={() => remove(p)}>Delete</button>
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

const ACTION_LABEL = { confirmed: "Confirm", shipped: "Mark shipped", delivered: "Mark delivered", cancelled: "Cancel" };

function OrdersTab({ approved }) {
  const { data, error, loading, reload } = useFetch(() => api("/api/vendor/orders"), []);
  const act = useAction();

  const move = async (item, status) => {
    if (status === "cancelled" && !window.confirm("Cancel this item? It will be restocked and refunded.")) return;
    const res = await act.run(() => api(`/api/vendor/order-items/${item.id}/status`, { method: "PATCH", body: { status } }));
    if (res) reload();
  };

  return (
    <>
      <p className="muted small">You only see the items of each order that belong to your shop. Update their status as you fulfil them.</p>
      <ErrorBox message={error || act.error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data?.length === 0 && <Empty>No orders yet.</Empty>}
      {data?.length > 0 && (
        <div className="card table-wrap">
          <table className="table">
            <thead><tr><th>Order</th><th>Date</th><th>Item</th><th>Qty</th><th>Amount</th><th>Customer / ship to</th><th>Status</th><th>Next step</th></tr></thead>
            <tbody>
              {data.map((i) => (
                <tr key={i.id}>
                  <td>#{i.order_id}</td>
                  <td>{shortDate(i.created_at)}</td>
                  <td>{i.product_name}</td>
                  <td>{i.quantity}</td>
                  <td>{money(i.line_total)}</td>
                  <td><strong>{i.customer_name}</strong><br /><span className="small muted">{i.shipping_address}</span></td>
                  <td><StatusBadge status={i.status} /></td>
                  <td className="actions">
                    {i.allowed_next.length === 0 && <span className="muted small">—</span>}
                    {i.allowed_next.map((s) => (
                      <button key={s} className={`btn btn-small${s === "cancelled" ? " btn-danger" : ""}`} disabled={!approved || act.busy} onClick={() => move(i, s)}>
                        {ACTION_LABEL[s]}
                      </button>
                    ))}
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

function EarningsTab({ rate }) {
  const { data, error, loading, reload } = useFetch(() => api("/api/vendor/earnings"), []);
  return (
    <>
      <ErrorBox message={error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data && (
        <>
          <div className="stats">
            <div className="card stat"><span className="muted small">Gross sales</span><strong>{money(data.gross)}</strong></div>
            <div className="card stat"><span className="muted small">Platform commission ({rate}%)</span><strong>{money(data.commission)}</strong></div>
            <div className="card stat"><span className="muted small">Your net earnings</span><strong>{money(data.net_payout)}</strong></div>
            <div className="card stat"><span className="muted small">Awaiting payout</span><strong>{money(data.pending_payout)}</strong></div>
            <div className="card stat"><span className="muted small">Paid out</span><strong>{money(data.settled_payout)}</strong></div>
          </div>
          <p className="muted small">
            Earnings per order = items you sold − commission. Cancelled items are removed. A payout is settled by the admin once all
            of your items in an order are delivered.
          </p>
        </>
      )}
    </>
  );
}

export default function VendorDashboard() {
  useTitle("Vendor dashboard");
  const [tab, setTab] = useState("products");
  const profile = useFetch(() => api("/api/vendor/me"), []);
  const p = profile.data;
  const approved = p?.status === "approved";

  return (
    <>
      <div className="dash-head">
        <div>
          <h1>{p?.shop_name || "Vendor dashboard"}</h1>
          {p && <span className="muted small">Commission rate {p.commission_rate}% · </span>}
          {p && <StatusBadge status={p.status} />}
        </div>
      </div>
      <ErrorBox message={profile.error} onRetry={profile.reload} />
      {p && p.status === "pending" && <Notice tone="warn">Your shop is waiting for admin approval. You can look around, but adding products is disabled until it is approved.</Notice>}
      {p && p.status === "rejected" && <Notice tone="error">Your shop application was rejected. Contact the platform admin.</Notice>}
      <Tabs
        active={tab}
        onChange={setTab}
        tabs={[{ id: "products", label: "Products" }, { id: "orders", label: "Orders" }, { id: "earnings", label: "Earnings" }]}
      />
      {p && tab === "products" && <ProductsTab approved={approved} />}
      {p && tab === "orders" && <OrdersTab approved={approved} />}
      {p && tab === "earnings" && <EarningsTab rate={p.commission_rate} />}
    </>
  );
}
