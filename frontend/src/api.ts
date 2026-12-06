export interface User {
  id: string;
  full_name: string;
  email: string;
  created_at: string;
}

export interface AuthSession {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Wallet {
  id: string;
  currency: "INR";
  balance: string;
  created_at: string;
}

export interface Transaction {
  id: string;
  kind: "transfer" | "top_up";
  sender_email: string | null;
  receiver_email: string;
  amount: string;
  currency: "INR";
  status: "completed" | "review" | "blocked" | "failed";
  fraud_decision: "allow" | "review" | "block" | null;
  created_at: string;
}

export interface TransactionPage {
  items: Transaction[];
  page: number;
  page_size: number;
  total: number;
}

const authApiUrl = import.meta.env.VITE_AUTH_API_URL ?? "http://localhost:8000";
const transactionApiUrl =
  import.meta.env.VITE_TRANSACTION_API_URL ?? "http://localhost:8001";

async function request<T>(
  baseUrl: string,
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), 12_000);
  try {
    const response = await fetch(`${baseUrl}${path}`, {
      ...options,
      signal: controller.signal,
      headers: {
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...options.headers,
      },
    });
    let payload: unknown;
    try {
      payload = await response.json();
    } catch (error) {
      if (controller.signal.aborted) throw error;
      payload = null;
    }
    if (!response.ok) {
      const detail =
        typeof payload === "object" &&
        payload !== null &&
        "detail" in payload
          ? payload.detail
          : "Request failed";
      if (typeof detail === "string") {
        throw new Error(detail);
      }
      if (typeof detail === "object" && detail !== null && "message" in detail) {
        throw new Error(String(detail.message));
      }
      throw new Error("Request failed. Please try again.");
    }
    return payload as T;
  } catch (error) {
    if (controller.signal.aborted) {
      throw new Error(
        "Request timed out. Check that the services and database are running.",
      );
    }
    throw error;
  } finally {
    window.clearTimeout(timeoutId);
  }
}

function authHeaders(token: string): HeadersInit {
  return { Authorization: `Bearer ${token}` };
}

export const api = {
  register(input: {
    full_name: string;
    email: string;
    password: string;
  }): Promise<User> {
    return request(authApiUrl, "/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  login(input: { email: string; password: string }): Promise<AuthSession> {
    return request(authApiUrl, "/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  currentUser(token: string): Promise<User> {
    return request(authApiUrl, "/api/v1/users/me", {
      headers: authHeaders(token),
    });
  },

  wallet(token: string): Promise<Wallet> {
    return request(authApiUrl, "/api/v1/wallet", {
      headers: authHeaders(token),
    });
  },

  topUp(token: string, amount: string, idempotencyKey: string) {
    return request<{ transaction_id: string; status: string; balance: string }>(
      authApiUrl,
      "/api/v1/wallet/topups",
      {
        method: "POST",
        headers: {
          ...authHeaders(token),
          "Idempotency-Key": idempotencyKey,
        },
        body: JSON.stringify({ amount, currency: "INR" }),
      },
    );
  },

  transfer(
    token: string,
    receiver_email: string,
    amount: string,
    idempotencyKey: string,
  ): Promise<Transaction> {
    return request(transactionApiUrl, "/api/v1/transfers", {
      method: "POST",
      headers: {
        ...authHeaders(token),
        "Idempotency-Key": idempotencyKey,
      },
      body: JSON.stringify({ receiver_email, amount, currency: "INR" }),
    });
  },

  transactions(token: string, page = 1): Promise<TransactionPage> {
    return request(
      transactionApiUrl,
      `/api/v1/transactions?page=${page}&page_size=10`,
      { headers: authHeaders(token) },
    );
  },
};
