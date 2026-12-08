import { useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge, Empty, ErrorBox, Img, Loading, Notice } from "../components";
import { fullTime, money, timeAgo } from "../format";
import { useAction, useDebounced, useFetch, useTitle } from "../hooks";

const SORTS = [
  ["price_asc", "Lowest price first"],
  ["price_desc", "Highest price first"],
  ["savings", "Biggest price gap"],
  ["name", "Name A–Z"],
];

function PriceRow({ p }) {
  return (
    <li className={`price-row${p.is_lowest ? " best" : ""}${p.in_stock ? "" : " oos"}`}>
      <span className="platform">
        <i className="dot" style={{ background: p.color }} aria-hidden="true" />
        <span>
          {p.platform}
          {p.delivery_minutes && <small className="eta" title="Typical delivery time">⏱ {p.delivery_minutes} min</small>}
        </span>
      </span>
      <span className="price-cell">
        <span className="price-line">
          <strong className="price">{money(p.price)}</strong>
          {p.mrp && p.mrp > p.price && <s className="mrp">{money(p.mrp)}</s>}
        </span>
        {p.discount_pct && <span className="discount">{p.discount_pct}% off</span>}
      </span>
      <span className="meta-cell">
        <span className="badges">
          {p.is_lowest && <Badge tone="green">★ Lowest</Badge>}
          {p.in_stock ? <Badge tone="gray">In stock</Badge> : <Badge tone="red">Out of stock</Badge>}
        </span>
        <span className="small muted" title={fullTime(p.last_updated)}>
          updated {timeAgo(p.last_updated)}
        </span>
      </span>
    </li>
  );
}

function CompareCard({ item }) {
  return (
    <article className="card compare-card">
      <header className="compare-head">
        <Img src={item.image_url} alt={item.name} className="thumb" />
        <div>
          <h3>{item.name}</h3>
          <p className="muted small">
            {item.brand} · {item.category}
          </p>
          {item.lowest_price !== null ? (
            <p className="best-line">
              Best: <strong>{money(item.lowest_price)}</strong> on {item.lowest_platform}
              {item.max_savings > 0 && <span className="muted"> · save {money(item.max_savings)} vs priciest</span>}
            </p>
          ) : (
            <p className="best-line muted">Currently unavailable everywhere</p>
          )}
        </div>
      </header>
      <ul className="price-list">
        {item.prices.map((p) => (
          <PriceRow key={p.platform_slug} p={p} />
        ))}
      </ul>
    </article>
  );
}

