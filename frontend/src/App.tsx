import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import { api } from "./api";
import type { Transaction, TransactionPage, User, Wallet } from "./api";
import { generateUuidV4 } from "./uuid";

type AuthMode = "login" | "register";
type Notice = { kind: "success" | "error"; message: string };

function formatRupees(amount: string): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  }).format(Number(amount));
}

function formatDate(value: string): string {
  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function getErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

export default function App() {
  const [token, setToken] = useState(
    () => sessionStorage.getItem("payflow_token") ?? "",
  );
  const [user, setUser] = useState<User | null>(null);
  const [wallet, setWallet] = useState<Wallet | null>(null);
  const [transactionPage, setTransactionPage] =
    useState<TransactionPage | null>(null);
  const [loading, setLoading] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [authName, setAuthName] = useState("");
  const [authEmail, setAuthEmail] = useState("");
  const [authPassword, setAuthPassword] = useState("");
  const [topUpAmount, setTopUpAmount] = useState("");
  const [receiverEmail, setReceiverEmail] = useState("");
  const [transferAmount, setTransferAmount] = useState("");
  const [historyPage, setHistoryPage] = useState(1);
  const topUpAttempt = useRef<{ amount: string; key: string } | null>(null);
  const transferAttempt = useRef<{
    receiver: string;
    amount: string;
    key: string;
  } | null>(null);

  const refreshDashboard = useCallback(async (accessToken: string) => {
    const [currentUser, currentWallet, transactions] = await Promise.all([
      api.currentUser(accessToken),
      api.wallet(accessToken),
      api.transactions(accessToken, historyPage),
    ]);
    setUser(currentUser);
    setWallet(currentWallet);
    setTransactionPage(transactions);
  }, [historyPage]);

  useEffect(() => {
    if (!token) return;
    let active = true;
    setLoading(true);
    refreshDashboard(token)
      .catch((error: unknown) => {
        if (!active) return;
        sessionStorage.removeItem("payflow_token");
        setToken("");
        setNotice({ kind: "error", message: getErrorMessage(error) });
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token, refreshDashboard]);

  async function handleAuthentication(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setNotice(null);
    try {
      if (authMode === "register") {
        await api.register({
          full_name: authName,
          email: authEmail,
          password: authPassword,
        });
      }
      const session = await api.login({
        email: authEmail,
        password: authPassword,
      });
      sessionStorage.setItem("payflow_token", session.access_token);
      setToken(session.access_token);
      setUser(session.user);
      setNotice({
        kind: "success",
        message: authMode === "register" ? "Account created." : "Welcome back.",
      });
      await refreshDashboard(session.access_token);
      setAuthPassword("");
    } catch (error) {
      setNotice({ kind: "error", message: getErrorMessage(error) });
    } finally {
      setLoading(false);
    }
  }

  async function handleTopUp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setLoading(true);
    setNotice(null);
    try {
      const attempt =
        topUpAttempt.current?.amount === topUpAmount
          ? topUpAttempt.current
          : { amount: topUpAmount, key: generateUuidV4() };
      topUpAttempt.current = attempt;
      await api.topUp(token, topUpAmount, attempt.key);
      topUpAttempt.current = null;
      setTopUpAmount("");
      await refreshDashboard(token);
      setNotice({ kind: "success", message: "Simulated top-up added." });
    } catch (error) {
      setNotice({ kind: "error", message: getErrorMessage(error) });
    } finally {
      setLoading(false);
    }
  }

  async function handleTransfer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) return;
    setLoading(true);
    setNotice(null);
    try {
      const normalizedEmail = receiverEmail.trim().toLowerCase();
      const attempt =
        transferAttempt.current?.receiver === normalizedEmail &&
        transferAttempt.current.amount === transferAmount
          ? transferAttempt.current
          : {
              receiver: normalizedEmail,
              amount: transferAmount,
              key: generateUuidV4(),
            };
      transferAttempt.current = attempt;
      const result = await api.transfer(
        token,
        normalizedEmail,
        transferAmount,
        attempt.key,
      );
      transferAttempt.current = null;
      setReceiverEmail("");
      setTransferAmount("");
      await refreshDashboard(token);
      setNotice({
        kind: result.status === "review" ? "error" : "success",
        message:
          result.status === "review"
            ? "Transfer submitted for review. No money was moved."
            : "Transfer completed.",
      });
    } catch (error) {
      setNotice({ kind: "error", message: getErrorMessage(error) });
    } finally {
      setLoading(false);
    }
  }

  function signOut() {
    sessionStorage.removeItem("payflow_token");
    setToken("");
    setUser(null);
    setWallet(null);
    setTransactionPage(null);
    setNotice(null);
  }

  if (!token || !user) {
    return (
      <main className="auth-layout">
        <section className="brand-panel">
          <div className="brand-mark">P</div>
          <p className="eyebrow">A wallet, without the real-world risk</p>
          <h1>Money movement, made understandable.</h1>
          <p className="muted">
            Explore a simulated INR wallet with ledger-backed transfers and
            transparent activity.
          </p>
          <div className="demo-note">
            <span aria-hidden="true">ⓘ</span>
            Demo only. No real money, banks, UPI, or payment accounts are used.
          </div>
        </section>
        <section className="auth-card">
          <div className="mobile-brand"><span className="brand-mark">P</span> PayFlow</div>
          <p className="eyebrow">{authMode === "login" ? "YOUR ACCOUNT" : "GET STARTED"}</p>
          <h2>{authMode === "login" ? "Welcome back" : "Create your account"}</h2>
          <p className="muted">
            {authMode === "login"
              ? "Sign in to see your simulated wallet."
              : "Start with a name, email, and password."}
          </p>
          <form onSubmit={handleAuthentication} className="form-stack">
            {authMode === "register" && (
              <label>
                Full name
                <input
                  autoComplete="name"
                  required
                  maxLength={120}
                  value={authName}
                  onChange={(event) => setAuthName(event.target.value)}
                />
              </label>
            )}
            <label>
              Email
              <input
                type="email"
                autoComplete="email"
                required
                value={authEmail}
                onChange={(event) => setAuthEmail(event.target.value)}
              />
            </label>
            <label>
              Password
              <input
                type="password"
                autoComplete={authMode === "login" ? "current-password" : "new-password"}
                minLength={8}
                maxLength={128}
                required
                value={authPassword}
                onChange={(event) => setAuthPassword(event.target.value)}
              />
            </label>
            {notice && <NoticeBanner notice={notice} />}
            <button className="button button-primary" disabled={loading}>
              {loading ? "Please wait..." : authMode === "login" ? "Sign in" : "Create account"}
            </button>
          </form>
          <p className="switch-auth">
            {authMode === "login" ? "New to PayFlow?" : "Already have an account?"}{" "}
            <button
              type="button"
              className="text-button"
              onClick={() => {
                setAuthMode(authMode === "login" ? "register" : "login");
                setNotice(null);
              }}
            >
              {authMode === "login" ? "Create an account" : "Sign in"}
            </button>
          </p>
        </section>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="/" aria-label="PayFlow home">
          <span className="brand-mark">P</span> PayFlow
        </a>
        <div className="account-menu">
          <span className="avatar">{user.full_name.slice(0, 1).toUpperCase()}</span>
          <span className="account-name">{user.full_name}</span>
          <button type="button" className="text-button" onClick={signOut}>Sign out</button>
        </div>
      </header>

      <main className="dashboard">
        <div className="page-heading">
          <div>
            <p className="eyebrow">OVERVIEW</p>
            <h1>Good day, {user.full_name.split(" ")[0]}</h1>
            <p className="muted">Here’s your simulated wallet activity.</p>
          </div>
          <span className="demo-chip"><span /> SIMULATED INR</span>
        </div>

        {notice && <NoticeBanner notice={notice} />}
        {loading && <p className="loading-line">Updating your wallet...</p>}

        <section className="dashboard-grid">
          <article className="balance-card">
            <div className="card-heading">
              <span>Available balance</span>
              <span className="balance-icon">₹</span>
            </div>
            <strong className="balance-value">
              {wallet ? formatRupees(wallet.balance) : "—"}
            </strong>
            <p>Dummy funds for product demonstration only.</p>
          </article>

          <section className="panel action-panel">
            <div className="panel-title">
              <span className="panel-icon mint">＋</span>
              <div><h2>Add demo funds</h2><p>Simulated money only</p></div>
            </div>
            <form onSubmit={handleTopUp} className="form-stack">
              <label>
                Amount (INR)
                <input
                  type="number"
                  min="0.01"
                  max="999999999999.99"
                  step="0.01"
                  required
                  value={topUpAmount}
                  onChange={(event) => setTopUpAmount(event.target.value)}
                  placeholder="0.00"
                />
              </label>
              <button className="button button-secondary" disabled={loading}>Add funds</button>
            </form>
          </section>

          <section className="panel action-panel">
            <div className="panel-title">
              <span className="panel-icon lavender">↗</span>
              <div><h2>Send money</h2><p>Transfer to another PayFlow user</p></div>
            </div>
            <form onSubmit={handleTransfer} className="form-stack">
              <label>
                Recipient email
                <input
                  type="email"
                  required
                  value={receiverEmail}
                  onChange={(event) => setReceiverEmail(event.target.value)}
                  placeholder="name@example.com"
                />
              </label>
              <label>
                Amount (INR)
                <input
                  type="number"
                  min="0.01"
                  max="999999999999.99"
                  step="0.01"
                  required
                  value={transferAmount}
                  onChange={(event) => setTransferAmount(event.target.value)}
                  placeholder="0.00"
                />
              </label>
              <button className="button button-primary" disabled={loading}>Review and send</button>
            </form>
          </section>
        </section>

        <section className="panel history-panel">
          <div className="history-heading">
            <div><h2>Recent activity</h2><p>Wallet top-ups and transfers</p></div>
            <span className="history-count">{transactionPage?.total ?? 0} items</span>
          </div>
          <TransactionTable items={transactionPage?.items ?? []} currentEmail={user.email} />
          <div className="pagination">
            <button
              type="button"
              className="button button-quiet"
              disabled={historyPage <= 1 || loading}
              onClick={() => setHistoryPage((current) => Math.max(current - 1, 1))}
            >
              Previous
            </button>
            <span>Page {transactionPage?.page ?? historyPage}</span>
            <button
              type="button"
              className="button button-quiet"
              disabled={!transactionPage || historyPage * transactionPage.page_size >= transactionPage.total || loading}
              onClick={() => setHistoryPage((current) => current + 1)}
            >
              Next
            </button>
          </div>
        </section>
        <footer className="page-footer">
          PayFlow is a learning simulation. No real financial services are connected.
        </footer>
      </main>
    </div>
  );
}

function NoticeBanner({ notice }: { notice: Notice }) {
  return <div className={`notice notice-${notice.kind}`} role="status">{notice.message}</div>;
}

function TransactionTable({
  items,
  currentEmail,
}: {
  items: Transaction[];
  currentEmail: string;
}) {
  if (items.length === 0) {
    return (
      <div className="empty-state">
        <span className="empty-icon">↗</span>
        <strong>No activity yet</strong>
        <p>When you add demo funds or send a transfer, it will appear here.</p>
      </div>
    );
  }
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr><th>Activity</th><th>Counterparty</th><th>Date</th><th>Status</th><th className="align-right">Amount</th></tr>
        </thead>
        <tbody>
          {items.map((item) => {
            const incoming = item.receiver_email.toLowerCase() === currentEmail.toLowerCase();
            const completed = item.status === "completed";
            const counterparty = item.kind === "top_up"
              ? "Simulated top-up"
              : incoming
                ? item.sender_email ?? "PayFlow user"
                : item.receiver_email;
            const activityLabel =
              item.kind === "top_up"
                ? "Wallet top-up"
                : completed
                  ? incoming
                    ? "Received"
                    : "Transfer sent"
                  : `Transfer ${item.status}`;
            const activityIcon =
              item.kind === "top_up" ? "＋" : !completed ? "•" : incoming ? "↓" : "↑";
            const activityDirection =
              completed ? (incoming ? "incoming" : "outgoing") : "";
            const amountPrefix = completed ? (incoming ? "+" : "−") : "";
            const amountTone = completed ? (incoming ? "amount-in" : "amount-out") : "";
            return (
              <tr key={item.id}>
                <td><span className={`activity-icon ${activityDirection}`}>{activityIcon}</span>{activityLabel}</td>
                <td className="counterparty">{counterparty}</td>
                <td className="date-cell">{formatDate(item.created_at)}</td>
                <td><span className={`status-pill status-${item.status}`}>{item.status}</span></td>
                <td className={`align-right amount-cell ${amountTone}`}>
                  {amountPrefix}{formatRupees(item.amount)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
