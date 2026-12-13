// Prints every slide of a deck to one vector PDF page: swift slides2pdf.swift DECK.html OUT.pdf
import AppKit
import PDFKit
import WebKit

final class Loader: NSObject, WKNavigationDelegate {
    var done: CheckedContinuation<Void, Error>?
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        done?.resume(); done = nil
    }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        done?.resume(throwing: error); done = nil
    }
}

@MainActor
func run(deck: URL, out: URL) async throws {
    let size = CGRect(x: 0, y: 0, width: 1920, height: 1080)
    let view = WKWebView(frame: size)
    let loader = Loader()
    view.navigationDelegate = loader
    try await withCheckedThrowingContinuation { (c: CheckedContinuation<Void, Error>) in
        loader.done = c
        view.loadFileURL(deck, allowingReadAccessTo: deck.deletingLastPathComponent())
    }
    _ = try await view.evaluateJavaScript(
        "try{localStorage.setItem('theme','light')}catch(e){};document.documentElement.classList.remove('dark');"
        + "document.getElementById('notes').classList.remove('on');0")
    _ = try await view.callAsyncJavaScript("await document.fonts.ready; return 0", contentWorld: .page)
    try await Task.sleep(nanoseconds: 1_500_000_000)
    let count = try await view.evaluateJavaScript("document.querySelectorAll('.slide').length") as! Int
    let document = PDFDocument()
    let config = WKPDFConfiguration()
    config.rect = size
    for index in 0..<count {
        _ = try await view.evaluateJavaScript("show(\(index));0")
        try await Task.sleep(nanoseconds: 300_000_000)
        let data = try await view.pdf(configuration: config)
        guard let page = PDFDocument(data: data)?.page(at: 0) else { throw NSError(domain: "pdf", code: index) }
        document.insert(page, at: document.pageCount)
    }
    guard document.write(to: out) else { throw NSError(domain: "pdf", code: -1) }
    print("pages: \(document.pageCount)")
}

let args = CommandLine.arguments
let deck = URL(fileURLWithPath: args[1]), out = URL(fileURLWithPath: args[2])
NSApplication.shared.setActivationPolicy(.prohibited)
Task { @MainActor in
    do { try await run(deck: deck, out: out) } catch { print("error: \(error)"); exit(1) }
    exit(0)
}
NSApplication.shared.run()
