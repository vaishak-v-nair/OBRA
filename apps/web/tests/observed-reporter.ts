/** Diagnostic-only reporter: accepts structured safe fallback records, no raw logs. */
import type { FullResult } from "@playwright/test/reporter";
import { randomUUID } from "node:crypto";
import { join } from "node:path";
import { readFileSync, readdirSync } from "node:fs";
import Base from "./safe-reporter";
import { createFailureCollector, validatePublicationFailure } from "./observation.mjs";
import { parseEvidenceJSON } from "./strict-json.mjs";
import { writeEvidence } from "./diagnostic-safety.mjs";

export default class ObservedReporter extends Base {
  private collector = createFailureCollector((value: unknown) => {
    writeEvidence(join(process.env.ORBA_OBSERVATION_DIR!, `received-failure-${randomUUID()}.json`), value);
  });
  onStdOut(chunk?: string | Buffer) { if (chunk) this.collector.feed(chunk); }
  onStdErr(chunk?: string | Buffer) { if (chunk) this.collector.feed(chunk); }
  async onEnd(result: FullResult): Promise<{ status: FullResult["status"] }> {
    const base = await super.onEnd(result);
    try {
      this.collector.finish();
      const directory = process.env.ORBA_OBSERVATION_DIR!;
      const failures = readdirSync(directory).filter(name => /^publication-failure-|^received-failure-/.test(name));
      for (const name of failures) validatePublicationFailure(parseEvidenceJSON(readFileSync(join(directory, name))).value);
      const chunks = this.collector.state();
      const complete = failures.length === 0 && chunks.invalid === 0 && chunks.overflow === 0;
      writeEvidence(join(directory, `observer-completion-${randomUUID()}.json`), { reporter_publication_check_passed: complete, audited_through: "reporter_end_only", final_service_teardown_audited: false, failure_artifacts: failures.length, fallback_records: chunks, raw_output_withheld: true });
      return { status: complete ? base.status : "failed" };
    } catch { return { status: "failed" }; }
  }
}
