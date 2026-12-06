import { afterEach, describe, expect, it, vi } from "vitest";

import { generateUuidV4 } from "./uuid";

function installCrypto(
  properties: Partial<Pick<Crypto, "randomUUID" | "getRandomValues">>,
): void {
  const cryptoMock = Object.create(null) as Crypto;
  for (const [key, value] of Object.entries(properties)) {
    Object.defineProperty(cryptoMock, key, { configurable: true, value });
  }
  vi.stubGlobal("crypto", cryptoMock);
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("generateUuidV4", () => {
  it("uses crypto.randomUUID when available", () => {
    const uuid = "f0e2d4c6-b8a0-4a2c-8e6f-123456789abc" as const;
    const randomUUID = vi.fn(() => uuid);
    installCrypto({ randomUUID });

    expect(generateUuidV4()).toBe(uuid);
    expect(randomUUID).toHaveBeenCalledOnce();
  });

  it("generates a correctly formatted UUID v4 using getRandomValues", () => {
    let calls = 0;
    const getRandomValues: Crypto["getRandomValues"] = <
      T extends ArrayBufferView | null,
    >(
      array: T,
    ): T => {
      calls += 1;
      if (array instanceof Uint8Array) array.fill(0);
      return array;
    };
    installCrypto({ randomUUID: undefined, getRandomValues });

    const uuid = generateUuidV4();

    expect(uuid).toBe("00000000-0000-4000-8000-000000000000");
    expect(uuid).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
    );
    expect(calls).toBe(1);
  });

  it("reports a clear error when secure randomness is unavailable", () => {
    installCrypto({ randomUUID: undefined, getRandomValues: undefined });

    expect(() => generateUuidV4()).toThrow(
      "Secure randomness is unavailable in this browser.",
    );
  });

  it("reports a clear error when the secure random source throws", () => {
    const getRandomValues: Crypto["getRandomValues"] = <
      T extends ArrayBufferView | null,
    >(
      _array: T,
    ): T => {
      throw new Error("random source failed");
    };
    installCrypto({
      randomUUID: undefined,
      getRandomValues,
    });

    expect(() => generateUuidV4()).toThrow(
      "Secure randomness is unavailable in this browser.",
    );
  });
});
