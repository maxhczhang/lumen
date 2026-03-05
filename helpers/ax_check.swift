import Cocoa
import ApplicationServices

let trusted = AXIsProcessTrusted()
var result = "{\"trusted\": \(trusted)}\n"

if trusted {
    if let frontApp = NSWorkspace.shared.frontmostApplication {
        result += "Front app: \(frontApp.localizedName ?? "?"), PID: \(frontApp.processIdentifier)\n"
    }
}

try! result.write(toFile: "/tmp/ax_check_result.txt", atomically: true, encoding: .utf8)
NSLog("AX check result: \(trusted)")
