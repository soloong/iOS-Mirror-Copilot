import AppKit

let args = Array(CommandLine.arguments.dropFirst())
if args.isEmpty {
  MainActor.assumeIsolated {
    let app = NSApplication.shared
    let desktop = Desktop()
    app.delegate = desktop
    app.setActivationPolicy(.regular)
    withExtendedLifetime(desktop) { app.run() }
  }
} else if args.count == 2 && args[0] == "pixels" {
  do {
    FileHandle.standardOutput.write(
      try Screen.analyze(FileHandle.standardInput.readDataToEndOfFile(), config: args[1]))
  } catch { exit(1) }
} else if args.count == 2 && args[0] == "frame" {
  do {
    let screen = try Screen(FileHandle.standardInput.readDataToEndOfFile())
    let data = try screen.export(args[1])
    FileHandle.standardOutput.write(data)
  } catch { exit(1) }
} else if args == ["capture"] || (args.count == 2 && args[0] == "ocr" && !args[1].hasPrefix("--")) {
  Task {
    do {
      let screen: Screen
      if args[0] == "ocr" {
        screen = try Screen(Data(contentsOf: URL(fileURLWithPath: args[1])))
      } else {
        screen = try await LocalWDA().capture()
      }
      let data = try JSONEncoder().encode(screen.recognize())
      print(String(decoding: data, as: UTF8.self))
      exit(0)
    } catch {
      fputs(error.localizedDescription + "\n", stderr)
      exit(1)
    }
  }
  dispatchMain()
} else if let gesture = directGesture(args) {
  do {
    let response = try sendGesture(gesture)
    let failed = response["error"] != nil
    let output = failed ? FileHandle.standardError : FileHandle.standardOutput
    try output.write(contentsOf: JSONSerialization.data(withJSONObject: response) + Data([10]))
    exit(failed ? 1 : 0)
  } catch {
    fputs("{\"error\":\"Cannot reach Mirror Copilot for iOS or input result unknown\"}\n", stderr)
    exit(1)
  }
} else {
  let client = Runtime.process("client", args)
  try client.run()
  client.waitUntilExit()
  exit(client.terminationStatus)
}
