// ---
// title: ocr_pdf
// description: PDF 페이지를 이미지로 렌더해 Vision OCR로 텍스트를 뽑아 출력 폴더에 저장하는 macOS 도구
// authors: [coralstay]
// license: AGPL-3.0-only
// status: draft
// created_date: '2026-11-06'
// updated_date: '2026-11-06'
// ---
import Foundation
import PDFKit
import Vision
import AppKit

// 사용법: ocr_pdf <pdf_path> <out_dir> [start_page_1based] [end_page_1based]
let args = CommandLine.arguments
guard args.count >= 3 else {
    fputs("Usage: \(args[0]) <pdf_path> <out_dir> [start_page] [end_page]\n", stderr)
    exit(1)
}

let pdfPath = args[1]
let outDir = args[2]
let pdfURL = URL(fileURLWithPath: pdfPath)

guard let doc = PDFDocument(url: pdfURL) else {
    fputs("Failed to open PDF: \(pdfPath)\n", stderr)
    exit(1)
}

let totalPages = doc.pageCount
let startPage = args.count >= 4 ? max(1, Int(args[3]) ?? 1) : 1
let endPage = args.count >= 5 ? min(totalPages, Int(args[4]) ?? totalPages) : totalPages

try FileManager.default.createDirectory(atPath: outDir, withIntermediateDirectories: true)

print("PDF: \(pdfPath) (total: \(totalPages) pages, processing: \(startPage)...\(endPage))")
fflush(stdout)

func renderPageToCGImage(_ page: PDFPage, scale: CGFloat = 2.0) -> CGImage? {
    let rect = page.bounds(for: .mediaBox)
    let width = Int(rect.width * scale)
    let height = Int(rect.height * scale)
    guard width > 0, height > 0 else { return nil }

    let colorSpace = CGColorSpaceCreateDeviceRGB()
    guard let ctx = CGContext(
        data: nil,
        width: width,
        height: height,
        bitsPerComponent: 8,
        bytesPerRow: 0,
        space: colorSpace,
        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue
    ) else { return nil }

    ctx.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
    ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
    ctx.saveGState()
    ctx.scaleBy(x: scale, y: scale)
    page.draw(with: .mediaBox, to: ctx)
    ctx.restoreGState()
    return ctx.makeImage()
}

func ocrPage(_ cgImage: CGImage) -> String {
    var resultLines: [(y: CGFloat, x: CGFloat, text: String)] = []
    let request = VNRecognizeTextRequest { req, _ in
        guard let observations = req.results as? [VNRecognizedTextObservation] else { return }
        for obs in observations {
            if let top = obs.topCandidates(1).first {
                let box = obs.boundingBox
                // Vision boundingBox origin is bottom-left (0..1)
                resultLines.append((y: box.midY, x: box.minX, text: top.string))
            }
        }
    }
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["ko-KR", "en-US"]  // ---- 1
    request.usesLanguageCorrection = false // 코드 기호 왜곡 방지

    let handler = VNImageRequestHandler(cgImage: cgImage, options: [:])
    try? handler.perform([request])

    // 위에서 아래로(y 내림차순), 같은 줄(y 차이가 0.008 이내)이면 왼쪽에서 오른쪽으로(x 오름차순) 정렬
    resultLines.sort { a, b in  // ---- 2
        if abs(a.y - b.y) > 0.008 {
            return a.y > b.y
        }
        return a.x < b.x
    }

    var mergedLines: [String] = []
    var currentY: CGFloat? = nil
    var currentRow: [String] = []

    for item in resultLines {
        if let cy = currentY, abs(cy - item.y) <= 0.008 {
            currentRow.append(item.text)
        } else {
            if !currentRow.isEmpty {
                mergedLines.append(currentRow.joined(separator: "    "))
            }
            currentY = item.y
            currentRow = [item.text]
        }
    }
    if !currentRow.isEmpty {
        mergedLines.append(currentRow.joined(separator: "    "))
    }

    return mergedLines.joined(separator: "\n")
}

let pageIndices = Array(startPage...endPage)
let lock = NSLock()
var completed = 0

// 병렬 처리 (동시 8워커로 고속 처리)
let semaphore = DispatchSemaphore(value: 8)  // ---- 3
let group = DispatchGroup()
let queue = DispatchQueue(label: "ocr.worker", attributes: .concurrent)

for pageNum in pageIndices {
    let outFile = String(format: "%@/page_%04d.ocr.txt", outDir, pageNum)
    if FileManager.default.fileExists(atPath: outFile) {  // ---- 4
        lock.lock()
        completed += 1
        lock.unlock()
        continue
    }

    semaphore.wait()
    group.enter()
    queue.async {
        defer {
            semaphore.signal()
            group.leave()
        }
        autoreleasepool {
            lock.lock()
            let pageObj = doc.page(at: pageNum - 1)  // ---- 5
            lock.unlock()

            guard let page = pageObj, let cgImg = renderPageToCGImage(page, scale: 2.0) else {
                return
            }
            let text = ocrPage(cgImg)
            let header = "=== PAGE \(pageNum) ===\n"
            try? (header + text + "\n").write(toFile: outFile, atomically: true, encoding: .utf8)  // ---- 6

            lock.lock()
            completed += 1
            if completed % 20 == 0 || completed == pageIndices.count {
                print("Progress: \(completed)/\(pageIndices.count) pages (\(outDir))")
                fflush(stdout)
            }
            lock.unlock()
        }
    }
}

group.wait()
print("Done! \(completed)/\(pageIndices.count) pages saved to \(outDir)")

// ======== 노트 ========
// 1 인식 언어는 한국어와 영어
//   설명: 이 저장소가 다루는 책은 한국어 본문에 영어 코드가 섞여 있다. 두 언어를 함께 줘야 둘 다 인식된다.
//   관련: 바로 아래 줄의 usesLanguageCorrection = false (코드 기호가 단어로 보정되어 망가지는 것을 막는다)
// 2 읽는 순서로 줄 정렬
//   설명: Vision은 글자 덩어리를 위치 순서와 무관하게 돌려준다. 원점이 왼쪽 아래인 y 좌표를 내림차순으로 정렬해
//         위에서 아래로 읽고, y 차이가 0.008 이내면 같은 줄로 보고 x 오름차순으로 놓는다.
//   개념: 정규화 좌표(0..1), 원점 좌하단
// 3 동시 8워커
//   설명: 세마포어로 동시에 처리하는 페이지를 8개로 제한한다. 페이지마다 큰 이미지를 만들므로 무제한으로 돌리면 메모리가 부족해진다.
//   개념: DispatchSemaphore
// 4 이어서 실행하기
//   설명: 출력 파일이 이미 있으면 그 페이지는 건너뛴다. 긴 PDF 변환이 중간에 끊겨도 다시 실행하면 남은 페이지만 처리한다.
//         건너뛴 페이지도 진행 카운트에는 포함한다.
// 5 PDFDocument 접근은 잠금 안에서
//   설명: 여러 스레드가 같은 PDFDocument에서 페이지를 꺼내므로 이 접근만 NSLock으로 직렬화한다.
// 6 원자적 쓰기
//   설명: atomically: true는 임시 파일에 쓴 뒤 옮기므로, 중간에 끊겨도 반쯤 쓰인 페이지 파일이 남지 않는다.
//         반쪽 파일이 남으면 4번의 이어서 실행하기 로직이 그 페이지를 완료된 것으로 착각한다.
