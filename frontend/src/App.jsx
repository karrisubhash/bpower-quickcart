import { Link, NavLink, Navigate, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { homeFor, useAuth } from "./auth";
import { useCart } from "./cart";
import { Loading } from "./components";
import AdminDashboard from "./pages/AdminDashboard";
import Cart from "./pages/Cart";
import Checkout from "./pages/Checkout";
import Compare from "./pages/Compare";
import { Login, Register, VendorRegister } from "./pages/AuthPages";
import Orders from "./pages/Orders";
import ProductDetail from "./pages/ProductDetail";
import Shop from "./pages/Shop";
import VendorDashboard from "./pages/VendorDashboard";

function Header() {
  const { user, logout } = useAuth();
  const { count } = useCart();
  const shopper = !user || user.role === "customer";
  const link = ({ isActive }) => (isActive ? "nav-link active" : "nav-link");
  return (
    <header className="topbar">
      <div className="container topbar-inner">
        <Link to="/" className="brand">
          <span aria-hidden="true">🛒</span> QuickCart <b>Hub</b>
        </Link>
        <nav className="nav" aria-label="Main">
          <NavLink to="/" end className={link}>Price compare</NavLink>
          <NavLink to="/shop" className={link}>Marketplace</NavLink>
          {user?.role === "customer" && <NavLink to="/orders" className={link}>My orders</NavLink>}
          {user?.role === "vendor" && <NavLink to="/vendor" className={link}>Vendor dashboard</NavLink>}
          {user?.role === "admin" && <NavLink to="/admin" className={link}>Admin</NavLink>}
        </nav>
        <div className="nav-right">
          {shopper && (
            <Link to="/cart" className="cart-link" aria-label={`Cart, ${count} items`}>
              🧺 Cart{count > 0 && <span className="cart-count">{count}</span>}
            </Link>
          )}
          {user ? (
            <>
              <span className="who small" title={user.email}>{user.full_name} · {user.role}</span>
              <button className="btn btn-small" onClick={logout}>Log out</button>
            </>
          ) : (
            <>
              <Link to="/login" className="btn btn-small">Log in</Link>
              <Link to="/register" className="btn btn-small btn-primary">Sign up</Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}

function Layout() {
  return (
    <>
      <Header />
      <main className="container page">
        <Outlet />
      </main>
      <footer className="footer container small muted">
        QuickCart Hub · B-Power technical assessment build · Platform data on the compare page comes from simulated partner APIs.
      </footer>
    </>
  );
}

// Only lets the listed roles through; sends everyone else to log in (or to their own home).
function RequireRole({ roles, children }) {
  const { user, ready } = useAuth();
  const location = useLocation();
  if (!ready) return <Loading />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (!roles.includes(user.role)) return <Navigate to={homeFor(user)} replace />;
  return children;
}

const NotFound = () => (
  <div className="state empty">
    <h2>Page not found</h2>
    <Link to="/">Back to price comparison</Link>
  </div>
);

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Compare />} />
        <Route path="shop" element={<Shop />} />
        <Route path="shop/:id" element={<ProductDetail />} />
        <Route path="cart" element={<Cart />} />
        <Route path="checkout" element={<RequireRole roles={["customer"]}><Checkout /></RequireRole>} />
        <Route path="orders" element={<RequireRole roles={["customer"]}><Orders /></RequireRole>} />
        <Route path="vendor" element={<RequireRole roles={["vendor"]}><VendorDashboard /></RequireRole>} />
        <Route path="admin" element={<RequireRole roles={["admin"]}><AdminDashboard /></RequireRole>} />
        <Route path="login" element={<Login />} />
        <Route path="register" element={<Register />} />
        <Route path="sell" element={<VendorRegister />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
