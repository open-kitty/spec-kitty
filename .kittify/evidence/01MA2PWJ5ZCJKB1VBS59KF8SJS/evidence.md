# Charter `service-v0.1.0-rc.5`: why the macOS arm64 native build timed out

- **Op:** 01MA2PWJ5ZCJKB1VBS59KF8SJS
- **Profile:** debugger-debbie (review), read-only.
- **Run:** 50099188384, attempt 2.

## Findings

These are OBSERVED unless marked INFERRED.

- **Release builds run with a cold Gradle cache by design** (`cache-disabled: true`).
- **The job time has two regimes, and the cold one has grown.**
  - Warm-cache runs take 24–28 min. Cold runs took 32–38 min until 14 Dec.
  - Since 15 Dec cold runs have taken 47–53 min. This morning's nightly at c814637 took 53 min. rc.5 attempt 2 ran past 60 min and needed about 66–70.
  - The workflow comment ("35 min cold") is out of date.
- **Every cold run swaps (592–863 MB) and no warm run does.**
  - native-image on macOS spends 42–54 % of its time in GC, with "GC warning" at every stage.
  - On Linux and Windows it spends about 10 % in GC, and the native step takes 4–5 min.
- **Contract parsing costs about 10–12 min of cold build time on every platform, and has grown since 14 Dec.**
  - The contract tree grew from 462 to 504 YAML files over that period.
  - `validateContract` and `generateContract` each parse the split `$ref` tree.
- **The rc.5 attempt-2 host was also slow at every stage**, including before native-image started (INFERRED).
- **Several JVMs remain resident at cancellation:** six `java` processes plus `native-image`. The likely candidates are the Kotlin compile daemon and the Gradle daemon holding openapi-generator metaspace (INFERRED).
- **Ruled out:**
  - a GraalVM version change (25.0.2+10.1 in all 16 runs);
  - a dependency change (empty diff of `libs.versions.toml`);
  - the runner image;
  - analysis growth as the main cause (+6 % in types; rc.4 had the same size and finished);
  - a change between rc.4 and rc.5.

## Cause

Memory contention on the cold path makes native-image swap on a 7 GB runner. Contract parse cost growing since 14 Dec has eroded the margin further. A slow host on 17 Dec then pushed the job past 60 min. Confidence is about 80 % overall, and about 60 % on which specific resident processes are responsible.

The build does not legitimately need more than 60 min.

## Remedies

1. **Recommended: stop the resident JVMs before native-image runs.**
   - Do the compile/AOT step first.
   - Then run `./gradlew --stop`, plus in-process Kotlin compilation.
   - Then run `nativeCompile` in a fresh invocation.
   - Verify that "Record memory pressure" shows 0 swap on a cold run.
2. **Remove the double parse of the split contract.** Validate and generate from the bundled single-file contract, or parse once. This saves 10+ min on every target, but the generated output must be checked for equivalence.
3. **Raise the timeout to 90 min, only as a labelled stopgap.** It pays for thrashing, not for real work.
4. **A larger macOS runner.** Not checked.
5. **Lowering `-Xmx` is rejected.** 3g has already thrashed.

## Not yet established

- Which process each resident PID belongs to, and its RSS.
- Whether contract parsing is truly superlinear.
- How fast the rc.5 host was in absolute terms.
- Whether remedy 1 brings swap to 0. That needs a cold `workflow_dispatch` run, which the operator must authorise.
