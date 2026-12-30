"""Image Cloud Run (việc 2.7) — docs/deploy.md.

Image build từ thư mục gốc repo; .dockerignore và .gcloudignore là danh sách CHO PHÉP. Test này canh
để không ai vô tình mở cửa cho dữ liệu không được rời máy: hợp đồng thật, file upload, khóa bí mật.
Danh sách file thật sự tải lên đã kiểm bằng `gcloud meta list-files-for-upload .` (docs/deploy.md).
"""

import re

from legal_agent.config import REPO_ROOT

FORBIDDEN = ("data/private", "data/contracts/real", "backend/secrets", "data/models", ".env")


def _rules(name: str) -> list[str]:
    text = (REPO_ROOT / name).read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")]


def _allowed(name: str) -> set[str]:
    return {rule[1:].strip("/") for rule in _rules(name) if rule.startswith("!")}


def test_ignore_files_deny_everything_by_default() -> None:
    assert _rules(".dockerignore")[0] == "*"
    assert _rules(".gcloudignore")[0] == "/*"


def test_private_data_is_never_allowed_into_the_image() -> None:
    for name in (".dockerignore", ".gcloudignore"):
        for path in _allowed(name):
            assert not any(bad in path for bad in FORBIDDEN), (name, path)


def test_both_ignore_files_allow_the_same_data() -> None:
    """Cloud Build tải lên theo .gcloudignore, Docker build theo .dockerignore — phải khớp nhau."""
    docker = {path for path in _allowed(".dockerignore") if path.startswith("data/")}
    gcloud = _allowed(".gcloudignore")
    assert docker <= gcloud, docker - gcloud


def test_dockerfile_only_copies_allowed_paths() -> None:
    dockerfile = (REPO_ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    allowed = _allowed(".dockerignore")
    sources = [
        source
        for line in dockerfile.splitlines()
        if line.startswith("COPY ")
        for source in re.sub(r"--\S+\s+", "", line[len("COPY ") :]).split()[:-1]
    ]
    assert sources, "Dockerfile không có lệnh COPY nào?"

    def covered(source: str) -> bool:
        # trùng, nằm trong, hoặc chứa một đường dẫn được phép (vd chép cả data/processed/legal,
        # .dockerignore chỉ cho phép data/processed/legal/*.json bên trong)
        prefixes = {path.split("*")[0].rstrip("/") for path in allowed}
        return any(
            source == prefix or source.startswith(f"{prefix}/") or prefix.startswith(f"{source}/")
            for prefix in prefixes
        )

    for source in sources:
        assert not any(bad in source for bad in FORBIDDEN), source
        assert covered(source), f"{source} không có trong .dockerignore — Docker sẽ không thấy"


def test_image_has_the_law_search_corpus() -> None:
    """LCA_LEGAL_SOURCE=memory (mặc định) dựng kho luật để tìm kiếm từ chunks.jsonl + vector đã lưu
    đệm (việc 5.5): thiếu thì máy chủ báo lỗi khi khởi động."""
    for name in (".dockerignore", ".gcloudignore"):
        allowed = _allowed(name)
        assert "data/processed/legal/chunks.jsonl" in allowed, name
        assert "data/processed/legal/embeddings" in allowed, name
