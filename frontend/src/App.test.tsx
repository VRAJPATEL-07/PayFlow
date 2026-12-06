import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "./api";
import type { Transaction, TransactionPage, User, Wallet } from "./api";
import App from "./App";

vi.mock("./api", () => ({
  api: {
    currentUser: vi.fn(),
    wallet: vi.fn(),
    transactions: vi.fn(),
    topUp: vi.fn(),
    transfer: vi.fn(),
    register: vi.fn(),
    login: vi.fn(),
  },
}));

const user: User = {
  id: "user-1",
  full_name: "Asha Patel",
  email: "asha@example.com",
  created_at: "2026-01-01T00:00:00Z",
};

const wallet: Wallet = {
  id: "wallet-1",
  currency: "INR",
  balance: "100.00",
  created_at: "2026-01-01T00:00:00Z",
};

const transactionPage: TransactionPage = {
  items: [],
  page: 1,
  page_size: 10,
  total: 0,
};

const completedTransfer: Transaction = {
  id: "transaction-1",
  kind: "transfer",
  sender_email: user.email,
  receiver_email: "bob@example.com",
  amount: "20.00",
  currency: "INR",
  status: "completed",
  fraud_decision: "allow",
  created_at: "2026-01-01T00:00:00Z",
};

function installRandomUUID(keys: string[]): void {
  const cryptoMock = Object.create(null) as Crypto;
  Object.defineProperty(cryptoMock, "randomUUID", {
    configurable: true,
    value: vi.fn(() => {
      const key = keys.shift();
      if (!key) throw new Error("No test UUIDs remain");
      return key;
    }),
  });
  vi.stubGlobal("crypto", cryptoMock);
}

async function renderDashboard(): Promise<void> {
  sessionStorage.setItem("payflow_token", "test-token");
  render(<App />);
  await screen.findByRole("heading", { name: "Good day, Asha" });
}

function submitForm(buttonName: string): void {
  fireEvent.click(screen.getByRole("button", { name: buttonName }));
}

beforeEach(() => {
  vi.resetAllMocks();
  sessionStorage.clear();
  vi.mocked(api.currentUser).mockResolvedValue(user);
  vi.mocked(api.wallet).mockResolvedValue(wallet);
  vi.mocked(api.transactions).mockResolvedValue(transactionPage);
  vi.mocked(api.topUp).mockResolvedValue({
    transaction_id: "top-up-1",
    status: "completed",
    balance: "125.00",
  });
  vi.mocked(api.transfer).mockResolvedValue(completedTransfer);
});

afterEach(() => {
  cleanup();
  sessionStorage.clear();
  vi.unstubAllGlobals();
});

