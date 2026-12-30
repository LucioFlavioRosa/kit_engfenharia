"""A cópia dos gates segue as regras de fim de linha do Git e roda num contêiner Linux."""

import pytest
from kit_local import projects
from kit_local import validation as v

LINUX = ("-c", "core.autocrlf=false", "-c", "core.eol=lf")


def repository(tmp_path, files, *, autocrlf="false"):
    """O índice recebe os bytes informados, como num repositório criado no Linux."""
    root = tmp_path / "origem"
    root.mkdir()
    projects.git(root, "init", "-q")
    projects.git(root, "config", "core.autocrlf", "false")
    for key, data in files.items():
        (root / key).parent.mkdir(parents=True, exist_ok=True)
        (root / key).write_bytes(data)
    projects.git(root, "add", ".")
    projects.git(
        root,
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "user.name=qa",
        "commit",
        "-qm",
        "base",
    )
    projects.git(root, "config", "core.autocrlf", autocrlf)
    return root


def changed(copy):
    rows = projects.git(copy, *LINUX, "status", "--porcelain", "-z").stdout.split("\0")
    return [row[3:] for row in rows if row]


@pytest.mark.parametrize("autocrlf", ["true", "input"])
def test_windows_checkout_without_changes_is_clean_in_linux(tmp_path, autocrlf):
    files = {"src/a.ts": b"a\nb\n", "com espaço/ação.ts": b"c\n"}
    root = repository(tmp_path, files, autocrlf=autocrlf)
    for key, data in files.items():
        (root / key).write_bytes(data.replace(b"\n", b"\r\n"))
    v.snapshot(root, tmp_path / "copia")
    assert changed(tmp_path / "copia") == []
    for key, data in files.items():
        assert (tmp_path / "copia" / key).read_bytes() == data
        # O clone da pessoa não muda.
        assert (root / key).read_bytes() == data.replace(b"\n", b"\r\n")


def test_only_real_changes_reach_the_gates(tmp_path):
    files = {"a.ts": b"a\nb\n", "b.ts": b"a\nb\n", "c.ts": b"c\n"}
    root = repository(tmp_path, files, autocrlf="true")
    (root / "a.ts").write_bytes(b"a\r\nb\r\n")
    (root / "b.ts").write_bytes(b"a\r\nnovo\r\n")
    (root / "c.ts").unlink()
    (root / "d.ts").write_bytes(b"d\r\n")
    copy = tmp_path / "copia"
    v.snapshot(root, copy)
    assert sorted(changed(copy)) == ["b.ts", "c.ts", "d.ts"]
    assert (copy / "b.ts").read_bytes() == b"a\nnovo\n"
    assert (copy / "d.ts").read_bytes() == b"d\n"
    diff = projects.git(copy, *LINUX, "diff", "--numstat", "--", "b.ts").stdout
    assert diff.split() == ["1", "1", "b.ts"]


def test_line_ending_change_that_git_reports_is_kept(tmp_path):
    root = repository(tmp_path, {"a.ts": b"a\n"})
    (root / "a.ts").write_bytes(b"a\r\n")
    v.snapshot(root, tmp_path / "copia")
    assert (tmp_path / "copia/a.ts").read_bytes() == b"a\r\n"
    assert changed(tmp_path / "copia") == ["a.ts"]


def test_binary_exact_bytes_and_committed_crlf_are_preserved(tmp_path):
    files = {
        ".gitattributes": b"dados/** -text\n",
        "dados/export.csv": b"a\r\nb\nc\r\n",
        "imagem.bin": b"\x00\r\n\x01\r\n",
        "legado.txt": b"a\r\nb\r\n",
    }
    root = repository(tmp_path, files, autocrlf="true")
    v.snapshot(root, tmp_path / "copia")
    for key, data in files.items():
        assert (tmp_path / "copia" / key).read_bytes() == data
    assert changed(tmp_path / "copia") == []


def test_attributes_apply_without_autocrlf(tmp_path):
    files = {
        ".gitattributes": b"*.sh text eol=lf\n*.sql eol=lf\n*.txt text=auto\n*.bat text eol=crlf\n",
        "a.sh": b"a\n",
        "b.txt": b"b\n",
        "d.sql": b"d\n",
        "c.bat": b"c\n",
    }
    root = repository(tmp_path, files)
    for key in ("a.sh", "b.txt", "c.bat", "d.sql"):
        (root / key).write_bytes(files[key].replace(b"\n", b"\r\n"))
    copy = tmp_path / "copia"
    v.snapshot(root, copy)
    assert (copy / "a.sh").read_bytes() == b"a\n"
    assert (copy / "b.txt").read_bytes() == b"b\n"
    assert (copy / "d.sql").read_bytes() == b"d\n"
    # No Linux o Git também entrega este arquivo com CRLF.
    assert (copy / "c.bat").read_bytes() == b"c\r\n"
    assert changed(copy) == []


def test_read_only_file_is_converted(tmp_path):
    root = repository(tmp_path, {"a.ts": b"a\n"}, autocrlf="true")
    path = root / "a.ts"
    path.write_bytes(b"a\r\n")
    path.chmod(0o444)
    copy = tmp_path / "copia/a.ts"
    try:
        v.snapshot(root, tmp_path / "copia")
        assert copy.read_bytes() == b"a\n"
    finally:
        # Permite que o pytest remova a pasta no Windows.
        path.chmod(0o644)
        if copy.exists():
            copy.chmod(0o644)
