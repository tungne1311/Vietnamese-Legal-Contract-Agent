"""Tải bộ hợp đồng thật (data/contracts/real/manifest.yaml) về data/private/real/<id>/.

Thư mục data/private/ đã được gitignore: hợp đồng thật KHÔNG đưa lên git.

    python scripts/fetch_real_contracts.py            # tải những file chưa có
    python scripts/fetch_real_contracts.py --refresh  # tải lại tất cả

Mỗi hợp đồng: source.pdf (file gốc) và contract.pdf (chỉ các trang `pages` của hợp đồng).
Dùng PoliteClient của crawler: tôn trọng robots.txt, giãn cách request, tự khai danh tính.
"""

import shutil
import sys

import pypdfium2 as pdfium
import yaml

from legal_agent.config import get_settings
from legal_agent.legal_corpus.fetch.client import PoliteClient, RobotsDisallowedError


def main() -> int:
    refresh = "--refresh" in sys.argv[1:]
    settings = get_settings()
    manifest_path = settings.contracts_dir / "real" / "manifest.yaml"
    manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    out_root = settings.data_dir / "private" / "real"
    failed = 0
    waiting = []
    with PoliteClient(
        settings.user_agent,
        delay_seconds=settings.request_delay_seconds,
        timeout_seconds=settings.request_timeout_seconds,
        max_retries=settings.max_retries,
    ) as client:
        for entry in manifest["contracts"]:
            cid = entry["id"]
            folder = out_root / cid
            source = folder / "source.pdf"
            try:
                if entry.get("manual"):
                    # robots.txt không cho bot tải → người dùng tải bằng trình duyệt
                    if not source.exists():
                        folder.mkdir(parents=True, exist_ok=True)
                        waiting.append((cid, entry["page_url"], source))
                        continue
                elif entry.get("local"):
                    local = settings.data_dir / entry["local"]
                    if not local.exists():
                        raise FileNotFoundError(f"chưa có {local} — chạy legal-agent corpus crawl")
                    folder.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(local, source)
                elif refresh or not source.exists():
                    client.download(entry["file_url"], source)
                if not source.read_bytes()[:5].startswith(b"%PDF"):
                    raise ValueError("file tải về không phải PDF")
                pages = _extract(source, folder / "contract.pdf", entry.get("pages"))
                print(f"{cid}: {pages} trang → {folder / 'contract.pdf'}")
            except (OSError, ValueError, RobotsDisallowedError) as exc:
                failed += 1
                print(f"{cid}: LỖI {exc}", file=sys.stderr)
    if waiting:
        print("\nCần tải TAY (robots.txt của trang không cho bot tải file):")
        for cid, page_url, dest in waiting:
            print(f"  {cid}: mở {page_url}\n         bấm tải file đính kèm, lưu thành {dest}")
        print("Xong thì chạy lại script này.")
    return 1 if failed else 0


def _extract(source, dest, pages: list[int] | None) -> int:
    src = pdfium.PdfDocument(source)
    first, last = pages if pages else (1, len(src))
    out = pdfium.PdfDocument.new()
    out.import_pages(src, list(range(first - 1, last)))
    out.save(dest)
    return last - first + 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
