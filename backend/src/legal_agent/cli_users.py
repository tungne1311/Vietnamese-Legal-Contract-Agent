"""`legal-agent users …`: tạo và quản lý tài khoản đăng nhập (việc 2.2) — docs/auth.md.

Cần cài `pip install -e ".[api]"` và PostgreSQL đã chạy migration (`alembic upgrade head`).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Annotated

import typer
from rich.console import Console
from rich.table import Column, Table

from legal_agent.config import get_settings

if TYPE_CHECKING:
    from sqlmodel import Session

    from legal_agent.db.models import User

users_app = typer.Typer(
    help="Tài khoản đăng nhập: tạo, đổi mật khẩu, mở khóa, tạo 2 tài khoản mẫu.",
    no_args_is_help=True,
)
console = Console()

ROLE_HELP = "chuyen_vien | truong_phong"


@contextmanager
def _db() -> Iterator["Session"]:
    from sqlalchemy.exc import IntegrityError, OperationalError, ProgrammingError
    from sqlmodel import Session

    from legal_agent.db import make_engine

    engine = make_engine(get_settings().database_url.get_secret_value())
    try:
        with Session(engine) as session:
            yield session
    except OperationalError as exc:
        console.print(f"[red]Không kết nối được PostgreSQL[/red] ({exc.orig})")
        console.print("Trên máy: docker compose up -d postgres, rồi alembic upgrade head")
        raise typer.Exit(1) from None
    except ProgrammingError as exc:
        console.print(f"[red]Lỗi cơ sở dữ liệu[/red] ({exc.orig}) — đã chạy alembic upgrade head?")
        raise typer.Exit(1) from None
    except IntegrityError as exc:
        console.print(f"[red]Dữ liệu không hợp lệ[/red] ({exc.orig})")
        raise typer.Exit(1) from None
    finally:
        engine.dispose()


def _get_user(session: "Session", email: str) -> "User":
    from legal_agent.auth import find_user

    user = find_user(session, email)
    if user is None:
        console.print(f"[red]Không có tài khoản {email}[/red]")
        raise typer.Exit(1)
    return user


def _ask_password() -> str:
    from legal_agent.auth import MIN_PASSWORD_LENGTH

    return typer.prompt(
        f"Mật khẩu (ít nhất {MIN_PASSWORD_LENGTH} ký tự)",
        hide_input=True,
        confirmation_prompt="Nhập lại mật khẩu",
    )


@users_app.command("create")
def users_create(
    email: Annotated[str, typer.Argument(help="Email đăng nhập")],
    name: Annotated[str, typer.Option("--name", help="Họ tên")],
    role: Annotated[str, typer.Option("--role", help=ROLE_HELP)],
) -> None:
    """Tạo một tài khoản; mật khẩu nhập ẩn (không nằm trong lịch sử lệnh)."""
    from legal_agent.auth import create_user, find_user

    password = _ask_password()
    with _db() as session:
        if find_user(session, email) is not None:
            console.print(f"[red]Đã có tài khoản {email}[/red]")
            raise typer.Exit(1)
        try:
            user = create_user(session, email=email, full_name=name, role=role, password=password)
        except ValueError as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(1) from None
        session.commit()
        console.print(f"Đã tạo [bold]{user.email}[/bold] ({user.role})")


@users_app.command("seed-demo")
def users_seed_demo() -> None:
    """Tạo 2 tài khoản mẫu (chuyên viên, trưởng phòng) với mật khẩu ngẫu nhiên, in ra MỘT LẦN."""
    from legal_agent.auth import seed_demo_users

    with _db() as session:
        created = seed_demo_users(session)
        session.commit()
    table = Table("Email", "Mật khẩu")
    for email, password in created:
        table.add_row(email, password or "[dim](đã có từ trước, giữ nguyên)[/dim]")
    console.print(table)
    if any(password for _, password in created):
        console.print(
            "[yellow]Mật khẩu chỉ hiện lần này — hãy lưu vào trình quản lý mật khẩu.[/yellow]"
        )


@users_app.command("list")
def users_list() -> None:
    """Liệt kê tài khoản, trạng thái khóa."""
    from datetime import UTC, datetime

    from sqlmodel import col, select

    from legal_agent.db.models import User

    with _db() as session:
        users = session.exec(select(User).order_by(col(User.role), col(User.email))).all()
        now = datetime.now(UTC)
        table = Table("Họ tên", "Vai trò", "Trạng thái", "Đăng nhập gần nhất")
        # email phải hiện nguyên dòng (để chép vào lệnh unlock / set-password)
        width = max((len(user.email) for user in users), default=5)
        table.columns.insert(0, Column("Email", no_wrap=True, min_width=width))
        for user in users:
            if not user.is_active:
                state = "[red]ngừng[/red]"
            elif user.locked_until and user.locked_until > now:
                state = f"[yellow]khóa tới {user.locked_until:%H:%M}[/yellow]"
            else:
                state = "hoạt động"
            last = f"{user.last_login_at:%d/%m/%Y %H:%M}" if user.last_login_at else "—"
            table.add_row(user.email, user.full_name, user.role, state, last)
    console.print(table)


@users_app.command("set-password")
def users_set_password(email: Annotated[str, typer.Argument(help="Email đăng nhập")]) -> None:
    """Đặt mật khẩu mới; mở khóa và đăng xuất mọi phiên đang có của tài khoản đó."""
    from legal_agent.auth import set_password

    password = _ask_password()
    with _db() as session:
        user = _get_user(session, email)
        try:
            set_password(session, user, password)
        except ValueError as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(1) from None
        session.commit()
    console.print(f"Đã đổi mật khẩu {email}; mọi phiên đăng nhập cũ đã bị thu hồi.")


@users_app.command("unlock")
def users_unlock(email: Annotated[str, typer.Argument(help="Email đăng nhập")]) -> None:
    """Mở khóa tài khoản bị khóa tạm do đăng nhập sai nhiều lần."""
    from legal_agent.auth import unlock

    with _db() as session:
        unlock(session, _get_user(session, email))
        session.commit()
    console.print(f"Đã mở khóa {email}.")
