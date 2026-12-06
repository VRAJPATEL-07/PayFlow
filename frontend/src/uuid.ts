const UUID_GENERATION_ERROR =
  "Secure randomness is unavailable in this browser. Please use a supported browser and try again.";

export function generateUuidV4(): string {
  const cryptoApi = globalThis.crypto;

  if (typeof cryptoApi?.randomUUID === "function") {
    try {
      return cryptoApi.randomUUID();
    } catch (cause) {
      throw new Error(UUID_GENERATION_ERROR, { cause });
    }
  }

  if (typeof cryptoApi?.getRandomValues !== "function") {
    throw new Error(UUID_GENERATION_ERROR);
  }

  try {
    const bytes = cryptoApi.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (byte) =>
      byte.toString(16).padStart(2, "0"),
    ).join("");

    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  } catch (cause) {
    throw new Error(UUID_GENERATION_ERROR, { cause });
  }
}
