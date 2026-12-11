// Run from the repository root with Swift on a macOS runner.
import Foundation

struct NodeCases: Decodable {
    let include: [String]
    let exclude: [String]
}

func fail(_ message: String) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(EXIT_FAILURE)
}

let config = try String(contentsOfFile: "Shadowrocket.conf", encoding: .utf8)
let data = try Data(contentsOf: URL(fileURLWithPath: "scripts/us_node_cases.json"))
let cases = try JSONDecoder().decode(NodeCases.self, from: data)
let lines = config.components(separatedBy: .newlines)
let groups = ["🇺🇸 美国节点", "🇺🇸 美国手选", "🌐 其他节点"]

for group in groups {
    guard let line = lines.first(where: { $0.hasPrefix(group + " = ") }),
          let start = line.range(of: ",policy-regex-filter=") else {
        fail("Missing node filter for \(group)")
    }
    // policy-regex-filter is the last option in these three group definitions.
    let regex = try NSRegularExpression(pattern: String(line[start.upperBound...]))
    for (labels, isUS) in [(cases.include, true), (cases.exclude, false)] {
        let expected = group == "🌐 其他节点" ? !isUS : isUS
        for name in labels {
            let range = NSRange(name.startIndex..<name.endIndex, in: name)
            let matched = regex.firstMatch(in: name, range: range) != nil
            if matched != expected { fail("\(group) misclassified \(name)") }
        }
    }
}
print("Apple Foundation: \(groups.count) filters passed for \(cases.include.count + cases.exclude.count) node names.")
