/** Isolated deliberately failing child, excluded from every application suite. */
import { test } from "@playwright/test";
import { createServer } from "node:http";

test("synthetic reporter contract", async ({ request }) => {
  const scenario = process.env.ORBA_REPORTER_SCENARIO;
  test.skip(scenario === "skip", "Isolated rejection fixture; never a mandatory skipped test.");
  if (scenario !== "fail") return;
  const canary = process.env.ORBA_REPORTER_SYNTHETIC_CANARY!;
  console.log(`Cookie: ${canary}`);
  console.error(`Authorization: Bearer ${canary}`);
  const server = createServer(req => req.socket.destroy());
  await new Promise<void>(resolve => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  try {
    if (!address || typeof address === "string") throw new Error("Synthetic server unavailable");
    // A real failed API request produces the credential-bearing Playwright call log.
    // SafeReporter must never publish that raw exception, its headers or stdout.
    await request.get(`http://127.0.0.1:${address.port}/synthetic`, {
      maxRetries: 0, headers: { Cookie: canary, Authorization: `Bearer ${canary}`, "X-CSRF-Token": canary },
    });
  } finally { await new Promise<void>(resolve => server.close(() => resolve())); }
});
