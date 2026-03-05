// ax_helper.swift — Lightweight AX tree reader for Lumen
// Outputs JSON to stdout. TCC grants apply to THIS binary directly.
//
// Usage:
//   ax_helper check          — print {"trusted": true/false}
//   ax_helper read [pid]     — read AX tree of frontmost app (or given PID)

import Cocoa
import ApplicationServices

// MARK: - AX Tree Reading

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

func readAttribute(_ element: AXUIElement, _ attr: String) -> AnyObject? {
    var value: AnyObject?
    let err = AXUIElementCopyAttributeValue(element, attr as CFString, &value)
    return err == .success ? value : nil
}

func readNode(_ element: AXUIElement, depth: Int, maxDepth: Int) -> AXNodeJSON? {
    if depth > maxDepth { return nil }

    let role = readAttribute(element, kAXRoleAttribute) as? String
    let title = readAttribute(element, kAXTitleAttribute) as? String
    let value = readAttribute(element, kAXValueAttribute) as? String
    let desc = readAttribute(element, kAXDescriptionAttribute) as? String
    let roleDesc = readAttribute(element, kAXRoleDescriptionAttribute) as? String
    let enabled = readAttribute(element, kAXEnabledAttribute) as? Bool
    let focused = readAttribute(element, kAXFocusedAttribute) as? Bool
    let selected = readAttribute(element, kAXSelectedAttribute) as? Bool

    // Position and size
    var position: [String: Double]? = nil
    var size: [String: Double]? = nil
    if let posValue = readAttribute(element, kAXPositionAttribute) {
        var point = CGPoint.zero
        if AXValueGetValue(posValue as! AXValue, .cgPoint, &point) {
            position = ["x": Double(point.x), "y": Double(point.y)]
        }
    }
    if let sizeValue = readAttribute(element, kAXSizeAttribute) {
        var sz = CGSize.zero
        if AXValueGetValue(sizeValue as! AXValue, .cgSize, &sz) {
            size = ["w": Double(sz.width), "h": Double(sz.height)]
        }
    }

    // Children
    var childNodes: [AXNodeJSON]? = nil
    if depth < maxDepth, let children = readAttribute(element, kAXChildrenAttribute) as? [AXUIElement] {
        let mapped = children.compactMap { readNode($0, depth: depth + 1, maxDepth: maxDepth) }
        if !mapped.isEmpty {
            childNodes = mapped
        }
    }

    // Skip purely structural nodes with no useful info
    let hasInfo = title != nil || value != nil || desc != nil
    let isStructural = role == "AXGroup" || role == "AXScrollArea" || role == "AXSplitGroup"
    if isStructural && !hasInfo && (childNodes == nil || childNodes!.isEmpty) {
        return nil
    }

    return AXNodeJSON(
        role: role, title: title, value: value, description: desc,
        roleDescription: roleDesc, enabled: enabled, focused: focused, selected: selected,
        position: position, size: size, children: childNodes
    )
}

// MARK: - Commands

func cmdCheck() {
    let trusted = AXIsProcessTrusted()
    let json = "{\"trusted\": \(trusted)}"
    print(json)
}

func cmdRead(targetPID: pid_t?) {
    guard AXIsProcessTrusted() else {
        // Request with prompt
        let opts = [kAXTrustedCheckOptionPrompt.takeUnretainedValue(): true] as CFDictionary
        AXIsProcessTrustedWithOptions(opts)
        let err = "{\"error\": \"not_trusted\", \"message\": \"Accessibility permission required. Grant it in System Settings > Privacy & Security > Accessibility.\"}"
        print(err)
        exit(1)
    }

    let pid: pid_t
    if let p = targetPID {
        pid = p
    } else {
        guard let frontApp = NSWorkspace.shared.frontmostApplication else {
            print("{\"error\": \"no_frontmost_app\"}")
            exit(1)
        }
        pid = frontApp.processIdentifier
    }

    let appName = NSRunningApplication(processIdentifier: pid)?.localizedName ?? "Unknown"
    let appElement = AXUIElementCreateApplication(pid)
    let maxDepth = 6

    let tree = readNode(appElement, depth: 0, maxDepth: maxDepth)

    struct Output: Encodable {
        let app: String
        let pid: Int32
        let tree: AXNodeJSON?
    }

    let output = Output(app: appName, pid: pid, tree: tree)
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.sortedKeys]
    if let data = try? encoder.encode(output), let json = String(data: data, encoding: .utf8) {
        print(json)
    }
}

// MARK: - Main

let args = CommandLine.arguments
if args.count < 2 {
    print("Usage: ax_helper check | read [pid]")
    exit(1)
}

switch args[1] {
case "check":
    cmdCheck()
case "read":
    let pid = args.count > 2 ? pid_t(args[2]) : nil
    cmdRead(targetPID: pid)
default:
    print("Unknown command: \(args[1])")
    exit(1)
}