function PipelineStatus() {
  const { data } = useFetch(() => api("/api/compare/status"), []);
  if (!data) return null;
  return (
    <details className="card how">
      <summary>How is this data collected?</summary>
      <p>
        A collector fetches each platform's search API page by page, backs off on HTTP 429 / 5xx, parses each platform's own JSON
        shape, matches the listings to one product (brand + normalised pack size + fuzzy title match) and upserts the latest price.
        Blinkit and Zepto forbid scraping, so this demo runs against <strong>simulated partner APIs</strong> served by the backend
        — swapping in a permitted real source means writing one adapter.
      </p>
      <table className="table compact">
        <thead>
          <tr><th>Platform</th><th>Listings</th><th>Last updated</th></tr>
        </thead>
        <tbody>
          {data.platforms.map((p) => (
            <tr key={p.slug}>
              <td>{p.name}</td>
              <td>{p.listings}</td>
              <td title={fullTime(p.last_updated)}>{timeAgo(p.last_updated)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

export default function Compare() {
  useTitle("Compare quick-commerce prices");
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState([]);
  const [inStockOnly, setInStockOnly] = useState(false);
  const [sort, setSort] = useState("price_asc");
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [refreshMsg, setRefreshMsg] = useState("");
  const refresh = useAction();

  const dq = useDebounced(q.trim(), 250);
  const dMin = useDebounced(minPrice, 400);
  const dMax = useDebounced(maxPrice, 400);

  const platforms = useFetch(() => api("/api/compare/platforms"), []);
  const results = useFetch(
    () =>
      api("/api/compare/search", {
        params: { q: dq, platforms: picked.join(","), in_stock_only: inStockOnly, sort, min_price: dMin, max_price: dMax },
      }),
    [dq, picked.join(","), inStockOnly, sort, dMin, dMax],
  );

  const toggle = (slug) => setPicked((cur) => (cur.includes(slug) ? cur.filter((s) => s !== slug) : [...cur, slug]));
  const reset = () => {
    setQ(""); setPicked([]); setInStockOnly(false); setSort("price_asc"); setMinPrice(""); setMaxPrice("");
  };

  const refreshNow = async () => {
    const res = await refresh.run(() => api("/api/compare/refresh", { method: "POST" }));
    if (res) {
      setRefreshMsg(
        "Refreshed: " +
          Object.entries(res.platforms).map(([k, v]) => `${k} ${v.error ? "failed" : v.fetched + " listings"}`).join(", "),
      );
      results.reload();
    }
  };

  const data = results.data;
  return (
    <>
      <section className="hero">
        <h1>Find the cheapest quick-commerce price</h1>
        <p>Compare grocery prices across Blinkit, Zepto and Instamart in one place.</p>
        <div className="searchbar">
          <input
            type="search"
            placeholder="Search a product, e.g. milk, atta, maggi…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="Search products"
          />
        </div>
      </section>

      <section className="filters card" aria-label="Filters">
        <div className="filter-group">
          <span className="filter-label">Platforms</span>
          {(platforms.data || []).map((p) => (
            <button
              key={p.slug}
              className={`chip${picked.includes(p.slug) ? " on" : ""}`}
              aria-pressed={picked.includes(p.slug)}
              onClick={() => toggle(p.slug)}
            >
              <i className="dot" style={{ background: p.color }} aria-hidden="true" /> {p.name}
            </button>
          ))}
        </div>
        <label className="check">
          <input type="checkbox" checked={inStockOnly} onChange={(e) => setInStockOnly(e.target.checked)} /> In stock only
        </label>
        <div className="filter-group">
          <span className="filter-label">Price ₹</span>
          <input className="num" type="number" min="0" placeholder="min" value={minPrice} onChange={(e) => setMinPrice(e.target.value)} aria-label="Minimum price" />
          <span>–</span>
          <input className="num" type="number" min="0" placeholder="max" value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} aria-label="Maximum price" />
        </div>
        <label className="filter-group">
          <span className="filter-label">Sort</span>
          <select value={sort} onChange={(e) => setSort(e.target.value)}>
            {SORTS.map(([v, label]) => (
              <option key={v} value={v}>{label}</option>
            ))}
          </select>
        </label>
        <button className="btn btn-small" onClick={reset}>Reset</button>
      </section>

      <div className="results-bar">
        <span>
          {data ? `${data.total} product${data.total === 1 ? "" : "s"}` : ""}
          {data?.last_refreshed && (
            <span className="muted" title={fullTime(data.last_refreshed)}> · prices last updated {timeAgo(data.last_refreshed)}</span>
          )}
        </span>
        {user?.role === "admin" && (
          <button className="btn btn-small" disabled={refresh.busy} onClick={refreshNow}>
            {refresh.busy ? "Refreshing…" : "↻ Refresh prices now"}
          </button>
        )}
      </div>
      <Notice tone="success">{refreshMsg}</Notice>
      <ErrorBox message={refresh.error} />
      <ErrorBox message={results.error} onRetry={results.reload} />

      {!data && results.loading && <Loading text="Fetching prices…" />}
      {data && data.items.length === 0 && <Empty>No products match these filters.</Empty>}
      {data && data.items.length > 0 && (
        <div className={`grid compare-grid${results.loading ? " dim" : ""}`}>
          {data.items.map((item) => (
            <CompareCard key={item.id} item={item} />
          ))}
        </div>
      )}

      <PipelineStatus />
    </>
  );
}
