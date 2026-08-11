from typer.testing import CliRunner

from latmove_tgn import __version__
from latmove_tgn.cli import app


def test_package_and_cli_report_version() -> None:
    assert __version__ == "0.1.0"
    result = CliRunner().invoke(app, ["version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == "0.1.0"
