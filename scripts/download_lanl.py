"""Download the approved official LANL files."""

import json
import os
from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.data.download import (
    APPROVED_FILES,
    DEFAULT_USAGE,
    download_parallel_resumable,
    download_resumable,
    institutional_mirror_urls,
    request_download_urls,
)

app = typer.Typer(no_args_is_help=True)


@app.command()
def download(
    email: Annotated[
        str | None,
        typer.Option(help="LANL contact email; not persisted."),
    ] = None,
    output_dir: Annotated[Path, typer.Option()] = Path("data/raw/lanl"),
    usage: Annotated[str, typer.Option()] = DEFAULT_USAGE,
    source: Annotated[
        str,
        typer.Option(help="Download source: mirror (default) or official-token."),
    ] = "mirror",
    connections: Annotated[
        int,
        typer.Option(min=2, max=16, help="Validated range connections for auth.txt.gz."),
    ] = 8,
    chunk_mib: Annotated[
        int,
        typer.Option(min=8, max=512, help="Maximum MiB in each resumable byte range."),
    ] = 64,
) -> None:
    """Download auth.txt.gz and redteam.txt.gz with resume support."""

    if source == "mirror":
        urls = institutional_mirror_urls()
    elif source == "official-token":
        contact = email or os.environ.get("LANL_DOWNLOAD_EMAIL")
        if not contact:
            raise typer.BadParameter(
                "provide --email or set LANL_DOWNLOAD_EMAIL for official-token"
            )
        urls = request_download_urls(contact, usage)
    else:
        raise typer.BadParameter("source must be mirror or official-token")
    minimums = {"auth.txt.gz": 9_000_000_000, "redteam.txt.gz": 100_000}
    receipts = []
    for name in APPROVED_FILES:
        if name == "auth.txt.gz":
            def show_progress(completed: int, total: int) -> None:
                typer.echo(
                    f"auth.txt.gz ranges: {completed}/{total} "
                    f"({100 * completed / total:.1f}%)"
                )

            receipts.append(
                download_parallel_resumable(
                    urls[name],
                    output_dir / name,
                    minimums[name],
                    connections=connections,
                    chunk_size_bytes=chunk_mib * 1024 * 1024,
                    progress=show_progress,
                )
            )
        else:
            receipts.append(
                download_resumable(urls[name], output_dir / name, minimums[name])
            )
    typer.echo(
        json.dumps(
            [
                {
                    "filename": receipt.filename,
                    "bytes_written": receipt.bytes_written,
                    "sha256": receipt.sha256,
                }
                for receipt in receipts
            ],
            indent=2,
        )
    )


if __name__ == "__main__":
    app()
