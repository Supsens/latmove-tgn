BEGIN {
  FS=","
  while ((getline h < FOCUS) > 0) focus[h]=1; close(FOCUS)
  nred=0
  while ((getline line < RED) > 0) {
    split(line, p, ",")
    redkey[p[1] "," p[3] "," p[4]] = 1
    rt[nred++] = p[1] + 0
  }
  close(RED)
  ptr = 0; W = 10800
  if (TMIN == "") TMIN = 64485
  if (TMAX == "") TMAX = 2600000
}
{
  t = $1 + 0
  if (t < TMIN) next
  if (t > TMAX) exit 0
  if ($4 == $5) next
  if (!($4 in focus) && !($5 in focus)) next
  k = t "," $4 "," $5
  if (k in redkey) { print $0 ",1"; next }
  while (ptr < nred - 1 && rt[ptr] < t - W) ptr++
  near = (rt[ptr] >= t - W && rt[ptr] <= t + W)
  if (!near && ptr < nred - 1 && rt[ptr+1] >= t - W && rt[ptr+1] <= t + W) near = 1
  if (near) { if (NR % 4 == 0) print $0 ",0" }
  else if (NR % 80 == 0) print $0 ",0"
}
