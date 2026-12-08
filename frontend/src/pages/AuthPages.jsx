import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { homeFor, useAuth } from "../auth";
import { ErrorBox, Field } from "../components";
import { useAction, useTitle } from "../hooks";

const DEMO = [
  ["Customer", "customer@quickcart.dev", "Customer@123"],
  ["Vendor (TechNest)", "vendor1@quickcart.dev", "Vendor@123"],
  ["Vendor (pending approval)", "vendor3@quickcart.dev", "Vendor@123"],
  ["Admin", "admin@quickcart.dev", "Admin@123"],
];

function useAfterAuth() {
  const navigate = useNavigate();
  const from = useLocation().state?.from;
  return (user) => navigate(user.role === "customer" && from ? from : homeFor(user), { replace: true });
}

export function Login() {
  useTitle("Log in");
  const { user, login } = useAuth();
  const after = useAfterAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { run, busy, error } = useAction();

  if (user) return <Navigate to={homeFor(user)} replace />;

  const submit = async (e) => {
    e.preventDefault();
    const u = await run(() => login(email.trim(), password));
    if (u) after(u);
  };

  return (
    <div className="auth-wrap">
      <form className="card form auth" onSubmit={submit}>
        <h1>Log in</h1>
        <Field label="Email">
          <input type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        <Field label="Password">
          <input type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <ErrorBox message={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
        <p className="small">No account? <Link to="/register">Sign up</Link> or <Link to="/sell">sell on QuickCart Hub</Link></p>
      </form>
      <aside className="card demo">
        <h3>Demo accounts</h3>
        <p className="muted small">Click to fill in the form.</p>
        {DEMO.map(([label, e, p]) => (
          <button type="button" key={e} className="btn btn-block demo-btn" onClick={() => { setEmail(e); setPassword(p); }}>
            <strong>{label}</strong>
            <span className="small muted">{e}</span>
          </button>
        ))}
      </aside>
    </div>
  );
}

export function Register() {
  useTitle("Sign up");
  const { user, register } = useAuth();
  const after = useAfterAuth();
  const [form, setForm] = useState({ full_name: "", email: "", password: "" });
  const { run, busy, error } = useAction();
  if (user) return <Navigate to={homeFor(user)} replace />;
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });

  return (
    <div className="auth-wrap">
      <form
        className="card form auth"
        onSubmit={async (e) => {
          e.preventDefault();
          const u = await run(() => register({ ...form, email: form.email.trim() }));
          if (u) after(u);
        }}
      >
        <h1>Create an account</h1>
        <Field label="Full name"><input required minLength={2} autoComplete="name" {...bind("full_name")} /></Field>
        <Field label="Email"><input type="email" required autoComplete="email" {...bind("email")} /></Field>
        <Field label="Password" hint="At least 8 characters"><input type="password" required minLength={8} autoComplete="new-password" {...bind("password")} /></Field>
        <ErrorBox message={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Creating…" : "Sign up"}</button>
        <p className="small">Already registered? <Link to="/login">Log in</Link> · Want to sell? <Link to="/sell">Become a vendor</Link></p>
      </form>
    </div>
  );
}

export function VendorRegister() {
  useTitle("Become a vendor");
  const { user, registerVendor } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", shop_name: "", description: "" });
  const { run, busy, error } = useAction();
  if (user) return <Navigate to={homeFor(user)} replace />;
  const bind = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) });

  return (
    <div className="auth-wrap">
      <form
        className="card form auth"
        onSubmit={async (e) => {
          e.preventDefault();
          const u = await run(() => registerVendor({ ...form, email: form.email.trim() }));
          if (u) navigate("/vendor", { replace: true });
        }}
      >
        <h1>Sell on QuickCart Hub</h1>
        <p className="muted small">After you register, an administrator reviews your shop. You can add products once it is approved.</p>
        <Field label="Shop name"><input required minLength={2} maxLength={150} {...bind("shop_name")} /></Field>
        <Field label="About your shop"><textarea rows={3} maxLength={1000} {...bind("description")} /></Field>
        <Field label="Your name"><input required minLength={2} autoComplete="name" {...bind("full_name")} /></Field>
        <Field label="Email"><input type="email" required autoComplete="email" {...bind("email")} /></Field>
        <Field label="Password" hint="At least 8 characters"><input type="password" required minLength={8} autoComplete="new-password" {...bind("password")} /></Field>
        <ErrorBox message={error} />
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Registering…" : "Register my shop"}</button>
      </form>
    </div>
  );
}
