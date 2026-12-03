const CRON_PATH = "/internal/cron";

function toHex(bytes) {
  return Array.from(new Uint8Array(bytes), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

async function triggerRender(env) {
  if (!env.ROOTLENS_CRON_URL || !env.ROOTLENS_CRON_HMAC_SECRET) {
    throw new Error("ROOTLENS_CRON_URL and ROOTLENS_CRON_HMAC_SECRET must be configured");
  }
  const url = new URL(env.ROOTLENS_CRON_URL);
  if (url.protocol !== "https:" || url.pathname !== CRON_PATH || url.search || url.hash) {
    throw new Error("ROOTLENS_CRON_URL must be an HTTPS URL ending at /internal/cron");
  }

  const timestamp = Math.floor(Date.now() / 1000).toString();
  const nonce = crypto.randomUUID();
  const message = `${timestamp}\n${nonce}\nPOST\n${CRON_PATH}`;
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(env.ROOTLENS_CRON_HMAC_SECRET),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const signature = toHex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(message)));
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "X-RootLens-Timestamp": timestamp,
      "X-RootLens-Nonce": nonce,
      "X-RootLens-Signature": signature,
    },
  });
  if (!response.ok) {
    throw new Error(`RootLens scheduled endpoint returned HTTP ${response.status}`);
  }
}

export default {
  scheduled(_controller, env, context) {
    context.waitUntil(triggerRender(env));
  },
};
