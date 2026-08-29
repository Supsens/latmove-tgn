# Keep every labelled red-team row; keep 1 in STRIDE benign rows.
BEGIN { FS="," }
{
  if (LABELED == 1 && $NF == 1) { print; next }
  if (NR % STRIDE == 0) print
}