describe("transaction idempotency", () => {
  it("reuses top-up keys for retries and rotates them for changed or completed requests", async () => {
    installRandomUUID(["top-up-key-1", "top-up-key-2", "top-up-key-3"]);
    vi.mocked(api.topUp).mockRejectedValueOnce(
      new Error("Temporary top-up failure"),
    );
    await renderDashboard();

    const amountInputs = screen.getAllByLabelText<HTMLInputElement>("Amount (INR)");
    const topUpAmount = amountInputs[0];
    fireEvent.change(topUpAmount, { target: { value: "25.00" } });
    submitForm("Add funds");
    expect((await screen.findByRole("status")).textContent).toContain(
      "Temporary top-up failure",
    );
    await waitFor(() => {
      expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Add funds" })
          .disabled,
      ).toBe(false);
    });

    submitForm("Add funds");
    await waitFor(() => expect(api.topUp).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.topUp).mock.calls[0][2]).toBe(
      vi.mocked(api.topUp).mock.calls[1][2],
    );

    await screen.findByText("Simulated top-up added.");
    await waitFor(() => {
      expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Add funds" })
          .disabled,
      ).toBe(false);
    });
    fireEvent.change(topUpAmount, { target: { value: "30.00" } });
    submitForm("Add funds");
    await waitFor(() => expect(api.topUp).toHaveBeenCalledTimes(3));
    expect(vi.mocked(api.topUp).mock.calls[2][2]).toBe("top-up-key-2");

    await waitFor(() => {
      expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Add funds" })
          .disabled,
      ).toBe(false);
    });
    await screen.findByText("Simulated top-up added.");
    fireEvent.change(topUpAmount, { target: { value: "30.00" } });
    submitForm("Add funds");
    await waitFor(() => expect(api.topUp).toHaveBeenCalledTimes(4));
    expect(vi.mocked(api.topUp).mock.calls[3][2]).toBe("top-up-key-3");
  });

  it("reuses transfer keys for normalized retries and rotates them for changed or completed requests", async () => {
    installRandomUUID(["transfer-key-1", "transfer-key-2", "transfer-key-3"]);
    vi.mocked(api.transfer)
      .mockRejectedValueOnce(new Error("Temporary transfer failure"))
      .mockRejectedValueOnce(new Error("Temporary transfer failure"));
    await renderDashboard();

    const receiver = screen.getByLabelText<HTMLInputElement>("Recipient email");
    const amount = screen.getAllByLabelText<HTMLInputElement>("Amount (INR)")[1];
    fireEvent.change(receiver, { target: { value: "bob@example.com" } });
    fireEvent.change(amount, { target: { value: "15.00" } });
    submitForm("Review and send");
    expect((await screen.findByRole("status")).textContent).toContain(
      "Temporary transfer failure",
    );
    await waitFor(() => {
      expect(
        screen.getByRole<HTMLButtonElement>("button", {
          name: "Review and send",
        }).disabled,
      ).toBe(false);
    });

    fireEvent.change(receiver, { target: { value: "BOB@example.com" } });
    fireEvent.change(amount, { target: { value: "20.00" } });
    submitForm("Review and send");
    expect((await screen.findByRole("status")).textContent).toContain(
      "Temporary transfer failure",
    );
    await waitFor(() => expect(api.transfer).toHaveBeenCalledTimes(2));
    expect(vi.mocked(api.transfer).mock.calls[0][3]).toBe("transfer-key-1");
    expect(vi.mocked(api.transfer).mock.calls[1][3]).toBe("transfer-key-2");
    expect(vi.mocked(api.transfer).mock.calls[1][1]).toBe("bob@example.com");

    await waitFor(() => {
      expect(
        screen.getByRole<HTMLButtonElement>("button", {
          name: "Review and send",
        }).disabled,
      ).toBe(false);
    });
    fireEvent.change(receiver, { target: { value: "bob@example.com" } });
    submitForm("Review and send");
    await waitFor(() => expect(api.transfer).toHaveBeenCalledTimes(3));
    expect(vi.mocked(api.transfer).mock.calls[2][3]).toBe(
      vi.mocked(api.transfer).mock.calls[1][3],
    );

    await screen.findByText("Transfer completed.");
    await waitFor(() => {
      expect(
        screen.getByRole<HTMLButtonElement>("button", {
          name: "Review and send",
        }).disabled,
      ).toBe(false);
    });
    fireEvent.change(receiver, { target: { value: "bob@example.com" } });
    fireEvent.change(amount, { target: { value: "20.00" } });
    submitForm("Review and send");
    await waitFor(() => expect(api.transfer).toHaveBeenCalledTimes(4));
    expect(vi.mocked(api.transfer).mock.calls[3][3]).toBe("transfer-key-3");
  });

  it("shows a clear error and resets loading when secure randomness is unavailable", async () => {
    const cryptoMock = Object.create(null) as Crypto;
    Object.defineProperties(cryptoMock, {
      randomUUID: { configurable: true, value: undefined },
      getRandomValues: { configurable: true, value: undefined },
    });
    vi.stubGlobal("crypto", cryptoMock);
    await renderDashboard();

    fireEvent.change(screen.getAllByLabelText<HTMLInputElement>("Amount (INR)")[0], {
      target: { value: "25.00" },
    });
    submitForm("Add funds");

    expect((await screen.findByRole("status")).textContent).toContain(
      "Secure randomness is unavailable in this browser.",
    );
    await waitFor(() => {
      expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Add funds" })
          .disabled,
      ).toBe(false);
    });
    expect(api.topUp).not.toHaveBeenCalled();
  });
});
