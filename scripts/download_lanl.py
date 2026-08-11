"""Download the approved official LANL files."""

import json
import os
from pathlib import Path
from typing import Annotated

import typer

from latmove_tgn.data.download import (
    APPROVED_FILES,
    DEFAULT_USAGE,
    download_resumable,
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
) -> None:
    """Download auth.txt.gz and redteam.txt.gz with resume support."""

    contact = email or os.environ.get("LANL_DOWNLOAD_EMAIL")
    if not contact:
        raise typer.BadParameter(
            "provide --email or set LANL_DOWNLOAD_EMAIL for this process"
        )
    urls = request_download_urls(contact, usage)
    minimums = {"auth.txt.gz": 9_000_000_000, "redteam.txt.gz": 100_000}
    receipts = [
        download_resumable(urls[name], output_dir / name, minimums[name])
        for name in APPROVED_FILES
    ]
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
