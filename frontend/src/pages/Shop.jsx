import { useSearchParams } from "react-router-dom";
import { useEffect, useState } from "react";
import { api } from "../api";
import { Empty, ErrorBox, Loading, ProductCard } from "../components";
import { useDebounced, useFetch, useTitle } from "../hooks";

const SORTS = [
  ["newest", "Newest"],
  ["price_asc", "Price: low to high"],
  ["price_desc", "Price: high to low"],
  ["name", "Name A–Z"],
];

export default function Shop() {
  useTitle("Marketplace");
  const [params, setParams] = useSearchParams();
  const get = (k, d = "") => params.get(k) ?? d;
  const set = (patch) => {
    const next = new URLSearchParams(params);
    Object.entries({ page: "1", ...patch }).forEach(([k, v]) => (v === "" || v === false || v == null ? next.delete(k) : next.set(k, String(v))));
    setParams(next, { replace: true });
  };

  // the search box keeps its own text so typing feels instant; the URL is updated after a pause
  const [text, setText] = useState(get("q"));
  const debounced = useDebounced(text.trim(), 300);
  useEffect(() => {
    if (debounced !== get("q")) set({ q: debounced });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debounced]);

  const categories = useFetch(() => api("/api/categories"), []);
  const query = {
    q: get("q"), category_id: get("category"), sort: get("sort", "newest"), page: get("page", "1"),
    min_price: get("min"), max_price: get("max"), in_stock: get("stock"), page_size: 8,
  };
  const products = useFetch(() => api("/api/products", { params: query }), [params.toString()]);
  const data = products.data;
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1;

  return (
    <>
      <h1>Marketplace</h1>
      <p className="muted">Products from independent vendors. Each vendor ships and fulfils its own items.</p>

      <section className="filters card" aria-label="Filters">
        <input type="search" className="grow" placeholder="Search products…" value={text} onChange={(e) => setText(e.target.value)} aria-label="Search products" />
        <select value={get("category")} onChange={(e) => set({ category: e.target.value })} aria-label="Category">
          <option value="">All categories</option>
          {(categories.data || []).map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
        <input className="num" type="number" min="0" placeholder="min ₹" value={get("min")} onChange={(e) => set({ min: e.target.value })} aria-label="Minimum price" />
        <input className="num" type="number" min="0" placeholder="max ₹" value={get("max")} onChange={(e) => set({ max: e.target.value })} aria-label="Maximum price" />
        <label className="check">
          <input type="checkbox" checked={get("stock") === "true"} onChange={(e) => set({ stock: e.target.checked })} /> In stock
        </label>
        <select value={get("sort", "newest")} onChange={(e) => set({ sort: e.target.value })} aria-label="Sort">
          {SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </section>

      <ErrorBox message={products.error} onRetry={products.reload} />
      {!data && products.loading && <Loading />}
      {data && data.items.length === 0 && <Empty>No products found. Try a different search.</Empty>}
      {data && data.items.length > 0 && (
        <>
          <p className="muted small">{data.total} product{data.total === 1 ? "" : "s"}</p>
          <div className={`grid product-grid${products.loading ? " dim" : ""}`}>
            {data.items.map((p) => <ProductCard key={p.id} product={p} />)}
          </div>
          {pages > 1 && (
            <nav className="pager" aria-label="Pagination">
              <button className="btn btn-small" disabled={data.page <= 1} onClick={() => set({ page: data.page - 1 })}>← Previous</button>
              <span>Page {data.page} of {pages}</span>
              <button className="btn btn-small" disabled={data.page >= pages} onClick={() => set({ page: data.page + 1 })}>Next →</button>
            </nav>
          )}
        </>
      )}
    </>
  );
}
