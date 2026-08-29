BEGIN {
  FS=","
  while ((getline h < FOCUS) > 0) focus[h]=1; close(FOCUS)
  nred=0
  while ((getline line < RED) > 0) { split(line, p, ","); rt[nred++] = p[1] + 0 }
  close(RED)
  ptr = 0; W = 10800
  if (TMIN == "") TMIN = 64485
  if (TMAX == "") TMAX = 2600000
}
{
  t = $1 + 0
  if (t < TMIN) next
  if (t > TMAX) exit 0
  if ($3 == $5) next
  if (!($3 in focus) && !($5 in focus)) next
  while (ptr < nred - 1 && rt[ptr] < t - W) ptr++
  near = (rt[ptr] >= t - W && rt[ptr] <= t + W)
  if (!near && ptr < nred - 1 && rt[ptr+1] >= t - W && rt[ptr+1] <= t + W) near = 1
  if (near) { if (NR % 3 == 0) print }
  else if (NR % 60 == 0) print
}
