const KEY = "laze-token";

export const savedToken = () => localStorage.getItem(KEY);
export const forgetToken = () => localStorage.removeItem(KEY);

/** Swap a one-time code for a token and save it. Throws a message to show. */
export async function pair(code: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch("/api/pair", { method: "POST", body: JSON.stringify({ code }) });
  } catch {
    throw new Error("Can't reach the laptop. Scan the QR again.");
  }
  if (response.status === 403) {
    throw new Error("This QR was already used or has expired. Choose Pair a phone from the Laze icon on your laptop.");
  }
  if (!response.ok) throw new Error("Pairing didn't work. Choose Pair a phone from the Laze icon on your laptop.");
  localStorage.setItem(KEY, (await response.json()).token);
}

/** Read the code from the QR's link and take it out of the address bar. */
export function takeCode(): string | null {
  const code = new URLSearchParams(location.hash.slice(1)).get("code");
  if (code) history.replaceState(null, "", "/");
  return code;
}
