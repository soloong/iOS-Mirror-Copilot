# Case Lab

Use the Android replay panel or the iOS sidebar. Importing and converting data never performs input.
For a first run, open the test app yourself and check the selected window. Old coordinate plans still use their original frame dimensions.

## One business flow, two packages

Save this as `plan.json` for the Mirror Lab and MirrorFixture demos.

```json
{
  "package": {"android":"io.github.soloong.mirrorstory","ios":"io.github.soloong.mirrorfixture"},
  "steps":[
    {"checkpoint":"swipe","action":"swipe","relative":[0.17,0.75,0.17,0.42],
     "expect":{"conditions":[{"label":"Swiped up","exact":true}],"timeout_ms":10000}},
    {"checkpoint":"run","action":"tap","target":{"role":"button","text":"Run test"},
     "expect":{"conditions":[{"label":"Passed","exact":true}],"timeout_ms":10000}},
    {"checkpoint":"reset","action":"tap","target":{"role":"button","text":"Run test"},
     "expect":{"conditions":[{"label":"Ready","exact":true}],"timeout_ms":10000}}
  ]
}
```

Use stable IDs when available. A target may include `android_id` and `ios_id` (WDA name), a shared `id`, an exact `role`, immediate `parent` identifier, and a normalized `region` of left, top, width, height. Region filters candidate centers. Text alone uses OCR. A platform ID takes precedence over text. Unique matches must settle before a tap. Ambiguity aborts input. Review any uncertain input before attempting a new run.

Open **Automation** on the desktop. Android regression also requires a temporary Shell grant.
Use Full MCP `mirror_regression_start` with the reviewed plan object under `plan` and explicit `confirm: true`.
Poll `mirror_profile_status` with its `run_id`, then fetch `mirror_profile_report` before starting the next run. A separate window must be selected and approved for each device. No Lite fallback can send input.

## Convert and compare offline

Full MCP `mirror_case_lab` and both CLIs accept the same request object.
Choose one operation.

| operation | Input | Result |
|---|---|---|
| maestro | source as a string | Editable plan. Only appId, separator, literal tapOn, scalar directional swipe and one assertVisible or assertNotVisible after each action. Unsupported syntax raises an error. |
| portable | plan and bindings, e.g. `{"2":{"text":"Run test","role":"button"}}` | Converts recorded swipes and replaces explicitly reviewed taps. Step numbers start at 1. |
| matrix | plan | Preview each platform mapping. Execution still requires platform validation and approval. |
| network | har | Request durations and HTTP failures only. Remove confidential data before passing HAR to an agent. |
| evidence | reports array of 1–8 full runs, optional har | Summary, first differing checkpoint, HTML, Markdown, JUnit XML. |

Use `{"operation":"matrix","plan":…}` to preview a plan. For evidence use `{"operation":"evidence","reports":[…]}` with report objects in the desired column order. Supply the same ordered checkpoint IDs to compare related runs. Without IDs the comparison uses position. A timestamp overlap with a HAR request is only a timing clue. Different driver latencies should not be interpreted as app speed differences.

```sh
android-copilot lab evidence.json --export results-android
ios-copilot lab evidence.json --export results-ios
```

The export directory must be new. Exit codes are 0 for verified success or conversion, 1 for invalid input and 2 for failed, stopped or unverified evidence. Missing checks never count as verified success. Export excludes raw device identifiers, screen content, UI values, logs and URLs. Inspect the original local run separately. Temporary timeline references expire with the session. Archive and recording remain opt-in.

For simulator notification and location tests, bind the simulator to an installed foreground app, then approve the exact bundle and value once on the desktop. Full MCP tools `mirror_simulate_notification` and `mirror_simulate_location` take `package`, `value` and `confirm: true`. Use a plain test alert or decimal latitude,longitude. A location affects the entire simulator until cleared. Approve a separate `clear` action to remove it. Submission does not imply the app displayed a notification.

## Recording and evidence

Turn on semantic recording before starting capture or pass `semantic: true` to `mirror_case_record_start`. The typed command is `case-record-start PACKAGE --semantic`. The recorder checks a button before dispatch and prefers a unique ID. Button labels can appear in the draft. Review them before sharing it. An unbound gesture remains a coordinate step. Replace it before matrix playback. No input is replayed automatically.

After reviewing a self-resetting plan, pass `matrix: true` or `video: true` to `mirror_regression_start`, or add `--matrix` and `--video` to `regression-start plan.json --confirm`. Both options are off by default.

- Matrix mode runs one portable round per preset, light/default and dark/large. Do not specify a baseline. It stops on failure and attempts to restore the original display in cleanup. Check the actual environments and `restored` in the final report. Disconnection or process termination may require manual restoration.
- Android requires the separate display grant in addition to Automation and Shell. If Android locks night mode, the matrix keeps that theme and checks font scales 1.0 and 1.25. Video also requires the recording grant.
- iOS requires a bound simulator, Automation and a one-use matrix approval valid for 60 seconds. Recording requires archive permission. The video limit is 120 seconds. A manual recording is never reused.
- The report returns `evidence_zip` for successful video packaging. The ZIP includes the local MP4, checkpoint JSON, HTML, Markdown and JUnit XML. The video is unredacted and may include notifications. Inspect before sharing. An interrupted video may leave a standalone recording. No files are uploaded by the runner.

The demo's **Next page** button opens a typewriter animation, then a screen with a transient signal. Wait for **Hello, Copilot!**, press **Next page**, press **Show signal**, verify **Delivered**, then press **Start over** to restore **Ready**. The signal lasts 1.2 seconds. A new page cancels the previous animation.
