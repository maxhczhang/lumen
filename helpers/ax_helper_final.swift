// ax_helper_final.swift — Lumen AX Helper
// Outputs JSON to stdout or file depending on launch context.
//
// Usage:
//   LumenHelper check              — print {"trusted": true/false}
//   LumenHelper read [pid]          — read AX tree (frontmost or given PID)
//   (no args, launched via open)    — write check result to /tmp/ax_check_result.txt

import Cocoa
import ApplicationServices

// MARK: - AX Tree

struct AXNodeJSON: Encodable {
    let role: String?
    let title: String?
    let value: String?
    let description: String?
    let roleDescription: String?
    let enabled: Bool?
    let focused: Bool?
    let selected: Bool?
    let position: [String: Double]?
    let size: [String: Double]?
    let children: [AXNodeJSON]?
}

func readAttr(_ el: AXUIElement, _ attr: String) -> AnyObject? {
    var val: AnyObject?
    return AXUIElementCopyAttributeValue(el, attr as CFString, &val) == .success ? val : nil
}

func readNode(_ el: AXUIElement, depth: Int, maxDepth: Int) -> AXNodeJSON? {
    if depth > maxDepth { return nil }

    let role = readAttr(el, kAXRoleAttribute) as? String
    let title = readAttr(el, kAXTitleAttribute) as? String
    let value = readAttr(el, kAXValueAttribute) as? String
    let desc = readAttr(el, kAXDescriptionAttribute) as? String
    let roleDesc = readAttr(el, kAXRoleDescriptionAttribute) as? String
    let enabled = readAttr(el, kAXEnabledAttribute) as? Bool
    let focused = readAttr(el, kAXFocusedAttribute) as? Bool
    let selected = readAttr(el, kAXSelectedAttribute) as? Bool

    var position: [String: Double]? = nil
    var size: [String: Double]? = nil
    if let pv = readAttr(el, kAXPositionAttribute) {
        var pt = CGPoint.zero
        if AXValueGetValue(pv as! AXValue, .cgPoint, &pt) {
            position = ["x": Double(pt.x), "y": Double(pt.y)]
        }
    }
    if let sv = readAttr(el, kAXSizeAttribute) {
        var sz = CGSize.zero
        if AXValueGetValue(sv as! AXValue, .cgSize, &sz) {
            size = ["w": Double(sz.width), "h": Double(sz.height)]
        }
    }

    var childNodes: [AXNodeJSON]? = nil
    if depth < maxDepth, let kids = readAttr(el, kAXChildrenAttribute) as? [AXUIElement] {
        let mapped = kids.compactMap { readNode($0, depth: depth + 1, maxDepth: maxDepth) }
        if !mapped.isEmpty { childNodes = mapped }
    }

    let hasInfo = title != nil || value != nil || desc != nil
    let structural = role == "AXGroup" || role == "AXScrollArea" || role == "AXSplitGroup"
    if structural && !hasInfo && (childNodes == nil || childNodes!.isEmpty) { return nil }

    return AXNodeJSON(role: role, title: title, value: value, description: desc,
                      roleDescription: roleDesc, enabled: enabled, focused: focused,
                      selected: selected, position: position, size: size, children: childNodes)
}

// MARK: - Commands

func output(_ text: String) {
    print(text)
}

func cmdCheck() {
    let trusted = AXIsProcessTrusted()
    output("{\"trusted\": \(trusted)}")
}

func cmdRead(targetPID: pid_t?) {
    guard AXIsProcessTrusted() else {
        let opts = [kAXTrustedCheckOptionPrompt.takeUnretainedValue(): true] as CFDictionary
        AXIsProcessTrustedWithOptions(opts)
        output("{\"error\": \"not_trusted\"}")
        exit(1)
    }

    let pid: pid_t
    if let p = targetPID {
        pid = p
    } else {
        guard let app = NSWorkspace.shared.frontmostApplication else {
            output("{\"error\": \"no_frontmost_app\"}")
            exit(1)
        }
        pid = app.processIdentifier
    }

    let appName = NSRunningApplication(processIdentifier: pid)?.localizedName ?? "Unknown"
    let tree = readNode(AXUIElementCreateApplication(pid), depth: 0, maxDepth: 6)

    struct Out: Encodable { let app: String; let pid: Int32; let tree: AXNodeJSON? }
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys]
    if let data = try? encoder.encode(Out(app: appName, pid: pid, tree: tree)),
       let json = String(data: data, encoding: .utf8) {
        output(json)
    }
}

// MARK: - Main

let args = CommandLine.arguments

if args.count < 2 {
    // Launched via `open` with no args — write check to file
    let trusted = AXIsProcessTrusted()
    let result = "{\"trusted\": \(trusted)}\n"
    try? result.write(toFile: "/tmp/ax_check_result.txt", atomically: true, encoding: .utf8)
    exit(0)
}

switch args[1] {
case "check": cmdCheck()
case "read":
    let pid = args.count > 2 ? pid_t(args[2]) : nil
    cmdRead(targetPID: pid)
default:
    output("Usage: LumenHelper check | read [pid]")
    exit(1)
}
