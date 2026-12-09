"""`legal-agent demo …`: dữ liệu demo và kiểm tra nhanh sau deploy (việc 4.7) — docs/deploy.md.

Chạy qua HTTP tới API / giao diện đang chạy (trên máy hoặc Cloud Run), không cần database.
"""

from pathlib import Path
from typing import Annotated

import httpx
import typer
from rich.console import Console
from rich.table import Table

from legal_agent.config import get_settings

demo_app = typer.Typer(
    help="Dữ liệu demo và kiểm tra nhanh sau deploy (việc 4.7).", no_args_is_help=True
)
console = Console()

ACCOUNTS_OPTION = typer.Option(
    "--accounts",
    exists=True,
    dir_okay=False,
    help="File tài khoản: mỗi dòng 'email mật_khẩu …' (vd backend/secrets/demo-accounts.txt). "
    "Cần một chuyên viên và một trưởng phòng. Mật khẩu không được in ra.",
)


@demo_app.command("seed")
def demo_seed(
    api: Annotated[str, typer.Option(help="Địa chỉ API, vd http://127.0.0.1:8000")],
    accounts: Annotated[Path, ACCOUNTS_OPTION],
) -> None:
    """Tạo dữ liệu demo bằng tài khoản chuyên viên, từ hợp đồng thử giả lập (không dùng hợp đồng
    thật): 1 hợp đồng đã trình, 2 hợp đồng đã rà soát (1 có câu cài lệnh cho AI), 1 hợp đồng mới tải
    lên. Gọi LLM thật cho 3 lần rà soát (~0,07 US$). Hợp đồng có cùng tên file thì bỏ qua."""
    from legal_agent.demo import ApiError, read_accounts, seed

    settings = get_settings()
    with httpx.Client(base_url=api.rstrip("/"), timeout=120) as http:
        try:
            created = seed(http, read_accounts(accounts), settings.contracts_dir, say=console.print)
        except (ApiError, httpx.HTTPError) as exc:
            console.print(f"[red]LỖI[/red] {exc}")
            raise typer.Exit(1) from exc
    console.print(f"Xong: tạo {len(created)} hợp đồng.")


@demo_app.command("smoke")
def demo_smoke(
    web: Annotated[
        str, typer.Option(help="Địa chỉ giao diện, vd https://legal-agent-web-….run.app")
    ],
    api: Annotated[str, typer.Option(help="Địa chỉ API, vd https://legal-agent-api-….run.app")],
    accounts: Annotated[Path, ACCOUNTS_OPTION],
) -> None:
    """Kiểm tra nhanh sau deploy, chỉ đọc (đăng nhập / đăng xuất là thao tác bình thường). Có bước
    lỗi thì thoát mã 1."""
    from legal_agent.demo import read_accounts, smoke

    with httpx.Client(base_url=api.rstrip("/"), timeout=60) as api_http:
        checks = smoke(
            lambda: httpx.Client(base_url=web.rstrip("/"), timeout=60),
            api_http,
            read_accounts(accounts),
        )
    table = Table(title="Kiểm tra nhanh sau deploy")
    table.add_column("Bước")
    table.add_column("Kết quả")
    table.add_column("Chi tiết")
    for c in checks:
        table.add_row(c.name, "[green]đạt[/green]" if c.ok else "[red]LỖI[/red]", c.detail)
    console.print(table)
    failed = [c for c in checks if not c.ok]
    if failed:
        console.print(f"[red]{len(failed)}/{len(checks)} bước lỗi[/red]")
        raise typer.Exit(1)
    console.print(f"[green]Đạt cả {len(checks)} bước.[/green]")
