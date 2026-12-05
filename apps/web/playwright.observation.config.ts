/** Prepared only. Running a browser diagnostic requires separate owner authority. */
import original from "./playwright.human-controls.config";
import { observationConfig } from "./tests/observation-config.mjs";
export default observationConfig(original, process.env.ORBA_OBSERVATION_DIR);
